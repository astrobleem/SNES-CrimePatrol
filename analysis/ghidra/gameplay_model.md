# Crime Patrol gameplay model

## Status

The live Ghidra MCP server is now usable again. The notes below combine the existing exports with fresh decompilation from the Ghidra MCP.

## High-level architecture

- `entry` calls `FUN_0040a060`, which is the real application bootstrap.
- `FUN_0040a060` sets up:
  - COM and DirectShow objects for MPEG playback.
  - The main `Crime Patrol` window.
  - Two child windows: `ScoreWindow` and `BulletWindow`.
  - Custom cursors (`cursor1.cur`, `cursor2.cur`).
  - HUD bitmaps (`BulletCase.bmp`, `BulletTip.bmp`, `target.bmp`, `apply.bmp`).
  - Optional light-gun support through `ActGSDev.DLL`.
- Video playback is handled by `FUN_004037f0`, which builds a DirectShow graph, binds video rendering to the main window, registers a notify window, and starts playback.
- Startup lands in `FUN_00407250`, which loads `Trailers/CPIntro.mpg`, sets scene state `DAT_00411280 = 0`, initializes the hotspot/death table through `FUN_00401460`, and starts the first playback flow.

## Core game model

The game is mostly a video player plus a large scene database:

- `DAT_00411280` is the primary scene/state id.
- `DAT_004113f0` is a sub-scene variant selector used for follow-on segments.
- `FUN_00401460` is the central scene table. It hardcodes, per scene:
  - Frame ranges.
  - Rectangular hit zones.
  - The failure clip to play on a miss or wrong shot.
  - A few extra control flags/values, likely score or branching metadata.

The helper calls inside `FUN_00401460` appear to define interactive windows:

- `FUN_00401240(...)`
- `FUN_00401300(...)`

Both helpers look like "register hotspot" routines. Their arguments line up as:

- frame start
- frame end
- rectangle left/right/top/bottom
- failure MPEG path
- flags / penalty / branch fields

Fresh decompilation confirms the storage model:

- `FUN_00401240(...)` initializes the head of the active hotspot list.
- `FUN_00401300(...)` appends another hotspot entry.
- Each hotspot node stores:
  - frame start / frame end
  - rectangle bounds
  - failure clip path
  - a flag controlling whether another node is chained
  - two extra integers used as branch / seek / scoring metadata

## Scene/state map

The strings table plus `FUN_00401460` gives a good map of how the campaign is chunked.

### Rookie

- `1`: `Rookie/Practice/practice.mpg`
- `0x32`: `MENUS/RookieSelection.mpg`
- `2`: `Rookie/Electronics Store`
- `3`: `Rookie/Gang`
- `4`: `Rookie/Warehouse`
- `0x63` / decimal `99`: later `Rookie/Warehouse` continuation block

### Undercover

- `5`: `Undercover/Airplane Drugs`
- `6`: `Undercover/Stolen Cars`
- `7`: `Undercover/Strip Bar`
- `0x60`: later `Undercover/Stolen Cars` continuation
- `0x5f`: later `Undercover/Stolen Cars` continuation
- `0x62`: `Undercover/Strip Bar`
- `0x61`: later `Undercover/Strip Bar` continuation

### SWAT

- `8`: `Swat/Bank Robbery`
- `9`: `Swat/Drug Lab 2`
- `10`: `Swat/Drug Lab 1`
- `0x5e`: `Swat/Bank Robbery`
- `0x5d`: later `Swat/Bank Robbery` continuation
- `0x5c`: `Swat/Drug Lab 1` continuation
- `0x5b`: later `Swat/Drug Lab 1` continuation

### Delta

- `0x0b`: `Delta/Airport Terr`
- `0x5a`: later `Delta/Airport Terr` continuation
- `0x59`: later `Delta/Airport Terr` continuation
- `0x0c`: `Delta/Nuclear Plant`
- `0x58`, `0x57`, `0x56`, `0x55`, `0x0e`: later `Delta/Nuclear Plant` continuation blocks
- `0x0d`: `Delta/Hangar`
- `0x54`, `0x53`, `0x52`, `0x51`: later `Delta/Hangar` continuation blocks

