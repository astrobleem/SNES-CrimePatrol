# Crime Patrol for SNES

A playable MSU-1 campaign for a controller, SNES Mouse, Super Scope or Konami Justifier. Pick three cases in each of four ranks, play through 124 timed encounters, and clear Delta to finish. The six-round training course has no life penalty.

## Get the ROM

Use [the included CrimePatrol.sfc](prebuilt/CrimePatrol.sfc) for the Justifier build.
The [published releases](https://github.com/astrobleem/SNES-CrimePatrol/releases) may use earlier input code.

The prebuilt file is the ROM only. It does not include the arcade video or audio. For the full campaign, use the converter below with your own source media and keep the `.sfc`, `.msu`, and `.pcm` files it produces together. The converter writes a ROM with timings for that particular media set.

The campaign and SNES Mouse were tested on a real Super Nintendo with an FXPak Pro. The Super Scope receiver was detected, but firing was not verified in that session. Justifier input was tested in Snes9x on NTSC and PAL. Optical tracking on a CRT still needs a hardware test.

## Upgrade an existing campaign

Use the source tree matching your build. From its root, run the following with the path to your installed ROM.

```powershell
py tools\upgrade_input.py "G:\CrimePatrol\CrimePatrol.sfc"
```

This saves the original as a numbered backup if needed, copies your campaign table and region into the new player, and recomputes the checksum. Keep the matching MSU and PCM files. The Controls page is part of the existing video and may still say Scope. The HUD in the ROM shows JUSTIFIER when the gun is aiming. Copying a stock ROM directly over a movie conversion would discard its timing information.

## Convert the movies and play

Use Python 3.10 or newer with pip, FFmpeg and FFprobe. The launchers use your existing NumPy and Pillow packages or install them in a local virtual environment. A compiled ROM is included in `prebuilt` so Windows conversion works without WSL or an assembler.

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
