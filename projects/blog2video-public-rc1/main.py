#!/usr/bin/env python3
"""blog2video: technical HTML to a fully paginated, narrated tutorial."""
from __future__ import annotations
import argparse
import asyncio
from dataclasses import asdict
import json
import logging
import math
from pathlib import Path
from parser import MAX_HTML_BYTES, fetch_html, parse_html, verify_preservation
from renderer import Renderer
from builder import Builder, upload_youtube

def cli():
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--url", help="Public WordPress or HTML article URL")
    source.add_argument("--html", type=Path, help="Saved local HTML")
    p.add_argument("--output", type=Path, default=Path("./output"), help="New or empty directory")
    p.add_argument("--selector")
    p.add_argument("--voice", default="en-US-AndrewNeural")
    p.add_argument("--font")
    p.add_argument("--mono-font")
    p.add_argument("--ffmpeg", default="ffmpeg")
    p.add_argument("--ffprobe", default="ffprobe")
    p.add_argument("--render-only", action="store_true")
    p.add_argument("--offline-audio-dir", type=Path)
    p.add_argument("--min-code-seconds", type=float, default=8.0)
    p.add_argument("--keep-temp", action="store_true")
    p.add_argument("--youtube-upload", action="store_true")
    p.add_argument("--client-secrets", type=Path)
    p.add_argument("--token-file", type=Path)
    p.add_argument("--privacy", choices=("private", "unlisted", "public"), default="private")
    p.add_argument("--verbose", action="store_true")
    return p

def save_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")

def main(argv=None):
    args = cli().parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(levelname)s: %(message)s")
    try:
        if not math.isfinite(args.min_code_seconds) or not 0 <= args.min_code_seconds <= 3600:
            raise ValueError("--min-code-seconds must be finite and between 0 and 3600")
        if args.render_only and args.youtube_upload:
            raise ValueError("--render-only cannot be combined with --youtube-upload")
        if args.youtube_upload and (not args.client_secrets or not args.token_file):
            raise ValueError("Optional upload requires --client-secrets and --token-file")
        if args.output.exists() and any(args.output.iterdir()):
            raise ValueError("Output directory is not empty; choose a new directory to avoid overwriting evidence")
        if args.offline_audio_dir and not args.offline_audio_dir.is_dir():
            raise ValueError("Offline audio directory not found")
        if args.html:
            if args.html.stat().st_size > MAX_HTML_BYTES:
                raise ValueError("Saved HTML exceeds 10 MiB; refusing to truncate")
            html, source_url = args.html.read_bytes(), str(args.html)
        else:
            html, source_url = fetch_html(args.url)
        article = parse_html(html, source_url, args.selector)
        renderer = Renderer(args.font, args.mono_font)
        slides = renderer.paginate(article.slides)
        audit = verify_preservation(article, slides)
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "source.html").write_bytes(html if isinstance(html, bytes) else html.encode("utf-8"))
        save_json(args.output / "article.json", article.to_dict())
        save_json(args.output / "slides.json", [asdict(s) for s in slides])
        save_json(args.output / "preservation.json", audit)
        save_json(args.output / "fonts.json", renderer.font_manifest)
        (args.output / "narration.txt").write_text("\n\n".join(
            f"SLIDE {i + 1}: {s.section_title}\n{s.narration_text}" for i, s in enumerate(slides)), encoding="utf-8")
        for warning in article.warnings:
            logging.warning(warning)
        for i, slide in enumerate(slides):
            renderer.render(slide, i, len(slides), args.output / "slides" / f"slide_{i + 1:05d}.png")
        if args.render_only:
            logging.info("Render-only complete: %d slides, preservation audit passed; no audio/video generated", len(slides))
            return 0
        builder = Builder(args.ffmpeg, args.ffprobe, args.voice, args.min_code_seconds)
        report = asyncio.run(builder.build(slides, args.output, args.offline_audio_dir, args.keep_temp, article.title))
        for warning in report["warnings"]:
            logging.warning(warning)
        if args.youtube_upload:
            description = f"Source article: {source_url}\n\n" + (args.output / "chapters.txt").read_text(encoding="utf-8")
            response = upload_youtube(args.output / "final_video.mp4", article.title, description,
                                      args.client_secrets, args.token_file, args.privacy)
            save_json(args.output / "youtube-upload.json", response)
        logging.info("Complete: %s", args.output / "final_video.mp4")
        return 0
    except KeyboardInterrupt:
        logging.error("Interrupted; existing evidence retained for inspection")
        return 130
    except Exception as exc:
        logging.error("%s", exc, exc_info=args.verbose)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
