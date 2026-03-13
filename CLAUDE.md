# CLAUDE.md

This file carries forward useful workflow guidance from the donor FMV engine project and adapts it for Crime Patrol.

## Project focus

Crime Patrol is being ported onto a transplanted SNES FMV engine, with mouse-derived pointer support from `SNES-SuperMonkeyIsland`.

The current runtime already supports:

- WSL-based ROM builds
- MSU-1 FMV playback through the donor engine
- a first `cp_click` event class
- normalized hidden-pointer hit testing in `0..100` Crime Patrol space
- Mesen 2 testrunner integration through `tools/mesen_mcp_server.py`

## Build and debug

Builds run under WSL:

```bash
wsl -e bash -lc "cd /mnt/e/gh/SNES-CrimePatrol && make"
```

Primary artifacts:

- `build/CrimePatrol.sfc`
- `build/CrimePatrol.sym`
- `distribution/CrimePatrol.sfc`

Mesen lives in `mesen/`. The MCP entrypoint is `.mcp.json`, which starts `tools/mesen_mcp_server.py`.

## Current constraints

- `tools/mesen_mcp_server.py` is adapted for the Crime Patrol ROM/sym names.
- The `generate_test` path is still inherited from the donor workflow and is not yet Crime Patrol-aware.
- The current event compiler still emits only two event arg words, so `score_delta` and `branch_code` are not live in ROM yet.
- There is still no visible cursor sprite or aiming feedback.

## Reverse-engineering outputs already available

- `analysis/ghidra/gameplay_model.md`
- `analysis/ghidra/extract_clickable_regions.py`
- `data/crimepatrol/hotspots.json`
- `data/crimepatrol/menu_regions.json`

These define the frame windows and normalized click rectangles that need to be merged into the chapter/event pipeline.

## Immediate next steps

1. Restart the session so the repo-local Mesen MCP server can be loaded from `.mcp.json`.
2. Verify the Mesen MCP tools can build the ROM, look up symbols, and launch Lua snippets against `distribution/CrimePatrol.sfc`.
3. Add a visible cursor or crosshair sprite driven by the hidden pointer state.
4. Promote provisional Crime Patrol XML into real chapter flow under `data/events/`.
5. Extend the event format if `score_delta`, `branch_code`, or failure clip routing need to exist at runtime.