## What the windows do

- `FUN_00404040` creates the `ScoreWindow` and `BulletWindow` child windows and resets a few UI globals.
- `FUN_004041e0` paints the ammo HUD:
  - it draws up to 12 bullet slots using `BulletCase.bmp` and `BulletTip.bmp`
  - `DAT_00411484` is the current ammo count
- `FUN_0040b540` is the transparent bitmap blitter used by the HUD.
- `FUN_0040b850` opens a full-screen `GunCalibration` window.

## Click coordinate model

The main window proc converts raw mouse input into a normalized logical grid before calling `FUN_0040a460(x, y)`:

- `x = round(100 * mouse_x / render_width)`
- `y = round(100 * mouse_y / render_height)`
- both axes are treated as `0..100`

That normalization happens in the `WM_LBUTTONDOWN` path before the call to `FUN_0040a460()`. If the game is windowed it uses the client rect. If the fullscreen flag is set it falls back to system metrics. The same normalized coordinate space is reused by the light-gun polling path on timer `0xe9`.

For the SNES recreation, the important consequence is that Crime Patrol does not store menu clicks or gameplay hit zones in video pixels. It stores them in a small abstract `0..100` space and compares the current pointer position against that space.

## Active hotspot structure

`FUN_00401240()` and `FUN_00401300()` build a linked list of active hotspots. The current node is pointed to by `DAT_00411178`.

The node layout is now clear enough to treat it as data:

- `+0x00`: `frame_start`
- `+0x04`: `frame_end`
- `+0x08`: failure / branch clip path string
- `+0x10c`: `left`
- `+0x110`: `right`
- `+0x114`: `top`
- `+0x118`: `bottom`
- `+0x11c`: score / counter delta applied on success
- `+0x120`: branch code / special continuation selector
- `+0x124`: end-of-chain flag
- `+0x12c`: next node pointer

During the `0xca` timer poll:

- the engine waits until the current media position is inside `[frame_start, frame_end]`
- it copies the rectangle into `DAT_00411458..DAT_00411464`
- it enables click acceptance through `DAT_00411504`

On click, `FUN_0040a460()` compares the normalized `(x, y)` against that active rectangle.

Difficulty `1` expands each hot zone before the click check:

- horizontal and vertical extents are enlarged by 25% on each side
- the expanded rectangle is then clamped back into `0..100`

Difficulty `2` uses the raw rectangle exactly as stored in the hotspot node.

This is the exact behavior the SNES engine will need if it wants to match PC hit detection instead of approximating it.

## Exact menu regions

These are the exact normalized rectangles tested directly in `FUN_0040a460()`.

### Main menu (`DAT_004115c4`)

- `x=61..95`, `y=30..53`
  - clear main-menu state and load `MENUS/difficulty.mpg`
- `x=57..88`, `y=51..63`
  - clear main-menu state and load `MENUS/Trailers.mpg`
- `x=62..82`, `y=64..78`
  - quit path

### Difficulty menu (`DAT_004115c0`)

- `x=10..55`, `y=72..91`
  - set `DAT_00411488 = 1`, then enter `FUN_004076d0()`
- `x=58..90`, `y=72..91`
  - set `DAT_00411488 = 2`, then enter `FUN_004076d0()`

### Continue menu (`DAT_004115c8`)

- `x=61..95`, `y=30..53`
  - continue / route back into the difficulty flow
- `x=59..95`, `y=61..78`
  - decline continue; sets failure state and seeks to the end clip

### Trailer browser (`DAT_004115cc`)

- return button: `x=37..63`, `y=87..100`
- left column `x=7..35`
  - `y=17..32`: `Trailers/DLintro.mpg`
  - `y=33..48`: `Trailers/MDintro.mpg`
  - `y=49..64`: `Trailers/WSJRintro.mpg`
  - `y=65..82`: `Trailers/SPintro.mpg`
