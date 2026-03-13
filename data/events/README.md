# Event XMLs

This directory contains the XML chapter/event descriptions consumed by `tools/xmlsceneparser.py`.

## Current State

The folder is mixed on purpose:

- inherited XML content from the transplanted FMV engine
- new Crime Patrol event XML used to bring up the first live gameplay slices

The active Crime Patrol work is centered on promoting extracted hotspot data into real scene chapters under this path.

## Output Path

Each XML file can be compiled into:

- `chapter.script`
- `chapter.data`

Those generated files are then pulled into the ROM via the chapter include manifests.

## Crime Patrol Direction

For Crime Patrol, XML chapters are being used to represent:

- frame windows
- rectangular click zones
- success/failure chapter branches

If you encounter inherited donor XML here, treat it as scaffolding rather than the final game identity.
