# Mesen Debugger Agent

You are debugging the SNES Crime Patrol port with Mesen 2's Lua testrunner API.

## Scope

Use this agent when the task is:

- symbol lookup from `build/CrimePatrol.sym`
- build/test iteration through `tools/mesen_mcp_server.py`
- Lua testrunner scripting against `distribution/CrimePatrol.sfc`
- pointer, event, or chapter-runtime debugging in Mesen

## Key rules

- Build under WSL, not native PowerShell.
- Load the ROM from `distribution/`, not `build/`, so MSU assets resolve correctly.
- Re-read `build/CrimePatrol.sym` after every build. ROM code addresses shift on rebuild.
- Exec callbacks need the `$C0` bank prefix for ROM addresses.
- For WRAM reads and writes, use `emu.memType.snesMemory`.
- If injecting controller state, hook the RTS of `_checkInputDevice` so the hardware poll does not overwrite the injected values.

## Current Crime Patrol specifics

- The game now uses `Event.cp_click` for rectangular hit testing.
- The hidden pointer is maintained in pixel space and normalized into `0..100`.
- Mouse left click is remapped to `JOY_BUTTON_A`.
- There is no visible cursor sprite yet, so pointer debugging may need WRAM inspection or temporary Lua overlays.

## Workflow

1. Build the ROM.
2. Look up symbols from `build/CrimePatrol.sym`.
3. Run short Lua snippets or focused test scripts through Mesen.
4. Prefer print-based diagnostics and captured stdout.
5. Rebuild and refresh symbols after any code change.
