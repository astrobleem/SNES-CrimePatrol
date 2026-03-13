# Crime Patrol Build Guide

This document describes the current build and debugging workflow for the SNES Crime Patrol port workspace.

## Current Outputs

- ROM: `build/CrimePatrol.sfc`
- Copied ROM: `distribution/CrimePatrol.sfc`
- Symbol table: `build/CrimePatrol.sym`
- Optional MSU data: `distribution/CrimePatrol.msu`

## Standard Build

```bash
# Clean rebuild
wsl -e bash -lc "cd /mnt/e/gh/SNES-CrimePatrol && make clean && make"

# Fast rebuild
wsl -e bash -lc "cd /mnt/e/gh/SNES-CrimePatrol && make"
```

The ROM currently builds as a Crime Patrol port on top of the transplanted FMV engine.

## Crime Patrol Content Generation

Two repo-local generators matter right now:

```bash
# Generate Crime Patrol manifests and provisional hotspot content
wsl -e bash -lc "cd /mnt/e/gh/SNES-CrimePatrol && python3 tools/generate_crimepatrol_content.py"

# Generate the current demo MSU assets for the Rookie Electronics Store slice
wsl -e bash -lc "cd /mnt/e/gh/SNES-CrimePatrol && python3 tools/generate_cp_demo_assets.py"
```

`generate_crimepatrol_content.py` produces extracted metadata under `data/crimepatrol/`.

`generate_cp_demo_assets.py` builds the current FMV-backed demo chapters used by:

- `cp_zone_000`
- `cp_rookie_hit`
- `cp_rookie_fail`

## Included Toolchain

- `tools/wla-dx-9.5-svn/`: bundled WLA-DX 9.3 assembler/linker
- `tools/gfx_converter.py` and `tools/gracon.py`: SNES graphics conversion
- `tools/xmlsceneparser.py`: XML-to-assembly chapter/event conversion
- `tools/msu1blockwriter.py` and `tools/msu1pcmwriter.py`: MSU packaging
- `tools/mesen_mcp_server.py`: repo-local Mesen automation

## Testing

The current regression path is Mesen-based:

```bash
# Build first
wsl -e bash -lc "cd /mnt/e/gh/SNES-CrimePatrol && make"
```

Then run the Lua tests from Mesen MCP or from the Mesen testrunner. The important checked-in tests are:

- `distribution/test_cp_click_probe.lua`
- `distribution/test_cp_zone_000_hit.lua`

## Common Gotchas

- `make clean` removes `build/` and regenerates chapter include manifests.
- Chapter manifests now regenerate during normal builds when `chapter.id.*` files change.
- ROM addresses shift after rebuilds; refresh any hardcoded Mesen exec hooks from `build/CrimePatrol.sym`.
- Commercial source media and generated FMV-derived assets are intentionally ignored by `.gitignore`.

## Legacy Note

Some donor-engine tooling is still present in `tools/` for reference. If a document or helper uses older donor-game terminology, treat it as inherited background material unless this guide or `README.md` says it is part of the current Crime Patrol path.
