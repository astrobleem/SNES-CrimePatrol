# Build and verification

## Local movies

The Windows launchers in [README.md](README.md) use the included HiROM. They accept the directory containing the four rank folders as an optional first argument. Conversion needs Python 3.10+, FFmpeg and FFprobe on PATH. The launchers also check for FFmpeg in the usual Windows install folders.

For the same operations from a terminal, start in the repository root.

```sh
python -m pip install -r requirements-campaign.txt
python tools/build_campaign.py --media "data/crimepack/Crime Patrol" --preflight-only
python tools/build_campaign.py --media "data/crimepack/Crime Patrol" --store-only --rom prebuilt/CrimePatrol.sfc --output store-test --cache .campaign-cache
python tools/build_campaign.py --media "data/crimepack/Crime Patrol" --rom prebuilt/CrimePatrol.sfc --output movies --cache .campaign-cache
```

The first check probes mission durations and rates without converting any frames. The default full build requires all twelve mission videos. It accepts both the Crime Patrol folder and its crimepack parent. With **--allow-range**, a missing case uses generated targets. **--store-only** specifically requires Electronics Store and generates targets for all other cases. Both modes reject ambiguous matches. If you have several versions of one scene, pass **--overrides choices.json** with relative paths like these.

```json
{
  "Delta/Hangar": "Delta/Hangar/hangar.mpg",
  "Rookie/Electronics Store/death1.mpg": "Rookie/Electronics Store/death1.mpg"
}
```

**--workers** sets the number of concurrent frame conversions (default 4). Completed encodes can be reused through the shared cache. A fresh build needs space for extracted frames, the encoded cache and the output package. Source movies remain untouched. **ListMovies.cmd** writes a separate inventory for diagnosing naming or duration problems.

## Build from source

On x86-64 Linux or WSL with GNU Make, Python and the above packages, use the bundled WLA-DX tools.

```sh
make -j4
make demo
make test
```

The first command writes the ROM and symbol file under `build`. The second creates the full range package in `distribution`. The ROM in `prebuilt` is for the Windows launcher. When changing assembly, pass **--rom build/CrimePatrol.sfc** or refresh the prebuilt copy. Keep media builds separate from `distribution` so running make preserves the converted files.

## How timing works

Each case uses one conversion of the complete source. Frame numbers are zero-based. The compiler maps an inclusive source window to a half-open output interval by rounding the start and the frame after the end upward at 24000/1001 fps. It uses the picture rate, since some MPEG-1 files report 60000/1001 as the field clock for 30000/1001 footage. Each normal chapter starts where the previous one ended, preserving the introduction and final tail. The builder rounds stereo sample boundaries at absolute frame positions so adjacent tracks concatenate exactly.

A movie clip with more than 48 frames of lead-in gets a separate retry chapter. Numbered chapters start at 32 for the encounters and training, 192 for failure videos, and 320 for short retries. The table index is the full 16-bit track ID. Only the low byte appears in the chapter's packed header.

New conversions keep the stock ROM byte-for-byte. The converter stores the 130 encounter records, case boundaries and source flags in the MSU file. Byte 31 is 0x43. The null chapter entry is followed by `CPM1`, the 2,134-byte table and a 16-bit sum of its little-endian words. The player reads the directory and table sequentially at boot and validates the signature, checksum and boundaries before play.

An older MSU has zero in byte 31. Each chapter has a four-byte header and a four-byte pointer per frame. The ROM derives lengths from adjacent offsets, skips empty slots and matches each case against known source clocks using the main cuts and short retries. The last cut may include the rest of the scene. Missing failure clips still use the retry screen. The player does this once, without additional seeks.

The SNES renders 256×160 using up to 512 4bpp patterns and eight background palettes. The sprite layer carries the HUD and pointer. The player counts completed uploads, so a slow read or pause cannot advance the game clock through a target. See [data notes](data/crimepatrol/README.md).

## Custom conversions

Older files omit some details. For example, decimal 59.94 and 60000/1001 can produce identical cuts in Airplane Drugs and Airport Terr. The player uses the disc clock in that situation, which can shift one target per case by one frame. Hand-edited failure assignments and unusual source rates can also require your original table.

For an older custom pack, either convert it once with the current converter or use `python tools/upgrade_input.py "G:\CrimePatrol\CrimePatrol.sfc"` from this checkout **before** replacing its original ROM. The optional helper backs up the installed ROM and preserves its exact campaign data and region. The ROM keeps the `CPDATA01` layout at 0xe0000 for these packs. A new MSU with embedded timing takes precedence.

## Regression checks

For CPU tests install py65 and make tmr4/py65816 available on PYTHONPATH. For console tests use an MSU-1 capable Snes9x libretro core and a matching `build/CrimePatrol.sym`. The frontend reads WRAM and compares rendered pixels. It sends regular controller inputs.

```sh
python tools/check_cp_input.py
python tools/check_msu_runtime.py
python tools/check_cp_player.py /path/to/snes9x_libretro.so
python tools/check_cp_player.py /path/to/snes9x_libretro.so --only justifier
python tools/check_cp_player.py /path/to/snes9x_libretro.so --only store --folder store-test
python tools/check_cp_player.py /path/to/snes9x_libretro.so --only movies --folder movies
```

The default console suite uses the generated range game. The store test requires the first failure clip and audible video tracks. The movies test requires the complete converted campaign. No emulator can confirm CRT operation, controller electrical timing or a particular SD card's seek behavior.
