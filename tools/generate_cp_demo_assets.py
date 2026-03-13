#!/usr/bin/env python3
from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from generate_msu_data import MAX_TILES, pad_tilemap, reduce_tiles


ROOT = Path(__file__).resolve().parents[1]
FPS = 23.9777

DEMO_ROOT = ROOT / "data" / "crimepatrol" / "msu_demo"
OUT_MSU = ROOT / "distribution" / "CrimePatrol.msu"


@dataclass(frozen=True)
class DemoSpec:
    chapter_name: str
    chapter_id: int
    source_video: Path
    start_frame: int
    duration_frames: int


SPECS = [
    DemoSpec(
        chapter_name="cp_zone_000",
        chapter_id=75,
        source_video=ROOT / "data" / "crimepack" / "Crime Patrol" / "Rookie" / "Electronics Store" / "electronicsstore.mpg",
        start_frame=400,
        duration_frames=96,
    ),
    DemoSpec(
        chapter_name="cp_rookie_hit",
        chapter_id=76,
        source_video=ROOT / "data" / "crimepack" / "Crime Patrol" / "Rookie" / "Electronics Store" / "electronicsstore.mpg",
        start_frame=496,
        duration_frames=72,
    ),
    DemoSpec(
        chapter_name="cp_rookie_fail",
        chapter_id=77,
        source_video=ROOT / "data" / "crimepack" / "Crime Patrol" / "Rookie" / "Electronics Store" / "death1.mpg",
        start_frame=0,
        duration_frames=46,
    ),
]


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def build_demo_chapter(spec: DemoSpec) -> int:
    source_chapter = ROOT / "data" / "chapters" / spec.chapter_name
    if not spec.source_video.exists():
        raise SystemExit(f"Missing source video: {spec.source_video}")
    if not source_chapter.exists():
        raise SystemExit(f"Missing source chapter folder: {source_chapter}")

    demo_chapter = DEMO_ROOT / spec.chapter_name
    demo_chapter.mkdir(parents=True, exist_ok=True)

    for stale in demo_chapter.glob("video_*.gfx_video.*"):
        stale.unlink()

    for stale in demo_chapter.glob("chapter.id.*"):
        stale.unlink()

    src_id = next(source_chapter.glob("chapter.id.*"), None)
    if src_id is None:
        raise SystemExit(f"Missing chapter id file in {source_chapter}")
    shutil.copy2(src_id, demo_chapter / f"chapter.id.{spec.chapter_id:03d}")

    start_seconds = spec.start_frame / FPS
    duration_seconds = spec.duration_frames / FPS
    png_pattern = demo_chapter / "video_%06d.gfx_video.png"

    run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            f"{start_seconds:.6f}",
            "-t",
            f"{duration_seconds:.6f}",
            "-i",
            str(spec.source_video),
            "-vf",
            "fps=24000/1001,scale=256:192",
            str(png_pattern),
        ]
    )

    pngs = sorted(demo_chapter.glob("video_*.gfx_video.png"))
    if not pngs:
        raise SystemExit(f"No PNG frames were extracted for {spec.chapter_name}")

    for png in pngs:
        base = png.with_suffix("")
        pal_file = Path(str(base) + ".palette")
        tile_file = Path(str(base) + ".tiles")
        map_file = Path(str(base) + ".tilemap")
        run(
            [
                "python3",
                str(ROOT / "tools" / "gfx_converter.py"),
                "--tool",
                "gracon",
                "-palettes",
                "2",
                "-infile",
                str(png),
                "-outfilebase",
                str(base),
            ]
        )
        reduce_tiles(str(tile_file), str(map_file), str(pal_file), max_tiles=MAX_TILES)
        pad_tilemap(str(map_file))

    return len(pngs)


def main() -> None:
    frame_counts: dict[str, int] = {}
    for spec in SPECS:
        frame_counts[spec.chapter_name] = build_demo_chapter(spec)

    run(
        [
            "python3",
            str(ROOT / "tools" / "msu1blockwriter.py"),
            "-title",
            "CRIME PATROL",
            "-infilebase",
            str(DEMO_ROOT),
            "-outfile",
            str(OUT_MSU),
        ]
    )

    print(f"Wrote {OUT_MSU}")
    for spec in SPECS:
        print(f"{spec.chapter_name}: {frame_counts[spec.chapter_name]} frames")


if __name__ == "__main__":
    main()
