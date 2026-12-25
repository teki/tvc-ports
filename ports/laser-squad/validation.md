# Laser Squad Validation

## Automated Smoke Check

Run after changing preparation, assembly sources, loader behavior, build logic,
or shared tools:

```sh
uv run verify.py
```

The command:

1. acquires the source archive when absent and verifies its ZIP and TAP hashes;
2. regenerates and hash-checks the TAP description;
3. builds all port components in a temporary directory;
4. checks the three patched CAS hashes and the loader-resident converted font;
5. compares all four complete scenario CAS payloads with their exact TAP blocks
   and all four native graphics files with fresh offline conversions; and
6. checks that `INTRO.CAS` is an autorun BASIC file whose line calls
   `USR(6704)` and then `LOAD"LOADER"`; and
7. checks every filename and size in the generated DSK directory, with
   `INTRO.CAS` first so that `load "*"` picks it.

It leaves no generated build output in the port. On the first run it populates
the ignored source-download cache.

## Build for Interactive Testing

```sh
uv run build.py
```

Start `rtvc` with `dist/lasersqd_tvc.dsk`.

For the fast VT-DOS snapshot, mount the generated DSK in both A and B because
the snapshot preserves drive B as the selected controller drive:

```sh
rtvc -d dist/lasersqd_tvc.dsk -d dist/lasersqd_tvc.dsk \
  ../../../rtvc/snapshots/boot12dos.rtvcsnap.zip
```

At the BASIC prompt enter `load "*"` and press Return. The intro starts;
press Space to load the game. `load "loader"` skips the intro.

