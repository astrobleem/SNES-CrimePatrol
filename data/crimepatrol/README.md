# Crime Patrol Generated Content

This directory contains scene, menu, and timed hotspot data for Crime Patrol.

From the repository root:

```powershell
python tools/generate_crimepatrol_content.py
```

Outputs:

- `menu_regions.json`
- `hotspots.json`
- `scene_manifest.json`
- `event_manifest.json`
- `events_provisional/*.xml`

The provisional XML uses `cp_click` events. The parser packs each rectangle into two argument words.