- middle column `x=36..64`
  - `y=17..32`: `Trailers/SAintro.mpg`
  - `y=33..48`: `Trailers/MD2intro.mpg`
  - `y=49..64`: `Trailers/CPintro.mpg`
  - `y=65..82`: `Trailers/OTintro.mpg`
- right column `x=65..95`
  - `y=17..32`: `Trailers/DL2intro.mpg`
  - `y=33..48`: `Trailers/BHIntro.mpg`
  - `y=49..64`: `Trailers/DWIntro.mpg`
  - `y=65..82`: `Trailers/fdintro.mpg`

### Campaign selection (`DAT_0041150c`)

The campaign-selection screen uses page-local hardcoded boxes. `DAT_00411270` chooses the page.

- page `0` Rookie
  - `x=9..31`, `y=9..46`: scene `1` `Rookie/Practice`
  - `x=27..50`, `y=39..77`: scene `2` `Rookie/Electronics Store`
  - `x=51..72`, `y=39..77`: scene `3` `Rookie/Gang`
  - `x=70..92`, `y=9..46`: scene `4` `Rookie/Warehouse`
- page `1` Undercover
  - `x=10..37`, `y=26..78`: scene `5` `Undercover/Airplane Drugs`
  - `x=38..64`, `y=26..78`: scene `6` `Undercover/Stolen Cars`
  - `x=65..92`, `y=26..78`: scene `7` `Undercover/Strip Bar`
- page `2` SWAT
  - `x=10..37`, `y=26..78`: scene `10` `Swat/Drug Lab 1`
  - `x=38..64`, `y=26..78`: scene `8` `Swat/Bank Robbery`
  - `x=65..92`, `y=26..78`: scene `9` `Swat/Drug Lab 2`
- page `3` Delta
  - `x=10..37`, `y=26..78`: scene `13` `Delta/Hangar`
  - `x=38..64`, `y=26..78`: scene `12` `Delta/Nuclear Plant`
  - `x=65..92`, `y=26..78`: scene `11` `Delta/Airport Terr`

Each selection is additionally gated by its completion flag, so a finished mission stops accepting clicks even if the cursor is inside the box.

## Confirmed function roles

- `FUN_00403b40(path)`
  - load and switch the currently playing MPEG clip in the DirectShow graph
  - validates the file path first
- `FUN_00401420(frame)`
  - seek the current clip to a target frame/time position
- `FUN_00404750()`
  - mission launcher
  - maps `DAT_00411280` to the main scene MPEG path
  - starts playback and arms timer `0xca`
  - for most action scenes, rebuilds the hotspot list with `FUN_00401460()`
- `FUN_00406520()`
  - campaign selection/menu flow
  - picks Rookie, Undercover, SWAT, or Delta selection screens depending on mission completion flags
  - if every Delta branch is complete, it jumps straight into the final Delta scene
- `FUN_004066c0()`
  - trailer browser menu
  - loads `MENUS/Trailers.mpg`
- `FUN_00406800()`
  - choose a mission-family-specific talk/debrief clip after a successful branch
  - examples:
    - Rookie: `Rookie/OfficerTalk/r*.mpg`
    - Undercover: `Undercover/Agent/u*.mpg`
    - SWAT: `Swat/Swat Talk/s*.mpg`
    - Delta: `Delta/Delta Talk/d*.mpg`
- `FUN_00406c60()`
  - alternate post-success transition helper
  - selects a smaller set of campaign-specific talk clips, then re-arms the success-state flags
- `FUN_004075c0()`
  - main menu loader
  - loads `MENUS/Main.mpg`
- `FUN_00407530()`
  - difficulty menu loader
  - loads `MENUS/difficulty.mpg`
- `FUN_004076d0()`
  - resets campaign/session state and returns to the selection/menu flow
- `FUN_00404de0()`, `FUN_00404fc0()`, `FUN_004051a0()`, `FUN_004058b0()`, `FUN_00406260()`, and related functions
  - scene-specific continuation jumpers
  - set `DAT_004113f0` to a sub-scene variant number
  - rebuild the hotspot list via `FUN_00401460()`
  - seek to a mission-specific frame offset
  - restart timer `0xca`
