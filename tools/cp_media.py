#!/usr/bin/env python3
"""Index local clips and convert each source once for frame-accurate chapter cuts.

    python tools/cp_media.py inventory "data/crimepack/Crime Patrol" --output media.json

Overrides are a JSON object mapping mission folders or individual failure paths
to video filenames relative to the selected root. Both keys and paths accept
forward slashes and Windows separators.
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
import logging
from pathlib import Path
import re
import shutil
import struct
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "converter"))
from cp_video import audio_extract, frame_extract

LOG = logging.getLogger(__name__)
VIDEO_EXTENSIONS = {".avi", ".m2v", ".m4v", ".mkv", ".mov", ".mp4", ".mpeg", ".mpg", ".vob", ".webm", ".wmv"}
FRAME_LENGTHS = struct.Struct("<HHH")
SAMPLES_PER_FRAME = audio_extract.AUDIO_SAMPLE_RATE / Fraction(frame_extract.TARGET_FPS)
SAMPLE_BYTES = 4  # 16-bit stereo


def _videos(root):
    if not root.is_dir():
        raise FileNotFoundError(f"Media directory not found: {root}")
    return sorted((p for p in root.rglob("*") if p.is_file() and
                   (p.suffix.casefold() in VIDEO_EXTENSIONS or re.fullmatch(r"death\d+mpg", p.name, re.I))),
                  key=lambda p: p.as_posix().casefold())


def inventory(root):
    """List relative names and timing metadata without copying media."""
    root = Path(root)
    ffmpeg = frame_extract.find_ffmpeg()
    result = []
    for path in _videos(root):
        info = frame_extract.get_video_info(path, ffmpeg)
        row = {"path": path.relative_to(root).as_posix(), "bytes": path.stat().st_size}
        if info:
            row.update(info)
        else:
            row["error"] = "Could not probe video. Check the file and FFprobe installation."
        result.append(row)
    return result


def _key(name):
    # One extracted failure name has a missing dot, e.g. death49mpg.
    return re.sub(r"(death\d+)mpg$", r"\1.mpg", name.replace("\\", "/").casefold())


def _slug(name):
    return re.sub(r"[^a-z0-9]", "", name.casefold())


def _select(name, candidates, root):
    if len(candidates) > 1:
        choices = ", ".join(p.relative_to(root).as_posix() for p in candidates)
        raise ValueError(f"Ambiguous video for {name}: {choices}. Specify a media override.")
    return candidates[0] if candidates else None


def resolve_media(root, hotspots, overrides=None, *, allow_missing=False):
    """Return mission sources and one optional failure clip per input hotspot."""
    root = Path(root)
    folders = defaultdict(list)
    files = defaultdict(list)
    for path in _videos(root):
        relative = path.relative_to(root)
        files[_key(relative.as_posix())].append(path)
        parts = list(relative.parent.parts)
        while parts and _slug(parts[0]) in ("crimepack", "crimepatrol"):
            parts.pop(0)
        folders[_key("/".join(parts))].append(path)

    fail_names = [entry["failure_clip"].replace("\\", "/") for entry in hotspots]
    groups = dict.fromkeys(name.rsplit("/", 1)[0] for name in fail_names)
    custom = {}
    if overrides is not None:
        mapping = json.loads(Path(overrides).read_text(encoding="utf-8-sig"))
        if not isinstance(mapping, dict):
            raise ValueError("Media overrides must be a JSON object mapping names to relative filenames")
        known = {_key(name) for name in [*groups, *fail_names]}
        for name, value in mapping.items():
            k = _key(name)
            if k not in known or k in custom:
                raise ValueError(f"Unknown or duplicate media override: {name}")
            if not isinstance(value, str) or not value:
                raise ValueError(f"Expected relative video filename for {name}")
            # An explicit case-sensitive match can disambiguate two case variants.
            candidates = files.get(_key(value), [])
            exact = root / value.replace("\\", "/")
            custom[k] = exact if exact in candidates else _select(name, candidates, root)
            if custom[k] is None:
                raise FileNotFoundError(f"Override for {name} not found under {root}: {value}")

    sources = {}
    missing = []
    for group in groups:
        key = _key(group)
        if key in custom:
            sources[group] = custom[key]
            continue
        candidates = [p for p in folders[key] if not p.name.casefold().startswith("death")]
        preferred = [p for p in candidates if _slug(p.stem) == _slug(group.split("/")[-1])]
        source = _select(group, preferred or candidates, root)
        if source is None:
            missing.append(group)
        else:
            sources[group] = source
    if missing and not allow_missing:
        raise FileNotFoundError(f"Missing mission videos under {root}: {', '.join(missing)}. "
                                "Check the media directory or provide media overrides.")

    failures = {}
    for name in dict.fromkeys(fail_names):
        group, leaf = _key(name).rsplit("/", 1)
        candidates = folders[group]
        preferred = [p for p in candidates if _key(p.name) == leaf]
        alternate = [p for p in candidates if _key(p.stem) == Path(leaf).stem]
        failures[name] = custom.get(_key(name)) or _select(name, preferred or alternate, root)
    missing = [name for name, path in failures.items()
               if path is None and name.rsplit("/", 1)[0] in sources]
    if missing:
        LOG.warning("%d missing failure clips, using the fallback screen. First missing file: %s",
                    len(missing), missing[0])
    return sources, [failures[name] for name in fail_names]


def _sample_index(frame):
    # Round absolute sample boundaries so adjacent chapters match the original PCM.
    return round(frame * SAMPLES_PER_FRAME)


@dataclass
class EncodedClip:
    """Disk-backed clip. Frame ranges are zero-based, stop-exclusive at 24000/1001."""

    fps: float  # Source clock only, for converting the caller's hotspot timestamps.
    _positions: list[int]
    _video: Path
    _audio: Path

    @property
    def count(self):
        return len(self._positions)

    def _check(self, start, stop):
        if not 0 <= start < stop <= self.count:
            raise ValueError(f"Invalid frame range [{start}, {stop}) for {self.count} frames")

    def frames(self, start, stop):
        """Yield raw (tiles, tilemap, palette) bytes in display order."""
        self._check(start, stop)
        with self._video.open("rb") as stream:
            stream.seek(self._positions[start])
            for index in range(start, stop):
                lengths = FRAME_LENGTHS.unpack(stream.read(FRAME_LENGTHS.size))
                parts = tuple(stream.read(n) for n in lengths)
                if tuple(map(len, parts)) != lengths:
                    raise OSError(f"Truncated frame {index} in {self._video}")
                yield parts

    def pcm(self, start, stop, dest):
        """Write a separate MSU-1 track for a slice, with no copied header in the samples."""
        self._check(start, stop)
        first = _sample_index(start)
        left = (_sample_index(stop) - first) * SAMPLE_BYTES
        header = audio_extract.MSU1_AUDIO_HEADER
        with self._audio.open("rb") as source, Path(dest).open("wb") as target:
            source.seek(len(header) + first * SAMPLE_BYTES)
            target.write(header)
            while left:
                data = source.read(min(left, 1024 * 1024))
                if not data:
                    raise OSError(f"Truncated audio in {self._audio}")
                target.write(data)
                left -= len(data)


def _encode_frames(paths, dest, workers):
    from cp_video import tile_convert

    # Keep only a small queue of frames in memory; long sequences often contain
    # identical consecutive PNGs, which can share a single conversion.
    positions = []
    pending = deque()
    last = task = None
    with ThreadPoolExecutor(max_workers=workers) as pool, dest.open("wb") as stream:
        for i in range(len(paths)):
            while len(pending) < 2 * workers and i + len(pending) < len(paths):
                png = Path(paths[i + len(pending)])
                digest = hashlib.sha256(png.read_bytes()).digest()
                if digest != last:
                    task = pool.submit(tile_convert.convert_frame_to_bytes, png)
                    last = digest
                pending.append(task)
            parts = pending.popleft().result()
            positions.append(stream.tell())
            stream.write(FRAME_LENGTHS.pack(*map(len, parts)))
            stream.writelines(parts)
            if (i + 1) % 240 == 0:
                LOG.info("Encoded %d/%d frames", i + 1, len(paths))
    return positions


def encode_clip(path, workdir, workers=4):
    """Extract one clip once; keep a reusable frame stream and PCM in workdir."""
    if not isinstance(workers, int) or workers < 1:
        raise ValueError("At least one encoding worker is required")
    path, workdir = Path(path), Path(workdir)
    if not path.is_file():
        raise FileNotFoundError(f"Video not found: {path}")
    ffmpeg = frame_extract.find_ffmpeg()
    info = frame_extract.get_video_info(path, ffmpeg)
    if not info or info["fps"] <= 0:
        raise ValueError(f"Could not determine the frame rate for {path}. Check the file and FFprobe.")
    workdir.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="cp-", dir=workdir))
    try:
        video, audio = folder / "frames.bin", folder / "audio.pcm"
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            # Normalized hotspot coordinates refer to the complete image, including edges.
            count = frame_extract.extract_frames(path, temp, ffmpeg=ffmpeg,
                                                 scale_mode=frame_extract.SCALE_STRETCH)
            if not count:
                raise ValueError(f"No video frames extracted from {path}")
            samples = _sample_index(count)
            try:
                audio_extract.extract_audio_from_video(path, audio, ffmpeg=ffmpeg,
                                                       target_samples=samples)
            except audio_extract.NoAudioStreamError:
                with audio.open("wb") as stream:
                    stream.write(audio_extract.MSU1_AUDIO_HEADER)
                    stream.truncate(stream.tell() + samples * SAMPLE_BYTES)
            positions = _encode_frames(frame_extract.get_extracted_frames(temp), video, workers)
        return EncodedClip(info["fps"], positions, video, audio)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def _digest(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def cached_clip(path, cache, workers=4):
    """Reuse a completed encode only if both the input and converter still match."""
    from cp_video import tile_convert, tiledpalettequant

    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    inputs = (path, __file__, frame_extract.__file__, audio_extract.__file__,
              tile_convert.__file__, tiledpalettequant.__file__)
    key = hashlib.sha256("".join(map(_digest, inputs)).encode()).hexdigest()
    index, video, audio = (cache / (key + ext) for ext in (".json", ".bin", ".pcm"))
    if index.exists():
        try:
            data = json.loads(index.read_text(encoding="utf-8"))
            positions = data["positions"]
            if (data["key"] == key and data["fps"] > 0 and positions and positions[0] == 0
                    and data["video"] == _digest(video) and data["audio"] == _digest(audio)):
                LOG.info("Using cached frames and sound for %s", path)
                return EncodedClip(data["fps"], positions, video, audio)
        except (OSError, KeyError, TypeError, ValueError):
            pass
        LOG.warning("Rebuilding incomplete or damaged cache for %s", path)

    # Stage on the same filesystem. Publish the index last so an interrupted
    # build can never mark partial frame or audio files as finished.
    with tempfile.TemporaryDirectory(dir=cache) as work:
        clip = encode_clip(path, work, workers)
        data = {"key": key, "fps": clip.fps, "positions": clip._positions,
                "video": _digest(clip._video), "audio": _digest(clip._audio)}
        pending = Path(work) / "index.json"
        pending.write_text(json.dumps(data), encoding="utf-8")
        clip._video.replace(video)
        clip._audio.replace(audio)
        pending.replace(index)
        return EncodedClip(clip.fps, clip._positions, video, audio)


def main():
    parser = argparse.ArgumentParser(description="List local clips with duration and frame rate")
    parser.add_argument("command", choices=["inventory"])
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path, help="Save a JSON listing instead of writing to stdout")
    args = parser.parse_args()
    try:
        listing = json.dumps(inventory(args.root), indent=2) + "\n"
        if args.output:
            if args.output.suffix.casefold() != ".json":
                parser.error("Choose a .json filename for the inventory")
            args.output.write_text(listing, encoding="utf-8")
        else:
            print(listing, end="")
    except OSError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
