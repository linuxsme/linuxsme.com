"""Pixel-measured, lossless pagination and 1080p developer slides."""
from __future__ import annotations
from dataclasses import replace
import logging
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from parser import spoken_code

LOG=logging.getLogger(__name__)
WIDTH,HEIGHT=1920,1080
BG,PANEL,FG,MUTED,ACCENT="#1e1e2e","#181825","#cdd6f4","#a6adc8","#89b4fa"
BODY_TOP,BODY_BOTTOM,TEXT_WIDTH=270,936,1640

def find_font(explicit,mono=False):
    if explicit:
        if not Path(explicit).is_file(): raise ValueError(f"Font does not exist: {explicit}")
        return explicit
    names=(["DejaVuSansMono.ttf","LiberationMono-Regular.ttf","consola.ttf"] if mono
           else ["DejaVuSans.ttf","LiberationSans-Regular.ttf","arial.ttf"])
    roots=[Path("/usr/share/fonts/truetype/dejavu"),Path("/usr/share/fonts/truetype/liberation2"),
           Path("/usr/share/fonts/dejavu-sans-fonts"),Path("/usr/share/fonts/dejavu-sans-mono-fonts"),
           Path("/usr/share/fonts/liberation-mono"),Path("/usr/share/fonts/liberation-sans"),
           Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"]
    for name in names:
        try:
            font=ImageFont.truetype(name,28)
            if getattr(font,"path",None): return str(font.path)
        except OSError: pass
        for root in roots:
            if (root/name).is_file(): return str(root/name)
    raise ValueError("No scalable font found. Install DejaVu/Liberation or use --font and --mono-font")

def visual_line(fragment):
    # Display-only expansion: exact tabs/newlines remain in source fragments.
    return fragment.rstrip("\r\n").expandtabs(4)

def wrap_exact(text,font,width):
    output=[]
    for physical in text.splitlines(keepends=True) or [""]:
        remaining=physical
        while remaining:
            if len(remaining)<=512 and font.getlength(visual_line(remaining))<=width:
                output.append(remaining)
                break
            lo,hi=1,min(len(remaining),512)
            while lo<hi:
                mid=(lo+hi+1)//2
                if font.getlength(visual_line(remaining[:mid]))<=width: lo=mid
                else: hi=mid-1
            count=lo
            if font.getlength(visual_line(remaining[:count]))>width:
                raise ValueError("A glyph exceeds slide width; choose a suitable font")
            boundary=max(remaining.rfind(" ",0,count),remaining.rfind("\t",0,count))
            if boundary>=count//2: count=boundary+1
            output.append(remaining[:count])
            remaining=remaining[count:]
        if not physical: output.append("")
    assert "".join(output)==text
    return output

class Renderer:
    def __init__(self,font=None,mono_font=None):
        self.font_path=find_font(font)
        self.mono_path=find_font(mono_font,True)
        self.text_font=ImageFont.truetype(self.font_path,38)
        self.code_font=ImageFont.truetype(self.mono_path,30)
        self.line_height={False:54,True:44}
        self.font_manifest={"text":self.font_path,"monospace":self.mono_path}

    def paginate(self,slides):
        pages=[]
        for slide in slides:
            is_code=slide.code_block is not None
            font=self.code_font if is_code else self.text_font
            lines=wrap_exact(slide.source_text,font,TEXT_WIDTH)
            capacity=(BODY_BOTTOM-BODY_TOP)//self.line_height[is_code]
            for offset in range(0,len(lines),capacity):
                raw="".join(lines[offset:offset+capacity])
                narration=spoken_code(raw) if is_code and raw.strip() else raw
                if is_code and not raw.strip():
                    narration="This code block is empty." if not raw else "Blank continuation of the code block."
                pages.append(replace(slide,source_text=raw,code_block=raw if is_code else None,
                                     bullet_points=[] if is_code else [raw],narration_text=narration))
        return pages

    def _heading(self,text):
        if len(text)>2000: raise ValueError("Section heading exceeds readable layout limits; refusing truncation")
        for size in range(52,15,-2):
            font=ImageFont.truetype(self.font_path,size)
            lines=wrap_exact(text,font,1730)
            if len(lines)<=2: return font,lines,size+12
        raise ValueError("Section heading is too long for a readable header; edit source rather than truncate")

    def render(self,slide,index,total,path):
        image=Image.new("RGB",(WIDTH,HEIGHT),BG)
        draw=ImageDraw.Draw(image)
        brand_font=ImageFont.truetype(self.font_path,30)
        draw.rectangle((0,0,WIDTH,88),fill=PANEL)
        draw.text((80,23),"LinuxSME  /  blog2video",font=brand_font,fill=ACCENT)
        heading_font,heading_lines,height=self._heading(slide.section_title)
        for i,line in enumerate(heading_lines):
            draw.text((80,112+i*height),visual_line(line),font=heading_font,fill=FG)
        is_code=slide.code_block is not None
        font=self.code_font if is_code else self.text_font
        lines=wrap_exact(slide.source_text,font,TEXT_WIDTH)
        line_height=self.line_height[is_code]
        if BODY_TOP+len(lines)*line_height>BODY_BOTTOM:
            raise ValueError("Slide overflow: paginate before rendering")
        if is_code:
            draw.rounded_rectangle((80,240,1840,970),radius=22,fill=PANEL,outline="#45475a",width=2)
            draw.text((122,246),"SOURCE / soft wraps are visual only",font=ImageFont.truetype(self.font_path,18),fill=MUTED)
        for i,fragment in enumerate(lines):
            text=visual_line(fragment)
            box=draw.textbbox((0,0),text,font=font)
            if box[2]-box[0]>TEXT_WIDTH or box[3]-box[1]>line_height:
                raise ValueError("Font metrics exceed available slide bounds")
            draw.text((120,BODY_TOP+i*line_height-box[1]),text,font=font,fill=FG)
        draw.text((80,1010),"Review commands before running; nothing is executed by this tool.",
                  font=ImageFont.truetype(self.font_path,22),fill=MUTED)
        draw.text((1640,1010),f"Slide {index+1} / {total}",font=ImageFont.truetype(self.font_path,22),fill=MUTED)
        draw.rectangle((0,1072,int(WIDTH*(index+1)/total),1079),fill=ACCENT)
        path.parent.mkdir(parents=True,exist_ok=True)
        image.save(path,"PNG")
        LOG.info("Rendered slide %d/%d",index+1,total)