- `FUN_00401060()`
  - play `GUNSHOT.wav`
  - increments the shot counter
- `FUN_00401140()`
  - play `nobullets.wav`
- `FUN_00404650()`
  - toggle video audio mute/unmute

## Input / gun support

- `FUN_00409f90` dynamically loads `ActGSDev.DLL`.
- It resolves:
  - `GS_TranslateDeviceData`
  - `GS_SetResolutionRange`
  - `GS_UnlockResolution`
  - `GS_SetCalibrationMode`
  - `GS_GetHandheldRange`
  - `GS_SetHandheldRange`
  - `GS_GetHandheldMode`
  - `GS_SetHandheldMode`
- If the DLL is missing, the game falls back cleanly by disabling that path.

That strongly suggests the title supports an external light-gun device, with mouse-style fallback likely elsewhere in the message loop.

## Other notable behavior

- `FUN_0040a060` looks for `c:\md2\md2a.exe` and launches it if present. This is not required for normal startup; it is an optional sidecar executable.
- `FUN_0040bcb0` opens a file in `notepad.exe`, so there is likely a help/readme/debug menu path somewhere.
- The strings table shows all major menu and scene media names directly in the executable, including:
  - `MENUS/Main.mpg`
  - `MENUS/Continue.mpg`
  - `MENUS/difficulty.mpg`
  - `Trailers/CPIntro.mpg`
  - `Rookie/OfficerTalk/*.mpg`
  - `Swat/Swat Talk/*.mpg`
  - `Delta/Delta Talk/*.mpg`
  - mission clips and many `death*.mpg` branches

## Best current hypothesis

The executable is not simulating gameplay in a deep way. It is orchestrating pre-rendered MPEG clips:

- play a scene clip
- watch frame position / event timing
- enable one or more hit windows during specific frame intervals
- if the player shoots a valid target in-range, continue to the next scene/sub-scene
- otherwise jump to a matching `death*.mpg` clip

This means the real "game logic" is mostly:

- current scene id
- current variant/sub-scene id
- frame-window hotspot list
- ammo / HUD state
- media graph event handling

Fresh decompilation of `FUN_0040a460` confirms that this is the main click handler:

- It receives click coordinates.
- It decrements ammo (`DAT_00411484`) on each shot attempt.
- If the current UI mode is a menu, it interprets the click as:
  - main menu selection
  - difficulty selection
  - trailer selection
  - campaign/episode selection
- If gameplay is active, it checks the click against the current hotspot node (`DAT_00411178`) and:
  - plays the gunshot sound
  - treats out-of-zone shots as misses
  - seeks within the clip or branches to a new clip on success
  - falls into the configured failure clip on miss / wrong target

It also contains the rectangle tables for the trailer grid and the campaign-selection screen, so menu navigation is hardcoded exactly the same way as combat hotspots.

## Progression / unlock observations

`FUN_00406520()` is especially useful because it shows how episode unlocks work:

- Rookie menu is shown first.
- If all Rookie completion flags are set, the code advances to Undercover.
- If all Undercover completion flags are set, it advances to SWAT.
- If all SWAT completion flags are set, it advances to Delta.
- If all Delta completion flags are set, it jumps straight into the final Delta mission block instead of another menu.

That implies the many small globals such as `DAT_00410abc`, `DAT_00410c9c`, `DAT_004111cc`, `DAT_00410ed0`, and similar are per-episode completion flags.

Fresh decompilation of `FUN_00406dc0()` confirms that this is exactly what happens at clip completion:

- On a normal mission clear, it sets per-mission completion flags based on `DAT_00411280`.
- Some later-stage clears trigger an extra talk/debrief clip before returning to selection.
- After a clear, the code either:
  - plays a debrief/talk clip,
  - returns to the campaign-selection flow,
  - or shows the continue screen if the player is out of lives but still has continues.

## Lives / continues / ammo

The runtime counters are now clear:

- `DAT_00411484`
  - current ammo in the HUD
  - initialized to `6`
  - decremented in `FUN_0040a460()` on each shot attempt
