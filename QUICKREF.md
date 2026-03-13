# Crime Patrol Quick Reference

## Build

```bash
# Clean rebuild
wsl -e bash -lc "cd /mnt/e/gh/SNES-CrimePatrol && make clean && make"

# Fast rebuild
wsl -e bash -lc "cd /mnt/e/gh/SNES-CrimePatrol && make"
```

## Content Generation

```bash
# Generate extracted Crime Patrol metadata
wsl -e bash -lc "cd /mnt/e/gh/SNES-CrimePatrol && python3 tools/generate_crimepatrol_content.py"

# Regenerate current demo FMV assets
wsl -e bash -lc "cd /mnt/e/gh/SNES-CrimePatrol && python3 tools/generate_cp_demo_assets.py"
```

## Emulator Testing

```bat
:: Run a checked-in Lua test with Mesen 2
cmd.exe /c "cd /d <project>\distribution && <project>\mesen\Mesen.exe --testrunner CrimePatrol.sfc test_cp_zone_000_hit.lua > out.txt 2>&1"
```

## Useful Files

- ROM: `build/CrimePatrol.sfc`
- Symbol table: `build/CrimePatrol.sym`
- MSU data: `distribution/CrimePatrol.msu`
- Runtime hotspot test: `distribution/test_cp_click_probe.lua`
- Live branch test: `distribution/test_cp_zone_000_hit.lua`
- Ghidra gameplay notes: `analysis/ghidra/gameplay_model.md`

## Current Scene Probe

- Boot path enters `crimepatrol_probe`
- Probe launches `cp_zone_000`
- Live hotspot success branches to `cp_rookie_hit`
- Live hotspot failure branches to `cp_rookie_fail`

## Notes

- Refresh Mesen hook addresses after major rebuilds.
- `make clean` removes build outputs and regenerates chapter manifests.
- Commercial media and generated FMV-derived assets are ignored by `.gitignore`.
