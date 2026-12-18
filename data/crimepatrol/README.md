# Campaign data

The current build reads `hotspots.json` in file order. Keep each case contiguous. Each row carries an inclusive source frame interval, a normalized 0–100 rectangle, a score change and a failure path. The extracted branch codes are all zero. A nonzero code stops the compiler until the branch is understood.

[cp_campaign.py](../../tools/cp_campaign.py) builds the campaign table and legacy timing profiles. [build_campaign.py](../../tools/build_campaign.py) adapts it to the input movies. [main.script](../../src/main.script) handles progression and hit tests directly. Menu screens use their own pixel coordinates.

The other manifests and provisional XML are research material from the earlier extraction tools. Running `tools/generate_crimepatrol_content.py` regenerates those files and the source records. Normal game builds do not need that step.