- `DAT_0041143c`
  - lives / failures remaining before a continue is needed
  - initialized to `3` in `FUN_004072c0()`
- `DAT_00411440`
  - continues remaining
  - initialized to `7` in `FUN_004072c0()`
- `DAT_004115bc`
  - out-of-lives state; if set when a clip ends, the game goes to the continue flow

The continue logic is handled by:

- `FUN_00407650()`
  - load `MENUS/Continue.mpg`
- `FUN_00406740()`
  - hard reset back toward the intro/trailer flow when no continues remain

## Timer-driven flow

The timer-driven state machine is now clear enough to describe at the message level:

- Timer `0xca`
  - the main gameplay/clip poll timer
  - restarted constantly by mission launchers and scene-continuation jumpers
  - governs active clip progression and hotspot timing
- Timer `0xc8`
  - deferred HUD / child-window refresh
  - sets a busy flag, calls `FUN_00404370()`, kills itself, then clears the flag
- `FUN_00406dc0()`
  - the clip-end / media-event dispatcher
  - handles successful mission completion, post-success talk clips, campaign unlock flags, continue handling, and returns to menus
- Timer `0xc9`
  - used after `nobullets.wav`
  - kills itself and re-arms the empty-gun sound gate through `DAT_0040e064 = 1`
- Timer `0xcc`
  - seeks to frame `1` through `FUN_00401420(1)`
  - calls `FUN_0040b830()`
  - kills itself
- Timer `0xcd`
  - sets `DAT_00411594 = 1`
- Timer `0xce`
  - calls `FUN_004041a0()` and kills itself
  - several continuation helpers arm this for a short post-transition HUD refresh
- Timer `0xcf`
  - if ammo is nonzero, calls the gunshot / click feedback path at `FUN_00401020()`
  - then refreshes the HUD with `FUN_004041a0()` and kills itself
- Timer `0xd0`
  - a short click gate
  - kills itself and restores `DAT_0040e05c = 1`, allowing the next left-click to enter `FUN_0040a460()`
- Timer `0xe9`
  - armed during the main-window `WM_CREATE` path at `120 ms`
  - polls `ActGSDev.DLL`
  - normalizes gun coordinates against the client area
  - calls `FUN_0040a460()` when the light gun reports a shot, so gun and mouse both converge on the same click handler

The `0xca` handler is the real engine loop:

- It queries the current media position from the DirectShow graph and stores it in `DAT_00410d00` / `DAT_00410d04`.
- It branches on `DAT_00411280` and `DAT_004113f0`.
- It compares the current clip position against hardcoded frame thresholds.
- At those thresholds it calls scene-continuation helpers, advances hotspot nodes, schedules short timers, and eventually falls into `FUN_00403d70()` when a branch ends and a new clip must be loaded.

The runtime scratch array at `DAT_00410cc4[]` is used by several of these poll branches to prevent repeated sub-encounters inside a mission. Each helper clears the array, randomly picks an unused entry, and when the set is exhausted jumps to a fixed "late block" scene id such as `0x5f`, `0x61`, `0x5b`, `0x59`, `0x57`, `0x55`, or `0x53`.

## Mission completion flags seen directly

`FUN_00406dc0()` sets these when the associated scene block finishes:

- `DAT_00410ac0`: state `1` (`Rookie/Practice`)
- `DAT_00410abc`: state `2` (`Rookie/Electronics Store`)
- `DAT_00410c9c`: state `3` (`Rookie/Gang`)
- `DAT_00410ac4`: state `99` (`Rookie/Warehouse` late block / completion)
- `DAT_004111cc`: state `5` (`Undercover/Airplane Drugs`)
- `DAT_00411288`: state `0x5f` (`Undercover/Stolen Cars` completion block)
- `DAT_00410ee0`: state `0x61` (`Undercover/Strip Bar` completion block)
- `DAT_00410ee8`: state `9` (`Swat/Drug Lab 2`)
- `DAT_00410f34`: state `0x5d` (`Swat/Bank Robbery` completion block)
- `DAT_004112ac`: state `0x5b` (`Swat/Drug Lab 1` completion block)
- `DAT_004111a8`: state `0x59` (`Delta/Airport Terror` completion block)
- `DAT_00410ee4`: states `0x52` / `0x51` (`Delta/Hangar` final completion variants)

