#!/usr/bin/env python3
"""Build a Premiere-importable Final Cut Pro 7 XML timeline from an approved cutlist."""
from __future__ import annotations
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path


class CutlistError(ValueError):
    pass


def as_fraction(value) -> Fraction:
    try:
        return Fraction(str(value)).limit_denominator(1001)
    except (ValueError, ZeroDivisionError) as e:
        raise CutlistError(f"Invalid frame rate: {value!r}") from e


def xml_rate(rate: Fraction) -> tuple[str, str]:
    if rate.denominator == 1 and rate.numerator in {23, 24, 25, 30, 48, 50, 60, 120}:
        return str(rate.numerator), "FALSE"
    if rate.denominator == 1001 and rate.numerator in {24000, 30000, 60000, 120000}:
        return str(rate.numerator // 1000), "TRUE"
    raise CutlistError(f"Premiere XML helper supports integer fps or NTSC rates like 30000/1001; got {rate}")


def add_rate(parent: ET.Element, rate: Fraction) -> None:
    base, ntsc = xml_rate(rate)
    ET.SubElement(parent, "timebase").text = base
    ET.SubElement(parent, "ntsc").text = ntsc


def find_ffprobe(name: str) -> str:
    result = shutil.which(name) if not Path(name).is_file() else name
    if not result:
        raise CutlistError("ffprobe not found; install FFmpeg or pass --ffprobe")
    return result


def probe_media(path: Path, ffprobe: str) -> dict:
    p = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration:stream=codec_type,sample_rate,width,height", "-of", "json", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if p.returncode:
        raise CutlistError(f"ffprobe failed for {path}: {p.stderr.strip()}")
    try:
        data = json.loads(p.stdout)
        duration = float(data.get("format", {}).get("duration"))
    except (ValueError, TypeError, json.JSONDecodeError) as e:
        raise CutlistError(f"Could not read media metadata for {path}") from e
    streams = data.get("streams", [])
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    return {
        "duration_seconds": duration,
        "sample_rate": int(audio.get("sample_rate") or 48000),
        "stream_types": {s.get("codec_type") for s in streams},
    }


def resolve_assets(data: dict, cutlist_path: Path, ffprobe: str, fps: Fraction) -> dict:
    raw_assets = data.get("assets")
    if not isinstance(raw_assets, dict) or not raw_assets:
        raise CutlistError("assets must be a non-empty object")
    result = {}
    for key, raw in raw_assets.items():
        if not isinstance(raw, dict) or raw.get("kind") not in {"video", "audio", "still"}:
            raise CutlistError(f"Asset {key!r} must have kind: video, audio, or still")
        raw_path = Path(str(raw.get("path", ""))).expanduser()
        path = (cutlist_path.parent / raw_path).resolve() if not raw_path.is_absolute() else raw_path.resolve()
        if not path.is_file():
            raise CutlistError(f"Asset {key!r} does not exist: {path}")
        info = {"duration_seconds": None, "sample_rate": 48000} if raw["kind"] == "still" else probe_media(path, ffprobe)
        duration_sec = info["duration_seconds"]
        if raw["kind"] == "video" and "video" not in info["stream_types"]:
            raise CutlistError(f"Asset {key!r} is marked video but has no video stream: {path}")
        if raw["kind"] == "audio" and "audio" not in info["stream_types"]:
            raise CutlistError(f"Asset {key!r} is marked audio but has no audio stream: {path}")
        duration_frames = None if duration_sec is None else int(duration_sec * float(fps) + 1.0)
        result[key] = {
            "key": key,
            "path": path,
            "kind": raw["kind"],
            "duration_seconds": duration_sec,
            "duration_frames": duration_frames,
            "sample_rate": info["sample_rate"],
        }
    return result


def validate_clip(clip: dict, assets: dict, fps: Fraction, context: str, timeline_in: int | None = None) -> tuple[dict, int]:
    if not isinstance(clip, dict):
        raise CutlistError(f"{context}: clip entry must be an object")
    key = clip.get("asset")
    if key not in assets:
        raise CutlistError(f"{context}: unknown asset {key!r}")
    asset = assets[key]
    source_in = int(clip.get("source_in_frames", 0))
    length = int(clip.get("duration_frames", 0))
    if source_in < 0 or length <= 0:
        raise CutlistError(f"{context}: source_in_frames must be >=0 and duration_frames >0")
    if asset["kind"] == "still" and source_in != 0:
        raise CutlistError(f"{context}: still image source_in_frames must be 0")
    if asset["duration_frames"] is not None and source_in + length > asset["duration_frames"]:
        raise CutlistError(
            f"{context}: source range ends at frame {source_in + length}, but {key!r} is about {asset['duration_frames']} frames long"
        )
    result = {"asset": asset, "source_in": source_in, "duration": length, "note": str(clip.get("note", ""))}
    if timeline_in is not None:
        if timeline_in < 0:
            raise CutlistError(f"{context}: timeline_in_frames must be >=0")
        result["timeline_in"] = timeline_in
    return result, length


def windows_file_url(path: Path) -> str:
    uri = path.resolve().as_uri()
    if os.name == "nt" and uri.startswith("file:///" ):
        return uri.replace("file:///", "file://localhost/", 1)
    return uri


def safe_id(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_")
    return cleaned or "asset"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cutlist", type=Path, help="Approved cutlist JSON")
    ap.add_argument("--output", type=Path, required=True, help="Output XML path")
    ap.add_argument("--ffprobe", default="ffprobe")
    ap.add_argument("--overwrite", action="store_true", help="Allow replacing an existing XML")
    args = ap.parse_args()

    cutlist_path = args.cutlist.expanduser().resolve()
    output_path = args.output.expanduser().resolve()
    if not cutlist_path.is_file():
        print(f"ERROR: cutlist not found: {cutlist_path}", file=sys.stderr)
        return 2
    if output_path.exists() and not args.overwrite:
        print(f"ERROR: output already exists (choose a new path or pass --overwrite): {output_path}", file=sys.stderr)
        return 2
    try:
        data = json.loads(cutlist_path.read_text(encoding="utf-8"))
        if data.get("approved") is not True:
            raise CutlistError("Refusing to build: cutlist.approved must be true after explicit user approval")
        sequence = data.get("sequence", {})
        width, height = int(sequence.get("width", 0)), int(sequence.get("height", 0))
        duration_frames = int(sequence.get("duration_frames", 0))
        fps = as_fraction(sequence.get("fps", "25/1"))
        xml_rate(fps)
        if width <= 0 or height <= 0 or duration_frames <= 0:
            raise CutlistError("sequence requires positive width, height, and duration_frames")
        ffprobe = find_ffprobe(args.ffprobe)
        assets = resolve_assets(data, cutlist_path, ffprobe, fps)
        raw_video = data.get("video")
        if not isinstance(raw_video, list) or not raw_video:
            raise CutlistError("video must be a non-empty list")
        video = []
        cursor = 0
        for i, raw in enumerate(raw_video, 1):
            clip, length = validate_clip(raw, assets, fps, f"video clip {i}")
            if clip["asset"]["kind"] not in {"video", "still"}:
                raise CutlistError(f"video clip {i}: asset must be video or still")
            clip["start"] = cursor
            clip["end"] = cursor + length
            video.append(clip)
            cursor += length
        if cursor != duration_frames:
            raise CutlistError(f"video duration is {cursor} frames, sequence requires exactly {duration_frames}")

        audio_tracks = []
        for ti, raw_track in enumerate(data.get("audio_tracks", []), 1):
            clips = []
            for ci, raw in enumerate(raw_track.get("clips", []), 1):
                clip, length = validate_clip(raw, assets, fps, f"audio track {ti} clip {ci}")
                if clip["asset"]["kind"] != "audio":
                    raise CutlistError(f"audio track {ti} clip {ci}: asset must have kind audio")
                start = int(raw.get("timeline_in_frames", 0))
                if start + length > duration_frames:
                    raise CutlistError(f"audio track {ti} clip {ci}: timeline end exceeds sequence duration")
                clip["timeline_in"] = start
                clip["note"] = str(raw_track.get("name", f"A{ti}"))
                clips.append(clip)
            intervals = sorted((c["timeline_in"], c["timeline_in"] + c["duration"]) for c in clips)
            if any(intervals[i][0] < intervals[i - 1][1] for i in range(1, len(intervals))):
                raise CutlistError(f"audio track {ti} has overlapping clips; split them onto separate tracks")
            audio_tracks.append({"name": str(raw_track.get("name", f"A{ti}")), "clips": clips})

        root = ET.Element("xmeml", {"version": "5"})
        project = ET.SubElement(root, "project")
        ET.SubElement(project, "name").text = str(data.get("project_name", "Premiere Edit"))
        children = ET.SubElement(project, "children")
        seq = ET.SubElement(children, "sequence", {"id": "sequence-1"})
        ET.SubElement(seq, "name").text = str(sequence.get("name", data.get("project_name", "Sequence")))
        add_rate(ET.SubElement(seq, "rate"), fps)
        ET.SubElement(seq, "duration").text = str(duration_frames)
        timecode = ET.SubElement(seq, "timecode")
        add_rate(ET.SubElement(timecode, "rate"), fps)
        ET.SubElement(timecode, "string").text = "00:00:00:00"
        ET.SubElement(timecode, "frame").text = "0"
        ET.SubElement(timecode, "displayformat").text = "NDF"
        media = ET.SubElement(seq, "media")
        video_media = ET.SubElement(media, "video")
        fmt = ET.SubElement(video_media, "format")
        sample = ET.SubElement(fmt, "samplecharacteristics")
        ET.SubElement(sample, "width").text = str(width)
        ET.SubElement(sample, "height").text = str(height)
        pixel = ET.SubElement(sample, "pixelaspectratio")
        ET.SubElement(pixel, "numerator").text = "1"
        ET.SubElement(pixel, "denominator").text = "1"
        ET.SubElement(sample, "fielddominance").text = "none"
        video_track = ET.SubElement(video_media, "track")
        used_files = set()
        file_ids = {key: f"file-{safe_id(key)}-{i+1}" for i, key in enumerate(assets)}

        def add_file(parent: ET.Element, asset: dict) -> None:
            key = asset["key"]
            fid = file_ids[key]
            file_el = ET.SubElement(parent, "file", {"id": fid})
            if fid in used_files:
                return
            used_files.add(fid)
            ET.SubElement(file_el, "name").text = asset["path"].name
            ET.SubElement(file_el, "pathurl").text = windows_file_url(asset["path"])
            add_rate(ET.SubElement(file_el, "rate"), fps)
            file_duration = asset["duration_frames"]
            if file_duration is None:
                file_duration = max((x["source_in"] + x["duration"] for x in video if x["asset"]["key"] == key), default=duration_frames)
            ET.SubElement(file_el, "duration").text = str(max(1, file_duration))
            file_media = ET.SubElement(file_el, "media")
            if asset["kind"] in {"video", "still"}:
                v = ET.SubElement(file_media, "video")
                ch = ET.SubElement(v, "samplecharacteristics")
                ET.SubElement(ch, "width").text = str(width)
                ET.SubElement(ch, "height").text = str(height)
                pa = ET.SubElement(ch, "pixelaspectratio")
                ET.SubElement(pa, "numerator").text = "1"
                ET.SubElement(pa, "denominator").text = "1"
                ET.SubElement(ch, "fielddominance").text = "none"
            if asset["kind"] == "audio":
                a = ET.SubElement(file_media, "audio")
                ch = ET.SubElement(a, "samplecharacteristics")
                ET.SubElement(ch, "depth").text = "16"
                ET.SubElement(ch, "samplerate").text = str(asset["sample_rate"])

        def add_clipitem(track: ET.Element, clip: dict, clip_id: str, start: int, end: int) -> None:
            item = ET.SubElement(track, "clipitem", {"id": clip_id})
            ET.SubElement(item, "name").text = clip["note"] or clip["asset"]["path"].name
            ET.SubElement(item, "duration").text = str(clip["duration"])
            add_rate(ET.SubElement(item, "rate"), fps)
            ET.SubElement(item, "start").text = str(start)
            ET.SubElement(item, "end").text = str(end)
            ET.SubElement(item, "in").text = str(clip["source_in"])
            ET.SubElement(item, "out").text = str(clip["source_in"] + clip["duration"])
            add_file(item, clip["asset"])

        for i, clip in enumerate(video, 1):
            add_clipitem(video_track, clip, f"vclip-{i}", clip["start"], clip["end"])
        ET.SubElement(video_track, "enabled").text = "TRUE"
        ET.SubElement(video_track, "locked").text = "FALSE"

        if audio_tracks:
            audio_media = ET.SubElement(media, "audio")
            for ti, track_data in enumerate(audio_tracks, 1):
                track = ET.SubElement(audio_media, "track")
                for ci, clip in enumerate(track_data["clips"], 1):
                    start = clip["timeline_in"]
                    add_clipitem(track, clip, f"aclip-{ti}-{ci}", start, start + clip["duration"])
                ET.SubElement(track, "enabled").text = "TRUE"
                ET.SubElement(track, "locked").text = "FALSE"
        ET.SubElement(seq, "ismasterclip").text = "FALSE"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        ET.ElementTree(root).write(output_path, encoding="utf-8", xml_declaration=True)
        print(f"Wrote Premiere-importable XML: {output_path}")
        print(f"Sequence: {width}x{height}, {fps} fps, {duration_frames} frames; video clips: {len(video)}, audio tracks: {len(audio_tracks)}")
        print("Next: import the XML in Premiere, verify media is online, then Save As a native .prproj.")
        return 0
    except (CutlistError, json.JSONDecodeError, OSError, TypeError, KeyError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
