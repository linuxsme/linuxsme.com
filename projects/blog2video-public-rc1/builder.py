"""Bounded async TTS, FFmpeg assembly and explicit optional OAuth uploading."""
from __future__ import annotations
import asyncio
import hashlib
import json
import logging
import math
from pathlib import Path
import shutil
import subprocess
import time

LOG=logging.getLogger(__name__)
FPS=30

def run(command,timeout=3600):
    # Argument arrays only: never execute scraped commands through a shell.
    try:
        result=subprocess.run(command,capture_output=True,text=True,encoding="utf-8",
                              errors="replace",timeout=timeout,check=False)
    except FileNotFoundError as exc:
        raise RuntimeError(f"Required executable not found: {command[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"Command timed out: {command[0]}") from exc
    if result.returncode:
        raise RuntimeError(f"{Path(command[0]).name} exited {result.returncode}: {result.stderr[-6000:]}")
    return result.stdout

def duration(path,ffprobe="ffprobe"):
    raw=run([ffprobe,"-v","error","-show_entries","format=duration","-of","json",str(path)],60)
    try: value=float(json.loads(raw)["format"]["duration"])
    except (ValueError,KeyError,TypeError,json.JSONDecodeError) as exc:
        raise RuntimeError(f"No valid media duration in {path.name}") from exc
    if not math.isfinite(value) or value<=0:
        raise RuntimeError(f"Media has invalid duration: {path.name}")
    return value

def split_tts(text,max_bytes=2400):
    """UTF-8 bounded chunks that concatenate to the full original narration."""
    if max_bytes<4: raise ValueError("max_bytes must be at least four")
    chunks,current,size=[],[],0
    for char in text:
        n=len(char.encode("utf-8"))
        if size+n>max_bytes:
            chunks.append("".join(current))
            current,size=[],0
        current.append(char)
        size+=n
    if current: chunks.append("".join(current))
    return chunks

def concat_list(paths,destination):
    lines=[]
    for path in paths:
        if path.parent.resolve()!=destination.parent.resolve():
            raise ValueError("Concat inputs must share their manifest directory")
        if "'" in path.name or "\n" in path.name or "\\" in path.name:
            raise ValueError("Unsafe concat filename")
        lines.append(f"file '{path.name}'")
    destination.write_text("\n".join(lines)+"\n",encoding="utf-8")

async def generate_voice(text,path,voice,ffmpeg,retries=3):
    try: import edge_tts
    except ImportError as exc:
        raise RuntimeError("Install edge-tts, or use --offline-audio-dir") from exc
    chunks=split_tts(text)
    if not chunks or not text.strip(): raise ValueError("Refusing empty narration")
    work=path.parent/(path.stem+"-tts")
    work.mkdir(exist_ok=True)
    parts=[]
    for i,chunk in enumerate(chunks):
        speech=chunk if chunk.strip() else "Pause."
        target=work/f"part_{i:05d}.mp3"
        for attempt in range(retries):
            try:
                await asyncio.wait_for(edge_tts.Communicate(speech,voice).save(str(target)),timeout=120)
                if not target.exists() or target.stat().st_size==0:
                    raise RuntimeError("Speech service returned no audio")
                break
            except Exception as exc:
                if attempt+1==retries:
                    raise RuntimeError(f"TTS chunk {i+1}/{len(chunks)} failed after {retries} attempts: {exc}") from exc
                LOG.warning("TTS retry %d/%d for %s",attempt+1,retries,path.name)
                await asyncio.sleep(2**attempt)
        parts.append(target)
    playlist=work/"parts.txt"
    concat_list(parts,playlist)
    run([ffmpeg,"-y","-v","error","-f","concat","-safe","1","-i",str(playlist),
         "-vn","-ar","48000","-ac","1","-c:a","libmp3lame","-b:a","128k",str(path)])
    shutil.rmtree(work)  # Only this tool's owned per-slide child directory.

def timestamp(seconds):
    value=max(0,int(seconds))
    hours,rem=divmod(value,3600)
    minutes,sec=divmod(rem,60)
    return f"{hours:02d}:{minutes:02d}:{sec:02d}" if hours else f"{minutes:02d}:{sec:02d}"

def chapters_text(slides,durations):
    chapters,starts,elapsed,last=[],[],0.0,None
    for slide,seconds in zip(slides,durations):
        if slide.section_title!=last:
            title=" ".join(slide.section_title.split())
            chapters.append(f"{timestamp(elapsed)} {title}")
            starts.append(elapsed)
            last=slide.section_title
        elapsed+=seconds
    warnings=[]
    lengths=[b-a for a,b in zip(starts,starts[1:]+[elapsed])]
    if len(chapters)<3 or any(n<10 for n in lengths):
        warnings.append("YouTube chapters generally require at least 3 timestamps starting at 00:00, with each chapter at least 10 seconds. Merge short chapters manually using the exact timeline.")
    return "\n".join(chapters)+"\n",warnings

class Builder:
    def __init__(self,ffmpeg="ffmpeg",ffprobe="ffprobe",voice="en-US-AndrewNeural",min_code_seconds=8.0):
        self.ffmpeg,self.ffprobe,self.voice=ffmpeg,ffprobe,voice
        self.min_code_seconds=min_code_seconds

    def preflight(self):
        encoders=run([self.ffmpeg,"-hide_banner","-encoders"],60)
        for name in ("libx264","aac","libmp3lame"):
            if name not in encoders: raise RuntimeError(f"FFmpeg lacks {name}; install a compatible build")
        return {"ffmpeg":run([self.ffmpeg,"-version"],60).splitlines()[0],
                "ffprobe":run([self.ffprobe,"-version"],60).splitlines()[0]}

    async def build(self,slides,output,offline_audio,keep_temp,article_title):
        versions=self.preflight()
        if not offline_audio:
            LOG.warning("Narration, including commands, will be sent to Microsoft Edge's online speech service. Do not use confidential content without permission.")
        temp,audio=output/"segments",output/"audio"
        temp.mkdir(exist_ok=True)
        audio.mkdir(exist_ok=True)
        segments,durations,timing=[],[],[]
        for i,slide in enumerate(slides):
            stem=f"slide_{i+1:05d}"
            mp3=audio/(stem+".mp3")
            if offline_audio:
                source=offline_audio/mp3.name
                if not source.is_file(): raise ValueError(f"Missing offline audio: {source}")
                if source.resolve()!=mp3.resolve(): shutil.copy2(source,mp3)
            else:
                LOG.info("Generating voice %d/%d",i+1,len(slides))
                await generate_voice(slide.narration_text,mp3,self.voice,self.ffmpeg)
            seconds=duration(mp3,self.ffprobe)
            minimum=self.min_code_seconds if slide.code_block is not None else 0
            # Round UP to complete 30-fps frames; never shorten source narration.
            frames=math.ceil(max(seconds+0.35,minimum)*FPS)
            target_seconds=frames/FPS
            segment=temp/(stem+".mp4")
            LOG.info("Encoding segment %d/%d (%.2fs)",i+1,len(slides),target_seconds)
            run([self.ffmpeg,"-y","-v","error","-loop","1","-framerate",str(FPS),
                 "-i",str(output/"slides"/(stem+".png")),"-i",str(mp3),
                 "-map","0:v:0","-map","1:a:0","-c:v","libx264","-preset","veryfast",
                 "-crf","20","-threads","2","-pix_fmt","yuv420p","-r",str(FPS),
                 "-c:a","aac","-ar","48000","-ac","2","-b:a","192k","-af","apad",
                 "-t",f"{target_seconds:.6f}","-movflags","+faststart",str(segment)])
            actual=duration(segment,self.ffprobe)
            if actual+0.05<seconds: raise RuntimeError("Encoded segment is shorter than source audio")
            segments.append(segment)
            durations.append(actual)
            timing.append({"slide":i+1,"audio_seconds":seconds,"segment_seconds":actual,
                           "narration_sha256":hashlib.sha256(slide.narration_text.encode()).hexdigest()})
        playlist=temp/"concat.txt"
        concat_list(segments,playlist)
        partial=output/"final_video.partial.mp4"
        run([self.ffmpeg,"-y","-v","error","-f","concat","-safe","1","-i",str(playlist),
             "-c","copy","-movflags","+faststart",str(partial)],7200)
        video_duration=duration(partial,self.ffprobe)
        if abs(video_duration-sum(durations))>max(0.5,len(slides)*0.05):
            raise RuntimeError("Final duration does not match the segment timeline")
        info=json.loads(run([self.ffprobe,"-v","error","-show_streams","-of","json",str(partial)],60))
        video=next((s for s in info["streams"] if s["codec_type"]=="video"),{})
        audio_stream=next((s for s in info["streams"] if s["codec_type"]=="audio"),{})
        if (video.get("width"),video.get("height"),video.get("pix_fmt"),video.get("codec_name"))!=(1920,1080,"yuv420p","h264") or audio_stream.get("codec_name")!="aac":
            raise RuntimeError("Final video failed codec/resolution validation")
        if video.get("avg_frame_rate") not in ("30/1","60/2"):
            raise RuntimeError("Final frame rate is not 30 fps")
        partial.replace(output/"final_video.mp4")
        chapter_text,warnings=chapters_text(slides,durations)
        (output/"chapters.txt").write_text(chapter_text,encoding="utf-8")
        report={"status":"built","title":article_title,"duration_seconds":video_duration,
                "slide_count":len(slides),"versions":versions,"timing":timing,
                "warnings":warnings,"offline_audio":offline_audio is not None}
        (output/"build-report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
        if not keep_temp: shutil.rmtree(temp)
        return report

def upload_youtube(video,title,description,client_secrets,token_file,privacy="private"):
    """Optional untested OAuth scaffold; explicit flag and confirmation required."""
    if not client_secrets or not token_file:
        raise ValueError("--youtube-upload requires --client-secrets and --token-file outside OneDrive")
    if not client_secrets.is_file(): raise ValueError("OAuth client secrets file not found")
    try:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        from googleapiclient.errors import HttpError
    except ImportError as exc:
        raise RuntimeError("Install requirements-youtube.txt for optional OAuth support") from exc
    scopes=["https://www.googleapis.com/auth/youtube.upload"]
    credentials=Credentials.from_authorized_user_file(str(token_file),scopes) if token_file.exists() else None
    if credentials and credentials.expired and credentials.refresh_token: credentials.refresh(Request())
    if not credentials or not credentials.valid:
        credentials=InstalledAppFlow.from_client_secrets_file(str(client_secrets),scopes).run_local_server(port=0)
    token_file.parent.mkdir(parents=True,exist_ok=True)
    token_file.write_text(credentials.to_json(),encoding="utf-8")
    if __import__("os").name!="nt": token_file.chmod(0o600)
    if input(f"Upload {video.name} to YouTube as {privacy}? Type UPLOAD: ").strip().upper()!="UPLOAD":
        raise RuntimeError("Upload cancelled; local video retained")
    service=build("youtube","v3",credentials=credentials)
    request=service.videos().insert(part="snippet,status",body={
        "snippet":{"title":title[:100],"description":description[:5000],"categoryId":"28"},
        "status":{"privacyStatus":privacy}},media_body=MediaFileUpload(str(video),resumable=True))
    response,failures=None,0
    while response is None:
        try:
            status,response=request.next_chunk()
            if status: LOG.info("YouTube upload %.0f%%",status.progress()*100)
        except HttpError as exc:
            if exc.resp.status not in (429,500,502,503,504) or failures>=4: raise
            failures+=1
            time.sleep(2**failures)
    return response
