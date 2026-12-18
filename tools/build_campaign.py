#!/usr/bin/env python3
"""Build a matched ROM, MSU and soundtrack set from range cards or local video."""

from __future__ import annotations

import argparse
from functools import lru_cache
import json
import logging
from pathlib import Path
import struct
import tempfile

if __package__:
    from . import cp_campaign, cp_cards, cp_media
else:
    import cp_campaign, cp_cards, cp_media
from cp_video import msu_package

LOG = logging.getLogger(__name__)
RETRY_LEAD = 48
STORE_CASE = "Rookie/Electronics Store"


def _campaign_metadata(table):
    """CPM1 carries the exact encounter table and its little-endian word sum."""
    checksum = sum(struct.unpack("<1067H", table)) & 0xffff
    return b"CPM1" + table + struct.pack("<H", checksum)


def _add_clip(folder, chapters, cid, clip, start, stop):
    """Record a frame iterator. PCM is cut at the corresponding sample boundaries."""
    clip.pcm(start, stop, folder / f"CrimePatrol-{cid}.pcm")
    frames = (msu_package.MsuFrame(*parts) for parts in clip.frames(start, stop))
    chapters.append((cid, stop - start, frames, b""))


def _preflight(cases, sources):
    """Check every source before encoding. FFprobe durations are estimates."""
    ffmpeg = cp_media.frame_extract.find_ffmpeg()
    errors = []
    for name, path in sources.items():
        info = cp_media.frame_extract.get_video_info(path, ffmpeg)
        if not info or info["fps"] <= 0:
            errors.append(f"{name}: cannot determine frame rate for {path}. Check the file and FFprobe.")
            continue
        stop = 0
        try:
            for entry in cases[name]:
                first, end = cp_campaign.window(entry, info["fps"])
                if first < stop:
                    raise ValueError(f"overlapping windows at frame {first}")
                stop = end
        except ValueError as exc:
            errors.append(f"{name}: {exc}")
            continue
        duration = info["duration_s"]
        required = stop / cp_media.frame_extract.TARGET_FPS_FLOAT
        LOG.info("%s: %.3f fps, %.2f s, last window ends at %.2f s",
                 name, info["fps"], duration, required)
        # MPEG container timing can be off by several pictures. Check the
        # precise decoded frame count at chapter creation, including shortfalls.
        if duration <= 0:
            LOG.warning("%s: unknown duration, will verify after decoding", name)
        elif required > duration + 1.0:
            errors.append(f"{name}: {path} is too short ({duration:.2f} s, need {required:.2f} s)")
    if errors:
        raise ValueError("Media preflight failed:\n" + "\n".join(errors))
    LOG.info("Media preflight passed for %d of %d video cases", len(sources), len(cases))


