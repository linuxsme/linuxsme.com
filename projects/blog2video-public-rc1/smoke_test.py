"""Real FFmpeg synthetic-tone acceptance; NOT an Edge-TTS test."""
import argparse
import asyncio
import json
from pathlib import Path
import tempfile
from builder import Builder,run
from parser import parse_html,verify_preservation
from renderer import Renderer

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,default=Path("synthetic-smoke"))
    p.add_argument("--ffmpeg",default="ffmpeg")
    p.add_argument("--ffprobe",default="ffprobe")
    a=p.parse_args()
    if a.output.exists() and any(a.output.iterdir()):
        raise ValueError("Choose a new or empty output directory")
    builder=Builder(a.ffmpeg,a.ffprobe,min_code_seconds=0)
    builder.preflight()
    article=parse_html("<article><h1>Synthetic acceptance</h1><h2>Code</h2><pre>printf 'hello\\n'\n</pre></article>")
    renderer=Renderer()
    slides=renderer.paginate(article.slides)
    audit=verify_preservation(article,slides)
    a.output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="blog2video-smoke-") as folder:
        audio=Path(folder)
        for i,slide in enumerate(slides):
            stem=f"slide_{i+1:05d}"
            renderer.render(slide,i,len(slides),a.output/"slides"/(stem+".png"))
            run([a.ffmpeg,"-y","-v","error","-f","lavfi","-i","sine=frequency=440:duration=1.2",
                 "-c:a","libmp3lame",str(audio/(stem+".mp3"))])
        report=asyncio.run(builder.build(slides,a.output,audio,True,article.title))
    run([a.ffmpeg,"-v","error","-i",str(a.output/"final_video.mp4"),"-f","null","-"])
    (a.output/"acceptance.json").write_text(json.dumps({"synthetic_audio_only":True,
        "preservation":audit,"build":report,"decode_passed":True},indent=2),encoding="utf-8")
    print("PASS: real FFmpeg synthetic acceptance (not live TTS)")

if __name__=="__main__": main()
