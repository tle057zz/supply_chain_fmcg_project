#!/usr/bin/env python3
"""Build the SupplyChainIQ demo video.

    python3 demo_video/build.py all        # narration, frames, final video
    python3 demo_video/build.py narrate    # voiceover, captions, soundtrack
    python3 demo_video/build.py render     # frames and final video
    python3 demo_video/build.py stills 5 20.5 --sheet   # preview frames

Needs macOS (`say`), ffmpeg, Pillow, and numpy. The narrate step must run in a
normal terminal, because `say` produces no audio inside a sandboxed shell.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

BUILD = HERE / "build"
OUT = HERE / "output"
NAME = "SupplyChainIQ_demo"
FPS = 30


def narrate(args):
    import narration

    timing, placed = narration.synthesize()
    BUILD.mkdir(parents=True, exist_ok=True)
    narration.TIMING.write_text(json.dumps(timing, indent=1))
    import scenes  # reads the timing just written

    narration.mix(placed, ticks=scenes.sfx_ticks(), music=not args.no_music)
    OUT.mkdir(parents=True, exist_ok=True)
    narration.write_srt(timing, OUT / f"{NAME}.srt")
    for sc in timing["scenes"]:
        last = sc["sentences"][-1]["end"] - sc["start"]
        print(f"  {sc['name']:<9} voice rate {sc['rate']} wpm, ends {last:5.2f}s into a {sc['dur']}s scene")
    print(f"Wrote {narration.AUDIO.relative_to(HERE)} and output/{NAME}.srt")


def _render_chunk(job):
    index, first, last, fps, ss, path = job
    import scenes

    proc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", "1920x1080", "-r", str(fps), "-i", "-", "-an",
         "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
         "-threads", "2", path],
        stdin=subprocess.PIPE,
    )
    for frame in range(first, last):
        proc.stdin.write(scenes.render_frame(frame / fps, ss).tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg failed on chunk {index}")
    return index, last - first


def render(args):
    import narration
    import scenes

    if not narration.AUDIO.exists():
        sys.exit("No narration yet. Run `python3 demo_video/build.py narrate` first.")
    fps = args.fps
    total = int(round(scenes.TOTAL * fps))
    seg_dir = BUILD / "segments"
    seg_dir.mkdir(parents=True, exist_ok=True)
    for old in seg_dir.glob("*.mp4"):
        old.unlink()
    size = max(fps, total // args.chunks)
    jobs = []
    for index, first in enumerate(range(0, total, size)):
        jobs.append((index, first, min(total, first + size), fps, args.ss,
                     str(seg_dir / f"seg_{index:03d}.mp4")))
    began, done = time.time(), 0
    with Pool(args.jobs) as pool:
        for _, count in pool.imap_unordered(_render_chunk, jobs):
            done += count
            print(f"  rendered {done}/{total} frames ({time.time() - began:.0f}s)", flush=True)

    listing = BUILD / "segments.txt"
    listing.write_text("".join(f"file '{job[5]}'\n" for job in jobs))
    OUT.mkdir(parents=True, exist_ok=True)
    final = OUT / f"{NAME}.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
         "-i", str(narration.AUDIO), "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
         "-movflags", "+faststart", "-shortest", str(final)],
        check=True,
    )
    for job in jobs:
        Path(job[5]).unlink()
    listing.unlink()
    scenes.render_thumbnail(args.ss).save(OUT / f"{NAME}_thumbnail.png")
    if not (OUT / f"{NAME}.srt").exists() and scenes.CAPTIONS:
        narration.write_srt({"captions": scenes.CAPTIONS}, OUT / f"{NAME}.srt")
    print(f"Wrote output/{final.name} ({final.stat().st_size / 1e6:.1f} MB)")


def stills(args):
    from PIL import Image, ImageDraw

    import scenes
    from engine import font

    out = BUILD / "stills"
    out.mkdir(parents=True, exist_ok=True)
    frames = []
    for t in args.times:
        img = scenes.render_frame(t, args.ss)
        frames.append((t, img))
        if not args.sheet:
            img.save(out / f"t_{t:07.2f}.png")
    if args.sheet:
        cols = args.cols
        rows = (len(frames) + cols - 1) // cols
        tw, th = 1920 // cols, 1080 // cols
        sheet = Image.new("RGB", (tw * cols, th * rows), (0, 0, 0))
        draw = ImageDraw.Draw(sheet)
        for k, (t, img) in enumerate(frames):
            x, y = (k % cols) * tw, (k // cols) * th
            sheet.paste(img.resize((tw, th), Image.LANCZOS), (x, y))
            draw.text((x + 8, y + 6), f"{t:.2f}s", font=font(20, "Bold"), fill=(255, 255, 0))
        path = out / f"sheet_{args.times[0]:07.2f}.png"
        sheet.save(path)
        print(path)
    else:
        print(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("all", "narrate", "render"):
        p = sub.add_parser(name)
        p.add_argument("--no-music", action="store_true", help="voiceover only, no soundtrack")
        p.add_argument("--fps", type=int, default=FPS)
        p.add_argument("--ss", type=int, default=2, help="supersampling factor")
        p.add_argument("--jobs", type=int, default=max(2, (os.cpu_count() or 4) - 2))
        p.add_argument("--chunks", type=int, default=36)
    p = sub.add_parser("stills")
    p.add_argument("times", type=float, nargs="+")
    p.add_argument("--sheet", action="store_true", help="one contact sheet instead of full frames")
    p.add_argument("--cols", type=int, default=2)
    p.add_argument("--ss", type=int, default=2)
    args = parser.parse_args()
    if args.command in ("all", "narrate"):
        narrate(args)
    if args.command in ("all", "render"):
        render(args)
    if args.command == "stills":
        stills(args)


if __name__ == "__main__":
    main()