The Delta nuclear-plant and some other late blocks also feed special-case talk/debrief handling before returning to campaign selection.

## Main window procedure

The main window procedure is an unnamed function starting at `0x00407780` in the current analysis. Ghidra has not promoted it to a named function symbol, but the byte-level dispatch structure is still clear:

- There is a direct jump table for low message ids `1..8`, plus a special case for `16`.
  - `1` is `WM_CREATE`
    - stores the main window handle for the gun path
    - if `ActGSDev` is active, calls the handheld-mode setup path and starts timer `0xe9`
  - `2` is `WM_DESTROY`
    - tears down runtime state, kills timer `0xe9`, and posts quit
  - `3` is `WM_MOVE`
    - updates window-position globals from `lParam`
  - `5` is `WM_SIZE`
    - updates cached client size and calls the video-layout helper
  - `7` is `WM_SETFOCUS`
    - refreshes the HUD and child-window visibility
  - `8` is `WM_KILLFOCUS`
  - `16` is `WM_CLOSE`
    - routes through `FUN_00404400()`
- There is a second dispatch layer for messages in the `0x20..0x113` range.
- `WM_KEYDOWN` has a small hardcoded jump table:
  - `Esc`: pause / exit flow
  - `Space`
  - `1`, `2`
  - `B`, `C`, `F`, `L`, `M`, `P`, `R`, `T`
  - the exact UI meaning of every key is not fully labeled yet, but these are explicit developer / menu shortcuts, not a general gameplay input system
- There is a higher-message branch that explicitly compares against `0x40d`, the DirectShow notify message registered earlier by `IMediaEventEx::SetNotifyWindow`.

Confirmed routes from the main window proc:

- `0x40d` (`WM_GRAPHNOTIFY`-style custom message)
  - calls `FUN_00406dc0()`
  - this is the exact media-event / end-of-clip route
- `WM_SETCURSOR`
  - refreshes the current cursor and routes through `FUN_00401040()`
- mouse-click handling
  - `WM_LBUTTONDOWN` routes into `FUN_0040a460()`
  - the path is gated by `DAT_0040e05c`; when the click is accepted it briefly starts timer `0xd0` before re-arming the gate
  - this is the exact path that drives menu selection and gameplay hit testing
  - `WM_RBUTTONDOWN` is separate and appears to be cursor / auxiliary handling rather than main progression
- timer handling
  - `WM_TIMER` normalizes timer ids as `wParam - 0xc8` and dispatches through a jump table
  - the known cases are `0xc8`, `0xc9`, `0xca`, `0xcb`, `0xcc`, `0xcd`, `0xce`, `0xcf`, `0xd0`, and `0xe9`
  - `0xca` is the main gameplay clip/timing poll

What we can say confidently, without overclaiming:

- The window proc is the central runtime dispatcher.
- `FUN_0040a460()` is the click path.
- `FUN_00406dc0()` is the media-event / clip-completion path.
- mission launchers and continuation jumpers feed the proc by arming timer `0xca`
- the unnamed proc then advances the state machine based on timers, clicks, and graph notifications

## Practical reading of the engine

At this point the executable reads like:

1. Play menu or mission MPEG.
2. Use timers plus DirectShow state to track where the clip currently is.
3. During allowed windows, treat mouse/light-gun coordinates as rectangle tests against the active hotspot list.
4. On miss:
   - play gunshot / no-ammo feedback
   - jump to the configured `death*.mpg` clip or a failure menu path.
5. On success:
   - seek within the current clip or load the next clip
   - update per-mission completion flags / counters
   - optionally play a talk/debrief clip
   - unlock the next mission/menu block.

## Randomized continuation managers

Several missions are not linear one-shot branches. Their `0xca` timer branches hand off to helper families that randomly choose from a pool of unused sub-encounters, tracked in `DAT_00410cc4[]`, and only move to the fixed completion block when the pool is exhausted.

