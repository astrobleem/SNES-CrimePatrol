# Crime Patrol for SNES

A playable MSU-1 campaign for a controller, SNES Mouse, Super Scope or Konami Justifier. Pick three cases in each of four ranks, play through 124 timed encounters, and clear Delta to finish. The six-round training course has no life penalty.

## Download & play

**First-time players need both downloads:**

1. [**Download CrimePatrol.sfc (ROM)**](https://github.com/astrobleem/SNES-CrimePatrol/releases/download/v0.4/CrimePatrol.sfc)
2. [**Download Crime Patrol Converter ZIP**](https://github.com/astrobleem/SNES-CrimePatrol/releases/download/converter-v0.1/CrimePatrol-Converter.zip) to convert your own original movies. No source checkout, WSL or ROM build required.

Extract the converter ZIP, put the downloaded ROM in its `prebuilt` folder, and follow [Convert the movies and play](#convert-the-movies-and-play) below. See [ROM release notes](https://github.com/astrobleem/SNES-CrimePatrol/releases/tag/v0.4).

## Upgrade an existing campaign

**Replace only `CrimePatrol.sfc` in the game folder.** Leave `CrimePatrol.msu`, every numbered `.pcm` and your saves in place. Standard movie, Store and range conversions work without Python or another conversion. The ROM still includes the MSU-1 seek fix and Konami Justifier support. An older Controls screen may say Scope because it is part of the video.

The old converter wrote each campaign's timing into its ROM. This player reads the timing from the MSU file at startup. For older packs it uses the chapter lengths to identify the timing for each case.

If you made custom cuts or reassigned failure clips in an older pack, keep a copy of the original ROM. See [custom conversions](BUILD.md#custom-conversions) if the player cannot recognize the timings.

Earlier campaign and mouse builds ran on a Super Nintendo with an FXPak Pro. The ROM swap and gun input checks for this version used Snes9x. Optical tracking on a CRT still needs a hardware test.

## Convert the movies and play

Use Python 3.10 or newer with pip, FFmpeg and FFprobe. The launchers use your existing NumPy and Pillow packages or install them in a local virtual environment. Place the separately downloaded ROM in the extracted kit’s `prebuilt` folder. The Windows conversion works without WSL or an assembler.

1. Keep your movie folder at `data\crimepack\Crime Patrol`, or drag the folder containing Rookie, Undercover, Swat and Delta onto the launcher.
2. Run **TryStore.cmd** for a quick hardware check. It converts Electronics Store and its available failure clips, then fills the other eleven cases with range targets. Choose Play → Assist → the first Rookie card. A first-window timeout should play the first failure clip and resume about two seconds before that window.
3. Run **BuildMovies.cmd** for the twelve-case build. It checks the mission timings first and reuses previously encoded clips. Large conversions can take several hours. Run the same command again after an interruption.
4. Copy the contents of **store-test** or **movies** into its own folder on the cartridge. Keep the matched `.sfc`, `.msu` and every numbered `.pcm` together. Launch **CrimePatrol.sfc**. The prebuilt ROM alone has no movie data.

For a complete range-only build without source video, see [BUILD.md](BUILD.md).

## Controls

| Action | Gamepad | SNES Mouse | Super Scope | Konami Justifier |
| --- | --- | --- | --- | --- |
| Move | D-pad, hold Y for precision | Move | Cursor button | Aim directly |
| Select or hit | A | Left | Trigger | Trigger |
| Reload or back | B | Right | Off-screen trigger | Off-screen trigger |
| Pause or resume | Start | Both together | Pause | Gun Start |

The pad and mouse work in either port. Use port 2 for the blue Justifier or Scope receiver and port 1 for a pad. On a CRT, open Controls, hold Select on the pad and shoot the center mark. The calibration lasts until reset or a change of gun. Only the blue Justifier controls this single-player game. Keep it offscreen until the reload registers. In Snes9x select Justifier on port 2 and use one pointing device at a time. While paused, use Back to return to the title and end the run.

Assist widens each side of the active zone by a quarter of its size. In movie cases, cyan corner marks give advance warning and gold means the window is open. Arcade uses the stored rectangles without guides. A valid hit scores once. A miss during an active window or a timeout costs a life. A continue keeps your points and retries the missed encounter. You start with three lives, seven continues and six shots per reload.

## Coverage

This SNES version uses the project's [124 extracted records](data/crimepatrol/hotspots.json) in source order within each case. Its menus, training, feedback sounds, HUD and progression are original to the port. The PC game's randomized subscenes, alternate cuts, talk clips and trailer menus are outside this build. The complete PC branch graph remains unresolved in the [gameplay notes](analysis/ghidra/gameplay_model.md).

The converter uses local media only. No commercial movies or converted soundtracks are included. Missing failure videos use a brief retry screen. Check `campaign.json` for the exact sources, missing clips and output timings. The known disc listing lacks `Delta/Nuclear Plant/death16.mpg` and `death21.mpg`.

See [build details and tests](BUILD.md) and the [hardware checklist](QUICKREF.md).

## Attract mode and Justifier tracking

The new attract mode previews four cases. Press Start to play or trigger to return to the title. Leave the title menu idle for about 25 seconds. The blue Justifier reticle holds steady for movement up to three pixels per axis. Shots and calibration use fresh beam coordinates.
