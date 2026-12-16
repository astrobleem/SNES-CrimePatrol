# Crime Patrol Port Plan

> Historical design notes. See [the current build guide](../BUILD.md) for the playable campaign and test procedure.

## Chosen base

- Primary engine: transplanted from `SNES-SuperDragonsLairArcade`
- Input layer: `SNES-SuperMonkeyIsland` mouse-capable `src/core/input.*`

## Why this base

- Proven MSU-1 FMV playback on hardware already exists.
- The Dragon's Lair toolchain already compiles XML chapter/event timelines into compact assembly tables.
- Crime Patrol reverse engineering now provides normalized click geometry and frame windows that can be translated into that same offline content pipeline.

## Current data mapping

From the Ghidra extraction:

- chapter window:
  - `frame_start`
  - `frame_end`
- click rectangle:
  - `left`
  - `right`
  - `top`
  - `bottom`
- extra metadata:
  - `failure_clip`
  - `score_delta`
  - `branch_code`

Current provisional compiler packing in `tools/xmlsceneparser.py`:

- `arg0 = (left << 8) | right`
- `arg1 = (top << 8) | bottom`

This preserves the rectangle itself inside the existing fixed-width event table layout.

`score_delta` and `branch_code` are currently preserved only in the generated XML/JSON manifests. The inherited Dragon's Lair compiler currently emits only two argument words per event.

## Runtime bridge status

The Dragon's Lair runtime now has a first Crime Patrol click-zone bridge:

1. `src/object/event/Event.cp_click.65816` unpacks `arg0`/`arg1` into `left/right/top/bottom`
2. `src/core/input.65816` maintains a hidden pointer in `0..255 x 0..191` pixel space
3. that pointer is normalized each frame into Crime Patrol's `0..100` hit-test space
4. the event honors the inherited frame window from `Event.template.waitTimeline`
5. on `A` trigger inside the rectangle, it executes the configured event result target

This path is now validated in Mesen:

1. the live object stack contains `OBJID.Event.cp_click = $1c`
2. normalized pointer writes of `(80,30)` inside the extracted sample hotspot trigger the event
3. `distribution/test_cp_click_probe.lua` provides a repeatable testrunner check for that behavior
4. the build graph now regenerates chapter include manifests from `chapter.id.*` files during normal builds, so new Crime Patrol chapters link without a clean rebuild

Current probe status:

1. the ROM boots directly into a real Rookie Electronics Store FMV slice (`cp_zone_000`)
2. a visible BG3 text cursor now survives on top of the MSU video path in Mesen
3. the cursor follows both joypad and SNES mouse input in the live scene
4. `distribution/test_cp_zone_000_hit.lua` now proves the live Rookie hotspot transitions into the FMV-backed `cp_rookie_hit` chapter
5. `cp_rookie_fail` is also a real FMV-backed chapter sourced from `death1.mpg`, even though the automated regression currently exercises the hit branch only

What still remains:

1. replace the provisional BG3 `X` cursor with a final Crime Patrol crosshair implementation
2. validate the miss path and generalize hit/fail chapter generation beyond the first Rookie slice
3. extend the event format if `score_delta` and `branch_code` need to exist at runtime
4. promote provisional Crime Patrol XML into the real `data/events/` chapter graph
5. replace address-pinned live-scene tests with a more symbol-driven harness if the Mesen Lua API permits it

## Interim generation model

`tools/generate_crimepatrol_content.py` currently emits one provisional chapter per extracted hotspot plus one death chapter per unique failure clip.

That is not the final scene graph. It is a staging representation that:

- proves the extraction can be converted into Dragon's Lair-style XML
- keeps each hotspot self-contained
- gives the runtime event implementation a concrete test corpus

The final graph should consolidate hotspots back into real Crime Patrol scene chapters and represent menu pages separately from action scenes.

## Next session

1. replace the provisional BG3 text cursor with a proper crosshair implementation that the FMV path cannot hide
2. start converting the provisional Crime Patrol hotspot XML into real scene chapters under `data/events/`
3. validate the `cp_rookie_fail` miss path and then replicate the same pattern for the next real hotspot
4. decide whether failure clips, score deltas, and branch codes need a wider event data format
5. replace address-pinned Mesen hooks with a more symbol-driven regression path if practical

Imported debug/reference assets now available in the repo:

- `.mcp.json`
- `mesen/`
- `.claude/agents/mesen-debugger.md`
- `CLAUDE.md`
- `docs/donor_reference/`