- `FUN_00404f00()`
  - chooses one of `6` unused entries
  - when exhausted, returns to `FUN_00406520()`
- `FUN_004050e0()`
  - chooses one of `5` unused entries
  - when exhausted, forces `FUN_00404fc0(6)`
- `FUN_004052e0()`
  - chooses one of `7` unused entries
  - when exhausted, jumps to scene `0x61` at frame `0x805`
- `FUN_00405530()`
  - chooses one of `6` unused entries
  - when exhausted, jumps to scene `0x5d` at frame `0x34f`
- `FUN_00405780()`
  - chooses one of `6` unused entries
  - when exhausted, jumps to scene `0x5f` at frame `0x58c`
- `FUN_004059b0()`
  - chooses one of `4` unused entries
  - when exhausted, jumps to scene `0x5b` at frame `0x21e`
- `FUN_00405c50()`
  - chooses one of `8` unused entries
  - when exhausted, jumps to scene `0x59` at frame `0x615`
- `FUN_00405e90()`
  - chooses one of `5` unused entries
  - when exhausted, jumps to scene `0x57` at frame `0x677`
- `FUN_00406130()`
  - chooses one of `9` unused entries
  - when exhausted, jumps to scene `0x55` at frame `0xee0`
- `FUN_004063f0()`
  - chooses one of `10` unused entries
  - when exhausted, jumps to scene `0x53` at frame `0xc06`

The wrapper functions `FUN_00404f70()`, `FUN_00405150()`, `FUN_004053c0()`, `FUN_00405610()`, `FUN_00405860()`, `FUN_00405a90()`, `FUN_00405d30()`, `FUN_00405f70()`, `FUN_00406210()`, and `FUN_004064d0()` all share the same pattern:

- clear some prefix of `DAT_00410cc4[]`
- arm timers `0xca` and `0xce`
- call the corresponding random-selection helper
- refresh the HUD via `FUN_004041a0()`

This is the clearest evidence so far that several mission "scenes" are really clip-local target waves driven by random non-repeating encounter slots.

## `0xca` scene promotion map

The long `WM_TIMER 0xca` poller promotes certain base scene ids into continuation families once the clip position reaches a hardcoded threshold:

- `1` (`Rookie/Practice`)
  - at frame `>= 1`, switches to scene `0x32`
  - enters `FUN_00404f70()` / `FUN_00404de0()`
  - this is the `6`-slot family at frames `0x3d`, `0xd7`, `0x173`, `0x20f`, `0x297`, `0x32f`
- `4` (`Rookie/Warehouse`)
  - at frame `>= 0x667`, switches to scene `0x63`
  - enters `FUN_00405150()` / `FUN_00404fc0()`
  - this is the `6`-slot family at frames `0x667`, `0x6e0`, `0x73a`, `0x7a9`, `0x7f9`, `0x83d`
- `6` (`Undercover/Stolen Cars`)
  - at frame `>= 0x2c9`, switches to scene `0x60`
  - enters `FUN_00405860()` / `FUN_00405660()`
  - this is the `6`-slot family at frames `0x2c9`, `0x354`, `0x3c4`, `0x43d`, `0x4ba`, `0x515`
  - when exhausted, it falls into scene `0x5f` at frame `0x58c`
- `7` (`Undercover/Strip Bar`)
  - at frame `>= 0x44c`, switches to scene `0x62`
  - enters `FUN_004053c0()` / `FUN_004051a0()`
  - this is the `7`-slot family at frames `0x44c`, `0x4e2`, `0x55f`, `0x5ee`, `0x675`, `0x6d2`, `0x74e`
  - when exhausted, it falls into scene `0x61` at frame `0x805`
- `8` (`Swat/Bank Robbery`)
  - at frame `>= 0x142`, switches to scene `0x5e`
  - enters `FUN_00405610()` / `FUN_00405410()`
  - this is the `6`-slot family at frames `0x142`, `0x18e`, `0x1c3`, `0x1fe`, `0x22d`, `0x2d0`
  - when exhausted, it falls into scene `0x5d` at frame `0x34f`