def build(rom, output, media=None, overrides=None, allow_range=False, workers=4, cache=None,
          preflight_only=False, store_only=False):
    if workers < 1:
        raise ValueError("Worker count must be positive")
    if store_only and output and Path(output).resolve().name.casefold() == "movies":
        raise ValueError("Use a separate output directory such as store-test for --store-only")
    cases = cp_campaign.read_cases()
    rows = cp_campaign.records()
    if rom is not None:
        rom = Path(rom).read_bytes()
        cp_campaign.patch_rom(rom, rows)  # Validate before starting a long encode.
    if media is not None:
        media = Path(media)
        selected = {STORE_CASE: cases[STORE_CASE]} if store_only else cases
        hotspots = [row for group in selected.values() for row in group]
        sources, paths = cp_media.resolve_media(
            media, hotspots, overrides, allow_missing=allow_range and not store_only)
        failures = {row["failure_clip"]: path for row, path in zip(hotspots, paths)}
        _preflight(selected, sources)
        if preflight_only:
            return
    else:
        sources, failures = {}, {}

    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output, prefix=".campaign-") as work:
        work = Path(work)
        stage = work / "stage"
        chapters, deaths = [], {}
        mode = "demo" if media is None else "store" if store_only else "media"
        report = {"mode": mode, "cases": [],
                  "windows": [], "unresolved_failures": [], "range_cases": []}

        @lru_cache(maxsize=None)
        def load(path):
            LOG.info("Reading %s", path)
            if cache is not None:
                return cp_media.cached_clip(path, cache, workers)
            return cp_media.encode_clip(path, work, workers)

        cp_cards.add_menus(stage, chapters)
        for case, (name, entries) in enumerate(cases.items()):
            path = sources.get(name)
            first_index = cp_campaign.BOUNDS[case]
            info = {"name": name, "first": first_index, "count": len(entries),
                    "video": path.relative_to(media).as_posix() if path else None}
            report["cases"].append(info)
            if path:
                clip = load(path)
                info.update(fps=clip.fps, frames=clip.count)
            else:
                report["range_cases"].append(name)
                if media is not None and not store_only:
                    LOG.warning("No source for %s. Using range graphics.", name)
            start = 0
            for local, entry in enumerate(entries):
                i = first_index + local
                row = rows[i]
                detail = {"index": i, "case": name, "chapter": row[8],
                          "rect": row[2:6], "score": row[6]}
                if path is None:
                    cp_cards.add_range(stage, chapters, i, row[2:6])
                else:
                    first, stop = cp_campaign.window(entry, clip.fps)
                    if not start <= first < stop <= clip.count:
                        raise ValueError(f"{name} window {i} at [{first}, {stop}) does not fit "
                                         f"the remaining clip [{start}, {clip.count})")
                    # The final chapter includes the mission outro. All others abut.
                    end = clip.count if local == len(entries) - 1 else stop
                    row[0:2] = [first - start, stop - start - 1]
                    _add_clip(stage, chapters, row[8], clip, start, end)
                    if row[0] > RETRY_LEAD:
                        row[7] = 320 + i
                        _add_clip(stage, chapters, row[7], clip, first - RETRY_LEAD, end)
                    detail.update(clip_start=start, clip_stop=end, retry_chapter=row[7])
                    start = stop
                    fail = failures[entry["failure_clip"]]
                    if fail is None:
                        report["unresolved_failures"].append(entry["failure_clip"])
                    else:
                        if fail not in deaths:
                            death = load(fail)
                            deaths[fail] = 192 + i
                            _add_clip(stage, chapters, deaths[fail], death, 0, death.count)
                        row[9] = deaths[fail]
                        detail["failure_video"] = fail.relative_to(media).as_posix()
                detail.update(first=row[0], last=row[1], failure_chapter=row[9])
                report["windows"].append(detail)

        for i in range(cp_campaign.BOUNDS[-2], len(rows)):
            cp_cards.add_range(stage, chapters, i, rows[i][2:6])

        report["unresolved_failures"] = sorted(set(report["unresolved_failures"]))
        report["chapters"] = {cid: count for cid, count, _, _ in chapters}
        movies = [info["video"] is not None for info in report["cases"]]
        table = cp_campaign.pack(rows, movies)
        LOG.info("Writing %d chapters", len(chapters))
        msu_package._write_msu(stage / "CrimePatrol.msu", chapters,
                               msu_package.MSU_TITLE, msu_package.FPS, msu_package.BPP,
                               metadata=_campaign_metadata(table))
        # Older players still need a per-conversion copy of the same table.
        marker_offset = cp_campaign.OFFSET + len(cp_campaign.MARKER) + len(table)
        if not rom.startswith(cp_campaign.AUTO_MARKER, marker_offset):
            rom = cp_campaign.patch_rom(rom, rows, movies=movies)
        (stage / "CrimePatrol.sfc").write_bytes(rom)
        (stage / "campaign.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        for file in sorted(stage.iterdir()):
            file.replace(output / file.name)
    LOG.info("Wrote %s (%d video cases, %d range cases)", output, len(sources), len(cases)-len(sources))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true", help="Use generated range graphics for every case")
    mode.add_argument("--media", type=Path, help="Directory of supplied videos")
    parser.add_argument("--overrides", type=Path, help="JSON file mapping case or failure names to videos")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--allow-range", action="store_true",
                           help="Use range graphics for missing cases")
    selection.add_argument("--store-only", action="store_true",
                           help="Use the Electronics Store video and range graphics for all other cases")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--cache", type=Path, help="Keep encoded media for subsequent builds")
    parser.add_argument("--preflight-only", action="store_true",
                        help="Check mission video rates and durations without encoding")
    parser.add_argument("--rom", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.demo and (args.overrides or args.allow_range or args.store_only or args.cache
                      or args.preflight_only):
        parser.error("--overrides, --allow-range, --store-only, --cache and --preflight-only require --media")
    if not args.preflight_only and (not args.rom or not args.output):
        parser.error("Specify both --rom and --output to build the game")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        build(args.rom, args.output, args.media, args.overrides, args.allow_range,
              args.workers, args.cache, args.preflight_only, args.store_only)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
