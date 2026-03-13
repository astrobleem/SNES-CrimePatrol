# Tools Overview

This folder contains the build, conversion, and debugging helpers for the SNES Crime Patrol port workspace.

## Primary Crime Patrol Tools

| Tool | Purpose |
| --- | --- |
| `generate_crimepatrol_content.py` | Convert extracted Crime Patrol hotspot/menu data into repo-local manifests and provisional event content |
| `generate_cp_demo_assets.py` | Build the current demo FMV asset pack for `cp_zone_000`, `cp_rookie_hit`, and `cp_rookie_fail` |
| `xmlsceneparser.py` | Convert chapter/event XML into `chapter.script` and `chapter.data` files |
| `mesen_mcp_server.py` | Mesen automation server for build, symbol lookup, test execution, and screenshots |
| `generate_ld_frame_table.py` | Build the ROM lookup table for chapter frame offsets |

## Core Build Tools

| Tool | Purpose |
| --- | --- |
| `wla-dx-9.5-svn/` | Bundled WLA-DX 9.3 assembler/linker |
| `gfx_converter.py` | Graphics conversion wrapper |
| `gracon.py` | Legacy Python graphics converter |
| `animationWriter.py` / `animationWriter_sfc.py` | Sprite/background animation converters |
| `msu1blockwriter.py` | Packages chapter frame data into `.msu` |
| `msu1pcmwriter.py` | Wraps WAV input as MSU-1 PCM |

## Testing

The current checked-in test path is Mesen-based:

- `distribution/test_cp_click_probe.lua`
- `distribution/test_cp_zone_000_hit.lua`

Use `mesen_mcp_server.py` or the Mesen testrunner to execute them after rebuilding.

## Legacy Note

Some tools in this directory still come from the donor FMV engine and retain older naming or workflows. They remain useful as reference material, but the current Crime Patrol build path is defined by:

- `README.md`
- `BUILD.md`
- `QUICKREF.md`

If a script description uses older donor-game terminology, treat it as inherited context unless it is directly used by the current Crime Patrol workflow above.
