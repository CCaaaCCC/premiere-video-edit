#!/usr/bin/env python3
"""Inventory video/audio assets with ffprobe; standard-library only."""
from __future__ import annotations
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

MEDIA_EXTS = {
    ".mp4", ".mov", ".mxf", ".mkv", ".avi", ".webm", ".mts", ".m2ts",
    ".mp3", ".wav", ".aac", ".m4a", ".flac", ".ogg", ".wma",
    ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp",
}


def probe(path: Path, ffprobe: str) -> dict:
    cmd = [
        ffprobe, "-v", "error", "-show_entries",
        "format=duration,size,format_name:stream=index,codec_type,codec_name,width,height,r_frame_rate,avg_frame_rate,sample_rate,channels,channel_layout",
        "-of", "json", str(path),
    ]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode:
        return {"path": str(path.resolve()), "error": p.stderr.strip() or f"ffprobe exit {p.returncode}"}
    try:
        data = json.loads(p.stdout)
    except json.JSONDecodeError as e:
        return {"path": str(path.resolve()), "error": f"Invalid ffprobe JSON: {e}"}
    fmt = data.get("format", {})
    streams = data.get("streams", [])
    return {
        "path": str(path.resolve()),
        "name": path.name,
        "format": fmt.get("format_name"),
        "duration_seconds": float(fmt["duration"]) if fmt.get("duration") else None,
        "size_bytes": int(fmt["size"]) if fmt.get("size") else path.stat().st_size,
        "streams": streams,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path, help="File or directory to scan recursively")
    ap.add_argument("--output", type=Path, help="Write inventory JSON here (default: stdout)")
    ap.add_argument("--ffprobe", default="ffprobe", help="ffprobe executable or full path")
    args = ap.parse_args()

    ffprobe = shutil.which(args.ffprobe) if not Path(args.ffprobe).is_file() else args.ffprobe
    if not ffprobe:
        print("ERROR: ffprobe not found. Install FFmpeg or pass --ffprobe.", file=sys.stderr)
        return 2
    root = args.root.expanduser().resolve()
    if not root.exists():
        print(f"ERROR: path does not exist: {root}", file=sys.stderr)
        return 2
    if root.is_file():
        files = [root]
    else:
        files = sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in MEDIA_EXTS)
    result = {
        "root": str(root),
        "file_count": len(files),
        "items": [probe(p, ffprobe) for p in files],
    }
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        out = args.output.expanduser().resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8")
        print(f"Wrote {len(files)} media records to {out}")
    else:
        print(text)
    errors = [x for x in result["items"] if "error" in x]
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