- `10` (`Swat/Drug Lab 1`)
  - at frame `>= 0xc7`, switches to scene `0x5c`
  - enters `FUN_00405a90()` / `FUN_004058b0()`
  - this is the `4`-slot family at frames `0xc7`, `0x123`, `0x194`, `0x1d2`
  - when exhausted, it falls into scene `0x5b` at frame `0x21e`
- `11` (`Delta/Airport Terr`)
  - at frame `>= 0x356`, switches to scene `0x5a`
  - enters `FUN_00405d30()` / `FUN_00405af0()`
  - this is the `8`-slot family at frames `0x356`, `0x3d1`, `0x43c`, `0x472`, `0x4cd`, `0x530`, `0x584`, `0x5d9`
  - when exhausted, it falls into scene `0x59` at frame `0x615`
- `12` (`Delta/Nuclear Plant`)
  - at frame `>= 0x510`, switches to scene `0x58`
  - enters `FUN_00405f70()` / `FUN_00405d80()`
  - this is the `5`-slot family at frames `0x510`, `0x55e`, `0x5ac`, `0x5da`, `0x62b`
  - when exhausted, it falls into scene `0x57` at frame `0x677`
- `0x57` (`Delta/Nuclear Plant` late block)
  - at frame `>= 0xc90`, switches to scene `0x56`
  - enters `FUN_00406210()` / `FUN_00405fc0()`
  - this is the `9`-slot family at frames `0xc90`, `0xccf`, `0xd21`, `0xd6c`, `0xda9`, `0xe0d`, `0xe37`, `0xe6e`, `0xeab`
  - when exhausted, it falls into scene `0x55` at frame `0xee0`
- `13` (`Delta/Hangar`)
  - at frame `>= 0x8ae`, switches to scene `0x54`
  - enters `FUN_004064d0()` / `FUN_00406260()`
  - this is the `10`-slot family at frames `0x8ae`, `0x8e5`, `0x936`, `0x997`, `0x9f1`, `0xa41`, `0xa8f`, `0xae2`, `0xb5a`, `0xbae`
  - when exhausted, it falls into scene `0x53` at frame `0xc06`
- `0x53` (`Delta/Hangar` late block)
  - at frame `>= 0xdd4`, takes a random split
  - one path switches to scene `0x52`
  - the other seeks to frame `0xf93` and switches to scene `0x51`

This separates the campaign into two groups:

- straight-through scenes such as `2`, `3`, `5`, and `9`, which mostly rely on hotspot success / failure and clip-end completion
- scene families that turn into timed random-pool encounter managers under `0xca`

## Extractor

There is now a reusable extractor at `analysis/ghidra/extract_clickable_regions.py`.

It emits:

- the normalized menu rectangles above
- the campaign-selection rectangles
- all `124` gameplay hotspot builder calls harvested directly from `FUN_00401460()`

Each hotspot record includes:

- frame start / end
- normalized left / right / top / bottom
- failure clip path
- chain flag
- score delta
- branch code

Example usage:

```powershell
& C:\Users\chad\Miniconda3\python.exe `
  E:\gh\SNES-CrimePatrol\analysis\ghidra\extract_clickable_regions.py `
  --format json
```

For the SNES FMV engine, this is probably the fastest path forward:

1. add a virtual pointer in normalized `0..100` space
2. feed menu and gameplay hit tests from the extracted rectangles
3. use the hotspot frame windows to arm or disarm hits as the MPEG frame counter advances
4. optionally emulate the PC easy-mode expansion when difficulty `1` is selected

## Next targets

1. Rename the `DAT_00410cc4[]` helper families by mission instead of by address.
2. Recover the exact `WM_KEYDOWN` meanings for the developer / menu shortcuts.
3. Annotate the long `0xca` poll branch with scene ids and threshold frames end to end.
4. Trace the remaining `DAT_00411280` / `DAT_004113f0` writes to build a complete campaign graph.
5. Identify the clip / state object behind `DAT_004115ec` and `DAT_00411600` so the DirectShow control calls can be labeled precisely.