For debugger automation, use the shared
[TVC BASIC screen-character injection procedure](../../knowledge/tvc.md#basic-retained-screen-characters-and-command-injection).
Do not synthesize the command as a sequence of key events.

## Known-good Emulator Scenario

1. Boot/load the generated DSK, and press Space in the intro.
2. Confirm the initial questions draw correctly.
3. Enter the player count and player setup.
4. Confirm the shopping screen draws without corruption.
5. Confirm the game accepts `Q`, `A`, `O`, `P`, and Space.
6. Exercise at least one later multi-load transition.

A user-confirmed `rtvc` run passed initial drawing, player setup,
shopping-screen drawing, and the required keyboard controls. This is the
minimum regression scenario after changing graphics, interrupts, keyboard, or
runtime loading.

## Focused Regression Checks

- **Palette:** the scenario menu uses profile 0; the skipped `B0ADH` control
  selection selects profile 1 for the following clears. Unsupported visible
  inks must remain visible.
- **Team/armour palette:** from `lsq-lvlsel.rtvcsnap.zip`, press `1`. The
  `9D55H` team-setup clear must select black/green/cyan/yellow. Spectrum green,
  cyan, and yellow must remain distinct; Spectrum white may use bright cyan.
- **Placement palette:** the common `A370H` placement clear must select
  black/grey/cyan/yellow. Blue/cyan team fields and units become cyan;
  red/yellow team fields and units become yellow; equal-color `D` glyphs
  remain visible in black; and green terrain becomes grey. Test both players
  and a screen where both teams' fields are visible.
- **Movement/tactical palettes:** `B1F7H` must select profile 4 so the hidden-
  movement screen is black/cyan/yellow/magenta. Its return through `5E95H`
  must apply profile 5 before tactical drawing, producing black/yellow/green/
  cyan rather than retaining movement or deployment colors. Spectrum blue
  floor grids must use the green slot; cyan overlays stay cyan.
- **Unit-information palette:** the `875AH` clear must select profile 1 without
  changing its original `46H` attribute, and must not recolor the resident
  map-glyph cache. The `8875H` exit must restore profile 5 before clearing and
  redrawing the tactical map.
- **Firing palette:** the `8497H` clear must select profile 6 without changing
  its original `45H` attribute. Walls must remain neutral, trajectory markers
  yellow, and the crosshair cyan. The `85C3H` exit must restore profile 5
  before clearing and redrawing the tactical map.
- **Paper/inverse rendering:** the selected soldier name has Spectrum
  attribute `70H` and must render as black text on a bright-yellow background,
  not yellow text on black. Ordinary attributes with paper 0 must retain their
  black backgrounds. Move the current-person selection in both directions;
  the old and new two-row highlights must redraw immediately.
- **Mapped-color collision:** after weapon selection is completed, the
  Spectrum cyan-on-blue `PRESS FIRE TO END SELECTION` banner maps to
  black-on-cyan, never cyan-on-cyan. Cyan weapon graphics on black must remain
  cyan.
- **Numeric input:** press and release `1` and `2`; both the release loop and
  selection call must advance.
- **Interrupt/drawing:** allow the shopping screen to draw with interrupts
  active. Coordinates must remain in range, the stack must stay below `4000H`,
  and the installed support image at `21BCH-2851H` must not be modified by
  drawing.
- **Gameplay input:** verify `Q`, `A`, `O`, `P`, and Space through the
  store/tactical control path, not only in menus. The TVC joystick (row 8:
  fire and arrows) must work at the same time with the same
  fire/up/down/right/left action bits. No `CONTROLS ?` screen may appear after
  scenario selection. The game-options menu must list `1: SAVE GAME`,
  `2: LOAD GAME`, and `3: VERIFY GAME`, and keys 1-3 must reach `B21EH`,
  `B1C3H`, and `B22DH`.
- **Aiming directions:** P moves right, O left, Q up, A down. Check single-pixel
  movement through four- and eight-pixel boundaries. The corrected plotter
  passed 21 controlled calls in `lsqd-aim.rtvcsnap.zip`, checking coordinates,
  video addresses, split-plane masks, and original collision masks.
- **Firing crosshair:** from `lsql-fire.rtvcsnap.zip`, move or blink the firing
  cursor. Its original 21-pixel XOR cross must appear in cyan at the target
  position, and toggling it must not recolor or damage the trajectory circles.
- **Drawing performance:** run the draw-timing probe described below. Raw
  large-glyph and temporary-descriptor callers use the correctness fallback at
  U0 `3EC0H`; keep those off the main map path.
- **Descriptor-native map draw:** the `612AH` 11-by-11 loop must perform one
  VID0 map and one restore, with mapper shadow `0003H` returning to `B0H`.
  From `lsql-fire.rtvcsnap.zip`, the old batched mask/recolor path takes 645,618
  cycles, the four-quadrant descriptor path takes 380,671, and the scanline-
  ordered unrolled path takes 269,472 cycles (4.31 frames, 86.2 ms). The
  11,840-byte resident table must match a model built from the live `E79FH`
  attributes, `E8DFH` glyphs, active palette map, and collision fallback; the
  measured profile-3 comparison matched all bytes. A controlled raw glyph must
  also match all 64 screen bytes and restore mapper shadow `0003H` to `B0H`.
  Reapplying an unchanged palette must skip the 1,295,276-cycle table rebuild.
- **CRTC paper height:** from the start of the loader, CRTC R6 must be `30H`,
  producing 48 four-raster rows (192 active lines). The title and scenario
  screens must render cleanly; frame timing, start address,
  and cursor IRQ settings remain unchanged.
- **Support placement:** the loader support source and resident destination
  both occupy `21BCH-281BH`. Its `LDIR` is in place, the 1,632-byte image must
  match the generated support TOML, and the `1BB3H-21B2H` native font must
  remain below it.
- **Hidden VID0 code:** `3C00H-3CA2H` must match the hidden conversion code
  (`verify.py` compares the generated TOML with `LOADER.CAS`). Only
  `TVC_CONVERT_PAIR` may change at run time.
  Screen clears must leave the complete `3000H-3FFFH` tail unchanged,
  including the converter's nibble table in the `3000H` page.
- **Multi-load:** verify the direct payload at `B621H-FFFFH` matches the
  selected original TAP block. Verify the matching `Gxx.CAS` is then loaded as
  `1640H` bytes at `2880H` and `1800H` bytes at `4000H`, and that its
  `5481H-5483H` pens replace `TVC_PALETTES` pens 1-3. `verify.py` checks
  `G64`/`G65` tile by tile against the CPC tape and `G66`/`G68` against an
  independent fixed-palette Spectrum conversion.
- **CPC graphics:** scenario 1 deployment and tactical screens must show the
  CPC tiles in black/bright red/bright magenta/white, with the Assassins'
  deployment squares red and the droids' squares magenta, and red CPC soldier
  sprites after deployment. Scenario 2 must use bright blue/dim cyan/white and
  match the CPC 464 layout tile for tile. Scenario 3 must use dim yellow/bright red/
  bright yellow and the `68H` expansion bright red/dim yellow/bright yellow,
  with CPC tiles from Side B.
- **Firing collisions:** after `uv run build.py`, run
  `uv run experiments/draw-timing/plot_attribute_check.py`; it must print
  `PASS`. In play, shots must stop at walls that share a cell with a unit
  blob, and moving the aiming cross across a wall must leave the wall intact.
- **Deployment scroll:** from the deployment screen with the cursor at the
  right edge, one scroll must finish within about 0.15 s of emulated time
  (it took about 1.5 s through the raw `E65FH` path before the CPC tables).
- **Save/load:** from the game option menu, press `2`. The mounted writable DSK
  must contain one `SAVE.CAS` with a 16-byte data-file header and `49DFH`
  payload identical to the pre-save `B621H-FFFFH` memory. Saving again must
  update that slot; header byte 14 must hold the scenario ID (`64H`-`68H`).
  Press `3`, then choose scenario `4` (saved game): the payload must be
  restored, `B15BH` must be `00H`, and `2880H`/`4000H` must again equal that
  scenario's `Gxx.CAS`. On 2026-10-16 this was checked by overwriting both
  ranges and the palette before loading a scenario 1 save; both were restored
  exactly and the tactical map drew correctly. A save written before this
  change has no ID and keeps the resident tiles. Removing the save file
  must leave `B15BH` nonzero on load. Rebuilding the generated DSK starts with
  no save slot. A user save from the second scenario (turn 3), loaded from a
  fresh scenario-menu snapshot, restored all `49DFH` bytes with `B15BH=00H`,
  then continued with joystick fire (Space) to a correctly drawn tactical map;
  `B0C7H` remains the default joystick method after such a load.

## Combined Keyboard and Joystick

On 2026-10-17 a headless real-disk boot (`boot12dos.rtvcsnap.zip`, DSK in A
and B, `load "*"` injected) chose scenario 1. Execution went from `B0ADH`
straight to the `A211H` players menu. On the `9D55H` armour screen, the
`B0DCH` dispatch result was sampled while each key was held: Q and Up cleared
bit 1, A and Down bit 2, P and Right bit 3, O and Left bit 4, and Space and Tab
(joystick fire) bit 0, all with method `00H`. A first build wrote only 58 of
the 59 bytes of word `A9H`, leaving the original final `E` visible after
`3: VERIFY GAME`; `verify.py` now checks the whole word. In the same boot,
redirecting `A211H` to `B1F7H` drew the game-options menu with only the three
lines, and key `1` reached `B21EH` (save). Keys 2 and 3 were not exercised.

## Draw-timing Probe

After changing a renderer, run `uv run build.py`, then from the port:

```sh
uv run experiments/draw-timing/draw_timing.py --compare build/draw-baseline
uv run experiments/draw-timing/plot_sweep.py <reference-build-dir> --count 600
```

`draw_timing.py` installs the build into `lsql-fire.rtvcsnap.zip` and times
13 routines (clear, both map loops, one tile, raw glyph, normal and inverse
text, double-height text, three plot modes, firing view and exit) against the
pristine `LSCODE`. `--save DIR` stores each routine's VID0, attribute, `5DA5H`,
and `5D00H` output, and `--compare DIR` reports any byte difference. The
ignored `build/draw-baseline` was saved from the build before the drawing
speed pass. `plot_sweep.py` compares the `844CH` plotter with an older build
directory over seeded random palettes, attributes, coordinates, modes, and
old VRAM bytes.

Record from the drawing speed pass (2026-10-12):

- All 13 routines matched the baseline output byte for byte. Timings are in
  [notes.md](notes.md#drawing-speed-pass).
- The plotter sweep matched all 430 mode 0-2 cases. The 170 mode-3
  differences are the intended return to the original set behavior.
- A real-disk boot from `boot12dos.rtvcsnap.zip` (DSK in A and B,
  `load "*"` injected) drew the title, scenario, controls, level, and
  team/armour screens correctly. The armour screen covers double-height text,
  inverse `70H` text, and raw-glyph soldier icons. Across the scenario 1
  multi-load, only the `TVC_CONVERT_PAIR` memo byte changed in the hidden VID0
  code.

Manual checks still due after this pass: scroll the tactical map in all four
directions, blink and move the map cursor, enter and leave the firing view
and unit information, and confirm text screens and highlights.

## Beeper Audio Probe

`verify.py` checks the translated speaker bytes and that the only remaining
`OUT (FEH)` instructions in `LS2.CAS` are the unreachable ones at `5E37H` and
`B1A5H`.

A differential probe used `lsql-fire.rtvcsnap.zip` in a headless emulator.
It ran each routine with the original and then the patched `LSCODE` bytes,
behind a `DI` harness, using breakpoints on every speaker `OUT`:

- effect player `B5BEH`, all 13 effects: identical write count, level sequence
  (`00H/10H` mapped to `81H/BDH`), write-to-write T-state intervals, and final
  `B5B3H-B5BDH` state;
- chirp `8F2CH`, six consecutive calls from `5D7BH=01H`: identical write
  roles and `5D7BH-5D7DH` state, with interval changes of exactly +3, +36/38,
  and +18 T;
- `TVC_RANDOM_BEEP`: only `81H`/`BDH`, each matching the `R` bit it read.

Leave interrupts disabled in such harnesses: this snapshot resumes with them
enabled, and firmware interrupts add thousands of T-states between writes.
Screenshots taken while breakpoints stop the emulator at every speaker write
can show a partial frame of diagonal stripes; that is not a rendering fault.

In a real-disk boot from `boot12dos.rtvcsnap.zip`, the first stage left the
port `05H` mirror `0B12H` at `0FH`. It was unchanged after `LS2` and after
loading scenario 1, which continued to the controls menu.

Manual listening check: menu and selection sounds, unit movement, a fired
projectile (falling chirp), and an explosion. A user-confirmed `rtvc` run
reported working audio. In the firing snapshot, the
keyboard method plays effect 11 while idle and effect 5 on entering aim mode.

## Unsplit Multi-load Validation

The direct one-file path was validated in `rtvc` from the clean TVC 1.2
VT-DOS boot snapshot. The page-0 support routine was called in mode 1 with
block ID `64H`; it returned through the success path with mapper shadow `B0H`
and game success flag `00H`. Raw U2/U3 memory at `B621H-FFFFH` matched all
`49DFH` bytes of `LASERSQD.TAP` block 6. The same request then loaded the one
`G64.CAS` file in two ROM block reads; `2880H-3EBFH` and `4000H-57FFH` matched
the generated native graphics payload byte-for-byte.

## Native Graphics Record

- The build converts all printable main-font glyphs (`20H-7FH`) and embeds the
  resulting 1,536 bytes in `LOADER.CAS`.
- Each scenario converts all 185 large glyphs at `E8DFH-FFFEH` into an
  11,840-byte `Gxx.CAS`. The original `Lxx.CAS` stays byte-identical to its TAP
  block.
- Main-game normal, double-height, and large renderers consume native masks
  directly. The common `844CH` plot path performs native set, clear, and XOR
  operations and preserves the game's collision result at `5DA5H`.
- The native attribute highlighter was visually checked on the team setup
  screen: the current soldier is black on bright yellow, and the old/new cells
  redraw when selection changes.
- The firing snapshot was visually checked: yellow trajectory circles and the
  21-pixel XOR cross are both visible without corrupting each other.
- The main-game path uses VID0 only and no Spectrum bitmap shadow. The one-time
  first-stage title screen still uses its existing compatibility shadow.

## Diagnostic Snapshot Record

The copied snapshots under `experiments/snapshots/` remain ignored because
they are local diagnostic states rather than stable test fixtures:

- `nogreen.rtvcsnap.zip`: palette-index-zero regression;
- `baddraw.rtvcsnap.zip`: pre-keypress intermittent drawing corruption; and
- `problem.rtvcsnap.zip`: missing gameplay-key mappings.

For deterministic reproduction, load the relevant snapshot, issue a
frame-duration `key_press` (for example key code `49` for `1`), and start a
bounded instruction trace before the input is consumed.

## Migration Baseline

The standalone build produced a byte-identical DSK to the last image generated
in `rtvc/data/porting`:

```text
8d0634e74a759f03b7b44e1bab031bdccd3cbd390aee221110311b7c4e4d736b
```

This hash records the migration baseline. `verify.py` deliberately validates
the component hashes and disk directory instead of requiring all future
compatible `rtvc-dsk` versions to preserve container bytes.

## Aiming and Shooting Collision Audit

Using `rtvc/snapshots/lsqd-aim.rtvcsnap.zip` with the rebuilt resident support
in a separate headless emulator, controlled calls passed:

- 384 plotter cases: attributes `41,42,44,45,46,47,70,4D`, X=24..31,
  Y=43, empty/occupied source pixels, and modes 0/1/2. Check complete output
  byte, original collision mask (or unchanged sentinel for clear/XOR), and
  mapper restoration. Seed neighbouring pixels with mixed ink/paper.
- Original `8974H`: a new point at (31,43) with an old trail point at
  (28,43), for both empty and occupied new points. The old point clears
  while `5DA5H` retains the new point's collision.
- Original `8B7AH`: center (31,43), mixed cyan/black bitmap. Compare the
  first draw against the 21 signed coordinate pairs at `8B50H`, then call
  again and compare all 12,288 visible bytes with the initial background.
  `5DA5H` remains unchanged on both calls.

Coordinates above include the original 8-pixel inset. Routine probes disable
interrupts, select game mapper `B0H`, and use a reserved test stack. These
checks do not substitute for full weapon/damage gameplay scenarios.

## Palette Refinement Probe

Using `rtvc/snapshots/boot12dos.rtvcsnap.zip` with the rebuilt resident support
in a separate headless emulator, the assembled phase hooks passed:

- `875AH` preserves attribute `46H`, selects profile 1, restores the large-table
  loaded flag, and leaves a sentinel at `2880H` plus the table's tactical
  palette id unchanged.
- `8875H` restores profile 5, skips the glyph rebuild, and keeps that sentinel.
- `B1F7H` selects profile 4 with the same cache preservation.
- Deployment attributes `0DH`/`16H`/`04H` map to black-on-cyan, black-on-yellow,
  and grey-on-black. Tactical `01H`/`0DH`/`05H` map to green-on-black,
  cyan-on-green, and cyan-on-black.
- Profile 3 hardware bytes are `00H,15H,51H,54H`; profile 5 maps Spectrum blue
  to slot 2.

No suitable unit-information snapshot was available for a visual return-to-map
check. Interactive inspection of that screen remains a manual regression.

## Joystick Control Probe

Using `rtvc/snapshots/boot12dos.rtvcsnap.zip` with the rebuilt resident support
in a separate headless emulator, Sinclair (`B0E8H`), Kempston (`B0FDH`), and
Protek/AGF/cursor (`B117H`) all returned the same TVC joystick action byte:

- none `FFH`, Fire `FEH`, Up `FDH`, Down `FBH`, Right `F7H`, Left `EFH`.

The scan was later extended so Space (row 7, C5) also returns Fire, because the
built-in keyboard joystick has no fire contact. The row 8 results above are
unchanged; re-run the probe with Space held to confirm `FEH`.

Option 4 remains the keyboard handler. Interactive play with a host joystick or
arrow keys plus Tab is a manual regression.

## Expansion Scenarios

On 2026-10-17, headless real-disk boots (`boot12dos.rtvcsnap.zip`, the 720K
DSK in A and B, `load "*"` injected) checked:

- Scenario menu key 5 drew the `WHICH EXPANSION ?` list with all ten entries.
- Each key 1-9 and 0 loaded its scenario and reached `HOW MANY PLAYERS ?`.
  `B621H-FFFFH` then matched `L68`-`L71` byte for byte, and `5480H` held the
  Gxx palette (CPC pens; `6AH-71H` use their donor's).
- Laser Platoon (with its four `FFH` descriptors), Dead City, The Melter
  Squad, Return to the Moonbase, The Stardrive, and Hostile Takeover reached
  deployment with the map drawn.
- Base scenarios 1-3 still loaded byte-exact with their CPC palettes.
- A `SAVE.CAS` whose header byte 14 is `70H`, loaded through scenario-menu
  option 4, restored the payload with `B15BH=00H` and loaded the `2880H`
  tiles exactly from `G70`.

- X on the expansion menu returned to the scenario menu with `B15BH=01H`;
  5 then 3 still loaded The Stardrive byte-exact.
- An `E65FH` `612AH` redraw harness, run on a Stardrive deployment snapshot
  with the rebuilt support, took 286,036 cycles, down from 1,029,396 with
  the earlier all-live `G6A` lookups.

Not yet exercised: saving from an expansion in play, and playing any expansion
past deployment.
- With the borrowed CPC tiles, all eight derived scenarios (`6AH-71H`)
  reached deployment with their maps drawn in the donor palettes.

- 2026-12-14, Paradise Valley death and Water Dweller fix: the glyph map
  diff against the previous build changed only `G68` (glyph 114) and `G69`
  (100-102, 114, 134-137, 139-141), and `verify.py` passed. Still to check
  in play: a soldier killed in Paradise Valley or The Cyber Hordes leaves a
  coloured body with no white flash, and a Water Dweller stays the white
  creature on water in every facing and as it dies.
- 2026-12-14, death frames in the other scenarios: a drawn-content diff
  changed only the intended glyphs (see notes), the derived rings were
  checked byte-identical to the CPC ring tiles, and `verify.py` passed.
  Still to check in play: a dying soldier's body in Dead City, The
  Assassins 2 and Hostile Takeover has no white flash, and the kind 2 unit
  of The Assassins dies in sparks.

## Homebrew Scenarios and Plain 64K Saves (2026-12-16)

Headless rtvc runs drove the game with debugger keys. For deployment the
probe set the cursor (`5CFCH` window origin, `5D11H` offset) onto a square
that `A370H` accepts, then pressed fire. In headless mode rtvc writes
nothing back to the `.dsk` file, so a save has to be loaded in the same run.

- Dead City, 1 player, level 4: once the last unit was deployed, the game
  looped in `A2EEH`/`80B1H` placing computer unit `97H` on a wall
  (see notes). A static check of every unit area in all thirteen scenarios
  found that unit and The Assassins 2 unit `98H` at level 4, nothing else.
  After `build.py` moved both start squares one column right
  (`FAN_SPAWN_FIXES`), the static check found no blocked area, and Dead
  City and The Assassins 2, 1 player, level 4, deployed every unit and
  reached the between-turns option menu, with `97H` and `98H` on their new
  squares.
- Saboteurs, 1 player, level 1, deployed to the between-turns option menu,
  saved with `1`, then `2` and scenario `4`. Before the fix, on
  `64k,tvc12,ex0:vtdos12` the reload froze at the redrawn scenario menu
  and U3 held U0 bytes. After it, on that machine and on the 64K+
  `boot12dos` snapshot, the save left U3, U2 and the `2880H` tiles
  unchanged, the reload restored U3 exactly, and fire continued through the
  turn screen to the tactical map.
- Floppy LED: rtvc does not model the drive motor or LED, so breakpoints
  checked the call that `TVC_END_DOS_DRIVE_OFF` makes. After the EXP.CAS load
  and after a save, `CB49H` wrote `00H` to port `14H`, and VT-DOS's state
  went from `DFFBH`=`C1H`, `D02CH`=`41H` to `00H`, with `D036H` cleared.
  From fresh boots of the new disk on `64k,tvc12,ex0:vtdos12` and on the
  64K+ `boot12dos` snapshot: menu, EXP, Saboteurs load, deploy, save,
  reload, and the tactical map all worked, each disk access starting with
  the drive off. Still to check on real hardware or in WinTVC: the LED
  going off.
- `uv run verify.py` passed with the new `LOADER.CAS` and `LS2.CAS` hashes.

Still to check by hand: a save made on a 64K or in WinTVC loads in a later
session.

## Unit Colours in Borrowed-tile Scenarios (2026-12-17)

- The Melter Squad, 1 player, level 1, deployed, then NEXT UNIT: the
  player's kind 3 units drew white with red trim; enemy kind 0 units placed
  on the map drew red with white. Writing glyphs 104 and 102 into the
  `E660H` entries of `8CH`/`8DH` and moving the cursor over them redrew the
  armed kind 2 sprites in magenta, the colour of its unarmed sprites.
- A byte comparison of every Gxx against the previous `cpc_graphics.py`
  changed only `G6A`, `G6D`, `G6E` and `G71` (see notes).
- `uv run verify.py` passed with the new `LOADER.CAS` and `LS2.CAS` hashes and
  the expected `FDH` unit entries of `G6E`.

Not yet seen in play: the converted sprites of The Stardrive, Saboteurs and
Return to the Moonbase.

- Saboteurs, 1 player: shopping, deployment, CHANGE to ready auto-guns on
  seven units, and nine END TURN cycles through the computer's hidden
  movement and the options menu all ran without a freeze. No opportunity
  fire started (the computer never moved into view), so the reported freeze
  is still unreproduced.

## Computer-turn Hangs (2026-12-22)

- SkoolKit's Z80 simulator ran the computer's turn on the original code with
  drawing, sound, keyboard and the player's fire menu stubbed out: one
  computer unit, four soldiers nearby, random squares, facings and APs. In
  Paradise Valley 29 of 6,000 turns looped at 0 APs. With the loop fix none of
  about 7,300 did, and of about 3,400 turns that finished both ways (with
  `80B1H`'s use of `R` removed) every unit ended with the same APs and square.
- Dead City, same method: `98H` hung in 6 of 32 turns from column 46, and
  `97H` in 5 of 764 from column 37. From columns 51 and 35 all 3,000 turns
  finished for each. Two rarer silent stalls remain (see notes).
- rtvc, `64k,tvc12,ex0:vtdos12`, booted from the new disk: each scenario was
  loaded through EXPANSION, a hanging turn's unit and map state was written to
  memory, and `B621H` was called with real drawing and sound (the player's
  fire menu stubbed). Three states per scenario: with the original bytes every
  one hung, Dead City `98H` retrying `B942H` with APs, square and `B788H`=`20H`
  unchanged, as in the tester's monitor. With the disk's bytes, and `98H`
  moved to its new square, all six turns finished.
- Two of the Paradise Valley states first crashed with either code, because
  the replay had a single computer unit and `BCE1H` was still `0000H` (see
  notes). They were rerun with `BCE1H`=`5C0AH`, as normal play leaves it.
- With `BCE1H`=`5C0AH` built into the payload, the disk was rebuilt and all
  three Paradise Valley states finished with no pointer set by hand.
- `uv run verify.py` passed. The three patched CAS hashes did not change.

Still to check by hand: Dead City at level 4 and Paradise Valley played
through normally.

## Stacked Computer Units

On 2026-12-24, with the same stubs as above:

- Dead City, starting from the tester's save with units `92H` and `94H` put on
  random reachable squares: 44 of 560 computer turns ended with stacked units
  without the fix, and none of 630 with it. None of them hung.
- All nine patched scenarios, normal start areas and random soldiers, built
  payloads: 543 to 834 turns each, except Dead City with 406. One turn, in
  Rescue from the Mines, left a unit recorded on its own square (see ERRATA).
- The harness must set `5DF7H` at each turn, as `5F67H` does. Otherwise
  opportunity fire can leave it 0 and units get a wrong start position. Its
  stack must start at `5E37H`, as in the game: from `5E20H` it overwrote
  `5DF7H`. The counts above are from after both corrections.
- rtvc, new disk, Dead City loaded through EXPANSION: two
  stacking turns ended stacked with the original bytes and clean with the
  disk's. A third passed the 40 s limit with either code while six emulators
  ran, already stacked with the original bytes; with the fix it then finished
  clean in four reruns. Two more turns were run only with the fix: both clean.
- `uv run verify.py` passed.

Still to check by hand: a new Dead City game. Older saves keep the old code.

## Waypoint 0 and The Stardrive

On 2026-12-24, previous disk against new disk in rtvc:

- The Melter Squad's hanging turn, without unit `91H`: the previous disk was
  still in `B75EH`-`B783H` for unit `95H` after 40 s; the new disk finished.
- The Stardrive's computer turn was started, then another scenario loaded from
  the menu. `6F60H` held `C3 97 B8` during The Stardrive with both disks. In
  The Assassins it still did with the previous disk, and held `30 A7 77` with
  the new one, as it did in Dead City.
- Simulated, four paired runs of Dead City and The Melter Squad gave the same
  turn counts with and without the waypoint byte.
- `uv run verify.py` passed. It checks the restore code in `LOADER.CAS`. The
  hashes of `LOADER.CAS` and `LS2.CAS` changed; in LS2 only the low bytes of
  ten addresses inside the loader, which grew by 11 bytes.

Not checked: loading a saved game after The Stardrive, which uses the same
routine, and playing a scenario through after it.

## Intro Chaining

On 2026-11-05 a headless rtvc run (`boot12dos` snapshot, the DSK in A and B,
`load "*"` injected, warp while loading) checked:

- `load "*"` loaded `INTRO.CAS`, although `EXP.CAS` comes first
  alphabetically, and the intro showed the banner, stars and scroller;
- after Space was held for 5 frames, the screen was blank and BASIC was
  running again, with SP back near BASIC's `1698H`;
- BASIC's `LOAD"LOADER"` then started the loader, and the game reached the
  `WHICH SCENARIO ?` menu.

`lsqintro/timing.py` gave the same results as before the change.


## Loading-Screen Credit

On 2026-12-25, headless rtvc from the new disk: the loading picture showed the
credits for Julian Gollop, Target Games, and Blade Software in three blocks
between the soldiers' feet, all readable and clear of the picture, and the game
went on to the `WHICH SCENARIO ?` menu. `uv run verify.py` passed with the new
`LS1.CAS` hash. Not checked on a real TVC, where overscan may crop the left
edge or the bottom line.
