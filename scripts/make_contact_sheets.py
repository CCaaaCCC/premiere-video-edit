#!/usr/bin/env python3
"""Extract representative video frames and, when Pillow is present, build labeled contact sheets."""
from __future__ import annotations
import argparse
import csv
import json
import shutil
import subprocess
import sys
from pathlib import Path

VIDEO_EXTS = {".mp4", ".mov", ".mxf", ".mkv", ".avi", ".webm", ".mts", ".m2ts"}


def duration(path: Path, ffprobe: str) -> float:
    p = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if p.returncode:
        raise RuntimeError(p.stderr.strip() or f"ffprobe failed for {path}")
    return float(p.stdout.strip())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path, help="Video file or directory")
    ap.add_argument("--output", type=Path, required=True, help="Output directory for frames and sheets")
    ap.add_argument("--samples", type=int, default=3, help="Frames per video (default: 3)")
    ap.add_argument("--columns", type=int, default=4, help="Contact-sheet columns (default: 4)")
    ap.add_argument("--thumb-width", type=int, default=320, help="Thumbnail width (default: 320 px)")
    ap.add_argument("--ffmpeg", default="ffmpeg")
    ap.add_argument("--ffprobe", default="ffprobe")
    args = ap.parse_args()
    if args.samples < 1 or args.columns < 1 or args.thumb_width < 64:
        ap.error("samples/columns must be positive and thumb-width must be >= 64")
    ffmpeg = shutil.which(args.ffmpeg) if not Path(args.ffmpeg).is_file() else args.ffmpeg
    ffprobe = shutil.which(args.ffprobe) if not Path(args.ffprobe).is_file() else args.ffprobe
    if not ffmpeg or not ffprobe:
        print("ERROR: ffmpeg and ffprobe are required.", file=sys.stderr)
        return 2
    root = args.root.expanduser().resolve()
    if not root.exists():
        print(f"ERROR: path does not exist: {root}", file=sys.stderr)
        return 2
    files = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in VIDEO_EXTS)
    out = args.output.expanduser().resolve()
    frames_dir = out / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    failures = []
    for i, path in enumerate(files, 1):
        try:
            dur = duration(path, ffprobe)
            if dur <= 0:
                raise RuntimeError("non-positive duration")
            for j in range(args.samples):
                t = dur * (j + 1) / (args.samples + 1)
                dst = frames_dir / f"{i:04d}_s{j+1:02d}.jpg"
                vf = f"scale={args.thumb_width}:180:force_original_aspect_ratio=decrease,pad={args.thumb_width}:180:(ow-iw)/2:(oh-ih)/2,setsar=1"
                cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t:.3f}", "-i", str(path), "-frames:v", "1", "-vf", vf, "-q:v", "3", str(dst)]
                p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
                if p.returncode or not dst.exists():
                    raise RuntimeError(p.stderr.strip() or "ffmpeg did not create a frame")
                entries.append({"index": i, "sample": j + 1, "time_seconds": round(t, 3), "source": str(path), "frame": str(dst)})
        except Exception as e:
            failures.append({"path": str(path), "error": str(e)})
            print(f"WARN: {path}: {e}", file=sys.stderr)
    (out / "frames.json").write_text(json.dumps({"root": str(root), "frames": entries, "errors": failures}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Keep a simple mapping for review even if Pillow is unavailable.
    with (out / "frames.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["index", "sample", "time_seconds", "source", "frame"])
        for e in entries:
            w.writerow([e["index"], e["sample"], e["time_seconds"], e["source"], e["frame"]])
    try:
        from PIL import Image, ImageDraw, ImageFont
        font = None
        for candidate in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\arial.ttf"):
            try:
                font = ImageFont.truetype(candidate, 15)
                break
            except OSError:
                pass
        font = font or ImageFont.load_default()
        per_sheet = args.columns * 4
        thumb_h = 180
        label_h = 28
        for page, offset in enumerate(range(0, len(entries), per_sheet), 1):
            chunk = entries[offset:offset + per_sheet]
            rows = (len(chunk) + args.columns - 1) // args.columns
            sheet = Image.new("RGB", (args.columns * args.thumb_width, rows * (thumb_h + label_h)), (20, 20, 20))
            draw = ImageDraw.Draw(sheet)
            for k, item in enumerate(chunk):
                image = Image.open(item["frame"]).convert("RGB")
                x = (k % args.columns) * args.thumb_width
                y = (k // args.columns) * (thumb_h + label_h)
                sheet.paste(image, (x, y))
                # Numeric IDs work with built-in fonts; full names remain in frames.csv.
                draw.text((x + 5, y + thumb_h + 5), f"{item['index']:04d} s{item['sample']}  {item['time_seconds']:.1f}s", fill=(255, 220, 0), font=font)
            sheet.save(out / f"contact_{page:03d}.jpg", quality=88)
    except ImportError:
        print("Pillow not installed; extracted frames are available individually and mapped in frames.csv.", file=sys.stderr)
    except Exception as e:
        print(f"WARN: contact-sheet assembly failed ({e}); individual frames are still available.", file=sys.stderr)
    print(f"Extracted {len(entries)} frames from {len(files)} videos to {out}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
