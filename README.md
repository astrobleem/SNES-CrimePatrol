<p align="center">
  <img src="assets/readme-hero.svg" alt="Crime Patrol SNES port workspace banner with FMV panels, a mouse hotspot cursor, and a crosshair" width="100%">
</p>

<h1 align="center">Crime Patrol (SNES Port Workspace)</h1>

<p align="center">
  <strong>First engine transplant for a Super Nintendo Crime Patrol port.</strong><br>
  FMV engine skeleton · SNES mouse input · timed rectangular hit zones · Mesen probe coverage
</p>

---

## Mission profile

Crime Patrol does not fit the inherited donor chapter model directly. This workspace is turning a donor SNES FMV runtime into a Crime Patrol-specific port by pairing FMV slices with rectangular hit zones, menu click regions, and mouse-driven targeting.

## Project pulse

| Track | Current state |
| --- | --- |
| Engine | Donor FMV skeleton staged and rebranded to produce `CrimePatrol.sfc`. |
| Input | Mouse-capable input from `SNES-SuperMonkeyIsland` is wired into the runtime. |
| Hit testing | `cp_click` events pack rectangular zones into the compiled event table. |
| Debugging | Mesen 2 plus the repo-local MCP server are set up for emulator probes. |
| Next visual milestone | Replace the temporary BG3 text `X` cursor with a final Crime Patrol crosshair. |

## Engine provenance

- FMV engine transplant source: donor SNES FMV engine
- Mouse/input transplant source: `SNES-SuperMonkeyIsland`
- Reverse-engineered game logic: [analysis/ghidra/gameplay_model.md](analysis/ghidra/gameplay_model.md)
- Reverse-engineered click/hotspot extractor: [analysis/ghidra/extract_clickable_regions.py](analysis/ghidra/extract_clickable_regions.py)

## What has been staged

- Donor FMV engine skeleton copied into this repo:
  - `src/`
  - `converter/`
  - `docs/`
  - `tools/`
  - `makefile`, `BUILD.md`, `QUICKREF.md`, `requirements.txt`, `project.conf.example`
- Monkey Island's mouse-capable `src/core/input.65816` and `src/core/input.h` replaced the donor joypad-only input module.
- First-layer rebrand applied:
  - ROM output renamed to `CrimePatrol.sfc`
  - MSU title changed to `CRIME PATROL`
  - boot/header text changed to Crime Patrol branding

## Crime Patrol content path

The current engine is still donor-flavored at runtime, but the Crime Patrol data path has started:

- Raw PC assets remain under `data/crimepack/`
- Extracted menu/hotspot database is generated into `data/crimepatrol/`
- Provisional Crime Patrol chapter XML is generated into `data/crimepatrol/events_provisional/`

Run:

```powershell
& C:\Users\chad\Miniconda3\python.exe `
  E:\gh\SNES-CrimePatrol\tools\generate_crimepatrol_content.py
```

That generates:

- `data/crimepatrol/menu_regions.json`
- `data/crimepatrol/hotspots.json`
- `data/crimepatrol/scene_manifest.json`
- `data/crimepatrol/event_manifest.json`
- provisional XML chapters built from the Ghidra hotspot extraction

## Debug tooling

The repo now includes the Mesen 2 emulator bundle and a repo-local MCP entrypoint:

- `mesen/` contains the emulator executable and debugging support files
- `.mcp.json` starts `tools/mesen_mcp_server.py`
- `.claude/agents/mesen-debugger.md` documents the intended Mesen debugging workflow

The Mesen MCP server is now pointed at `CrimePatrol.sfc` / `CrimePatrol.sym`.

## Runtime status

Crime Patrol needs timed rectangular hit zones and menu click regions, while the donor event model is directional/timing driven.

To start bridging that mismatch, `tools/xmlsceneparser.py` now recognizes `cp_click` events and packs:

- `arg0 = (left << 8) | right`
- `arg1 = (top << 8) | bottom`

That gets Crime Patrol rectangle data into the existing compiled event table format. `score` and `branch` are still preserved in the provisional XML/JSON manifests, but the inherited event compiler does not emit a third argument word for them yet.

The SNES runtime now has a first `cp_click` event implementation:

- the build graph now regenerates chapter include manifests from `chapter.id.*` files during normal builds, so new Crime Patrol chapters link without requiring `make clean`
- `src/object/event/Event.cp_click.65816` unpacks the packed rectangle and checks it against the normalized pointer
- `src/core/input.65816` maintains a hidden virtual pointer in pixel space and converts it to Crime Patrol's `0..100` normalized hit-test space
- mouse left click is remapped to `JOY_BUTTON_A`, so the event class uses the existing input trigger path
- `distribution/test_cp_click_probe.lua` now passes in Mesen, confirming a live `cp_click` object triggers when the normalized pointer is forced inside a sample hotspot
- the boot probe now launches a real Rookie Electronics Store FMV slice and overlays a visible BG3 text cursor on top of the video so pointer motion is visible in-emulator
- `distribution/test_cp_zone_000_hit.lua` now passes in Mesen, confirming the live Rookie Electronics Store hotspot transitions into the FMV-backed `cp_rookie_hit` chapter

## What is still missing

- the visible cursor is still a temporary BG3 text `X`, not a final crosshair implementation
- no runtime use of `score_delta` or `branch_code` yet
- the live FMV scene regression currently depends on address-pinned Mesen hooks that will need refresh after major rebuilds
- provisional Crime Patrol XML still lives outside the standard `data/events/` build path until the scene graph is promoted into real chapters

## Immediate next work

1. Replace the temporary BG3 text cursor with a final Crime Patrol crosshair.
2. Validate and generalize the FMV-backed hit/fail chapter pattern beyond `cp_zone_000`.
3. Replace donor title/menu scripts and assets with Crime Patrol-specific flow.
4. Convert provisional hotspot XML into a real scene/chapter graph instead of one-hotspot placeholder chapters.
5. Extend the compiler/runtime format so `score_delta` and `branch_code` survive into the ROM.
