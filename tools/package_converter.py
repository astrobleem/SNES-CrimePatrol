#!/usr/bin/env python3
"""Package the end-user media converter; never include the ROM or source media."""
import argparse
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
FILES = ['START-HERE.txt', 'BuildMovies.cmd', 'TryStore.cmd', 'ListMovies.cmd', 'requirements-campaign.txt', 'tools/build_campaign.py', 'tools/cp_art.py', 'tools/cp_cards.py', 'tools/cp_campaign.py', 'tools/cp_media.py', 'data/crimepatrol/hotspots.json', 'data/crimepatrol/README.md', 'converter/cp_video/__init__.py', 'converter/cp_video/audio_extract.py', 'converter/cp_video/frame_extract.py', 'converter/cp_video/msu_package.py', 'converter/cp_video/preview.py', 'converter/cp_video/superfamiconv.py', 'converter/cp_video/tile_convert.py', 'converter/cp_video/tiledpalettequant.py']

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'CrimePatrol-Converter.zip')
    args = parser.parse_args()
    # Explicit allowlist: locally acquired movies, ROMs and caches are excluded.
    with ZipFile(args.output, 'w', compression=ZIP_DEFLATED) as archive:
        for name in FILES:
            archive.write(ROOT / name, name)
        archive.writestr('prebuilt/PUT-ROM-HERE.txt',
                         'Place the separately downloaded CrimePatrol.sfc in this folder.\n')
    print(args.output)

if __name__ == '__main__':
    main()
