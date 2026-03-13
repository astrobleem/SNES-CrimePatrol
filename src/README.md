# Source Scripts Overview

This directory contains the engine and flow-control scripts for the SNES Crime Patrol port.

## Current Runtime Shape

The current boot path is intentionally narrow:

```text
boot.65816 -> main.script -> crimepatrol_probe -> cp_zone_000
```

That path exists to prove the current Crime Patrol bridge pieces:

- MSU-backed FMV playback
- normalized pointer input
- `Event.cp_click`
- live branching into FMV-backed follow-up chapters

## Important Scripts

- `main.script`: boots the current Crime Patrol probe flow
- `msu1.script`: inherited MSU helper logic used by the port
- `scene_router.script`, `title_screen.script`, and many level scripts: inherited donor-era scripts that are still present but are not the final Crime Patrol front end

## Current Crime Patrol Focus

The active work is in:

- the boot probe
- Crime Patrol chapter/event wiring
- pointer and click handling
- replacing inherited menu/title flow with Crime Patrol-specific flow

If you see donor-era chapter names or menu scripts here, treat them as inherited scaffolding unless they are referenced by the current Crime Patrol boot path.
