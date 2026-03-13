# Crime Patrol Generated Content

This directory is for Crime Patrol-specific generated data, separate from the transplanted Dragon's Lair sample content in `data/events/` and `data/chapters/`.

Current generator:

```powershell
& C:\Users\chad\Miniconda3\python.exe `
  E:\gh\SNES-CrimePatrol\tools\generate_crimepatrol_content.py
```

Outputs:

- `menu_regions.json`
- `hotspots.json`
- `scene_manifest.json`
- `event_manifest.json`
- `events_provisional/*.xml`

The XML currently uses a provisional `cp_click` event type. The parser packs rectangle data into the existing 3 argument slots, but the SNES runtime event class still needs to be implemented.
