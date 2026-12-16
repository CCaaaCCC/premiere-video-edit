#!/usr/bin/env python3
"""Validate the technical properties of an exported MP4 using ffprobe."""
from __future__ import annotations
import argparse
import json
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path


def rate(value: str | None) -> float | None:
    if not value or value in {"0/0", "N/A"}:
        return None
    try:
        return float(Fraction(value))
    except (ValueError, ZeroDivisionError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file", type=Path)
    ap.add_argument("--duration", type=float, help="Expected duration in seconds")
    ap.add_argument("--width", type=int)
    ap.add_argument("--height", type=int)
    ap.add_argument("--fps", type=float)
    ap.add_argument("--tolerance", type=float, default=0.08, help="Allowed duration difference in seconds")
    ap.add_argument("--require-audio", action="store_true")
    ap.add_argument("--ffprobe", default="ffprobe")
    args = ap.parse_args()
    ffprobe = shutil.which(args.ffprobe) if not Path(args.ffprobe).is_file() else args.ffprobe
    if not ffprobe:
        print("ERROR: ffprobe not found.", file=sys.stderr)
        return 2
    file = args.file.expanduser().resolve()
    if not file.is_file() or file.stat().st_size == 0:
        print(f"ERROR: output file missing or empty: {file}", file=sys.stderr)
        return 2
    cmd = [ffprobe, "-v", "error", "-count_frames", "-show_entries",
           "format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate,avg_frame_rate,nb_frames,nb_read_frames,sample_rate,channels",
           "-of", "json", str(file)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode:
        print(p.stderr, file=sys.stderr)
        return 2
    data = json.loads(p.stdout)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    dur = float(data.get("format", {}).get("duration", 0) or 0)
    summary = {
        "file": str(file),
        "size_bytes": file.stat().st_size,
        "duration_seconds": dur,
        "video": None,
        "audio": None,
        "checks": [],
    }
    errors = []
    if video:
        summary["video"] = {
            "codec": video.get("codec_name"),
            "width": video.get("width"),
            "height": video.get("height"),
            "fps": rate(video.get("avg_frame_rate") or video.get("r_frame_rate")),
            "frames": int(video.get("nb_read_frames") or video.get("nb_frames") or 0),
        }
    else:
        errors.append("no video stream")
    if audio:
        summary["audio"] = {
            "codec": audio.get("codec_name"),
            "sample_rate": int(audio.get("sample_rate") or 0),
            "channels": int(audio.get("channels") or 0),
        }
    elif args.require_audio:
        errors.append("no audio stream")
    if args.duration is not None and abs(dur - args.duration) > args.tolerance:
        errors.append(f"duration {dur:.3f}s differs from expected {args.duration:.3f}s")
    if video and args.width is not None and int(video.get("width", 0)) != args.width:
        errors.append(f"width {video.get('width')} differs from expected {args.width}")
    if video and args.height is not None and int(video.get("height", 0)) != args.height:
        errors.append(f"height {video.get('height')} differs from expected {args.height}")
    if video and args.fps is not None:
        actual_fps = rate(video.get("avg_frame_rate") or video.get("r_frame_rate"))
        if actual_fps is None or abs(actual_fps - args.fps) > 0.02:
            errors.append(f"fps {actual_fps} differs from expected {args.fps}")
    summary["checks"] = errors or ["passed"]
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
