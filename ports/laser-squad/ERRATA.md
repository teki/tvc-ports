# Laser Squad Errata

Faults found in the Laser Squad scenarios and in this port, how they were
fixed, and what is still open. There are two kinds of fix:

- **E1-E8** are faults in the scenarios. E1-E7 patch the scenario itself and
  E8 is repaired by the loader. All but E2 are faults on the Spectrum
  too, so the same patches should help other versions.
- **P1-P8** repair the TVC conversion. The original game does not need them.

[notes.md](notes.md) has the full analysis and [validation.md](validation.md)
the tests.

Addresses are Spectrum addresses, which the port keeps. A scenario is one
`49DFH`-byte block loaded at `B621H`, so the offset in the block is the
address minus `B621H`. `build.py` applies every E patch after checking the
original bytes; the source media are never modified.

## Fixes by scenario

| ID | Scenario | Origin | Scenario fixes | Port fixes |
| --- | --- | --- | --- | --- |
| `64H` | The Assassins | original game | E1, E6, E7 | P3 |
| `65H` | Moonbase Assault | original game | E1, E6, E7 | P4 |
| `66H` | Rescue from the Mines | original game | E1, E6, E7 | P4 |
| `68H` | The Cyber Hordes | Expansion Kit 1 | E1, E7 | P6 |
| `69H` | Paradise Valley | Expansion Kit 1 | E1, E2, E7 | P5, P6 |
| `6AH` | The Stardrive | Expansion Kit 2 | E1, E7 | P7 |
| `6BH` | Laser Platoon | Expansion Kit 2 | E1, E7 | - |
| `6CH` | Dead City | fan-made | E1, E3, E4, E6, E7 | P6 |
| `6DH` | Saboteurs | fan-made | E1, E6, E7 | P7 |
| `6EH` | The Melter Squad | fan-made | E1, E6, E7 | P7 |
| `6FH` | The Assassins 2 | fan-made | E1, E5, E6, E7 | P6 |
| `70H` | Hostile Takeover | fan-made | E1, E6, E7 | P6 |
| `71H` | Return to the Moonbase | fan-made | E1, E6, E7 | P7 |

P1, P2 and P8 apply to every scenario. So does E8, except The Stardrive, which
causes it.

## E1: Computer unit repeats NOT ENOUGH ACTION POINTS forever

- **Affects:** all scenarios, on the Spectrum too.
- **Seen:** a Paradise Valley Water Dweller with 0 APs repeats the message and
  its status panel during opportunity fire. The turn never ends.
- **Cause:** a computer unit spends its last AP stepping into view while it
  faces away. It then tries to turn, which fails. If it sees nobody, the code
  picks a target again without testing `5D37H`, "this unit is finished", and
  comes straight back.
- **Fix:** three bytes of code. `JR Z,+4` / `NOP` (`28 04 00`) replaces
  `JP Z,retry`, so the code reaches the `5D37H` test that already follows.

| Scenarios | Address | Original bytes |
| --- | --- | --- |
| `64H`, `6CH`, `6EH`, `6FH`, `70H` | `BA2DH` | `CA 42 B9` |
| `65H`, `6DH`, `71H` | `BA1CH` | `CA 37 B9` |
| `66H` | `BA34H` | `CA 49 B9` |
| `68H` | `BA85H` | `CA 98 B9` |
| `69H` | `BA5FH` | `CA 7A B9` |
| `6AH` | `BA30H` | `CA 4B B9` |
| `6BH` | `BA30H` | `CA 49 B9` |

**Lesson:** a retry loop needs its exit test on every path back to the top.

## E2: Paradise Valley can overwrite low memory

- **Affects:** the TVC. The Spectrum has the fault, but the write is harmless.
- **Seen:** only in a test replay, as a corrupted screen and a halted CPU.
- **Cause:** the pointer at `BCE1H` to the list of a unit's steps is `0000H`
  until a computer unit first wanders. Units `98H`-`9AH` can charge without
  wandering, and then store their steps from `0000H` up. That is ROM on the
  Spectrum. On the TVC it is RAM, and `0003H` holds the memory-map byte.
- **Fix:** the pointer at `BCE1H` starts as `5C0AH` (`00 00` becomes
  `0A 5C`), the value the game itself sets.

**Lesson:** Spectrum code can write to ROM unnoticed. When porting to a machine
with RAM at `0000H`, look for pointers that are used before they are set.

## E3 to E5: Units that start in impossible squares

- **Affects:** fan scenarios in 1-player mode, on the Spectrum too.
- **Cause:** these units have a one-square start area. On a wall, the placing
  routine `A2EEH` retries forever. On floor walled in on all sides, the
  computer finds a route, cannot take a step, and searches again forever.
- **Fix:** one byte, the start column in the unit's record. The row stays.

| Fix | Scenario | Unit | Levels | Fault | Address | Column |
| --- | --- | --- | --- | --- | --- | --- |
| E3 | Dead City | `97H` | 3 and 4 | on a wall | `D576H` | 36 to 35 |
| E4 | Dead City | `98H` | 4 | walled in | `D59EH` | 46 to 51 |
| E5 | The Assassins 2 | `98H` | 4 | on a wall | `D59EH` | 46 to 47 |

The first E3 fix (2026-12-16) used column 37. That is floor, but in a closed
four-square pocket, where the unit could still hang.

**Lesson:** a start square must be free and also connected to the map.

## E6: Hidden computer units become visible

- **Affects:** the three original scenarios and the six fan-made ones, on the
  Spectrum too. The four Expansion Kit scenarios already have the correction.
- **Seen:** in Dead City, Combat Droid-1 and later Regnix appeared inside the
  building and on the scanner, and could be queried, with no soldier in sight.
- **Cause:** units may walk through their own side but not stop there. Every
  way out of a computer unit's move calls `9A16H`, which moves it back off an
  occupied square, except the one taken when no direction is left: a plain
  `RET`. The unit stays on top of the other and keeps that unit's number as
  "the terrain under me". When it walks on, it writes the number into the map.
- **Fix:** the `RET` becomes a `JR` to the `9A16H` check. `CP 1` becomes
  `DEC A` to make room for the extra byte.

| Scenarios | `JR Z` distance, `04` to `05` | 13 bytes from |
| --- | --- | --- |
| `64H`, `6CH`, `6EH`, `6FH`, `70H` | `BBACH` | `BBB0H` |
| `65H`, `6DH`, `71H` | `BB9BH` | `BB9FH` |
| `66H` | `BBB3H` | `BBB7H` |

The 13 bytes `C9 2A 3E 5D 7E CD F7 67 FD 7E 08 FE 01` become
`18 68 2A 3E 5D 7E CD F7 67 FD 7E 08 3D`.

A saved game contains the scenario's code, so a game saved before this fix
keeps the fault, and any units already stacked in it. Start the scenario again.

**Lesson:** a later release of the same code can already hold the fix.

## E7: Route search never ends

- **Affects:** all scenarios, on the Spectrum too.
- **Seen:** only in simulated turns of The Melter Squad, then reproduced on the
  TVC. The computer's turn never ends.
- **Cause:** to plan a route, a unit looks up the nearest waypoint it can see.
  If it sees none, the lookup returns its result variable unchanged. That
  starts as 0, and waypoints count from 1. If the first unit to ask sees none,
  the search runs from waypoint 0, reads the wrong table, and never stops.
- **Fix:** one byte. The variable starts as `01` instead of `00`. Later lookups
  already fall back on an old waypoint, so the search copes with a wrong one.

| Scenarios | Address |
| --- | --- |
| `64H`, `6CH`, `6EH`, `6FH`, `70H` | `BD5EH` |
| `65H`, `6DH`, `71H` | `BD4DH` |
| `66H` | `BD65H` |
| `68H` | `BDC3H` |
| `69H` | `BDD5H` |
| `6AH` | `BD6DH` |
| `6BH` | `BD67H` |

**Lesson:** give "not found" a value that the caller tests for.

## E8: The Stardrive damages the next scenario

- **Affects:** any scenario loaded after The Stardrive, on the Spectrum too.
- **Seen:** reported for the MSX and Spectrum versions as units walking through
  obstacles ([MSX disk version](https://www.msx.org/news/en/laser-squad-disk-version)).
  Nobody reported it for this port, but the TVC had it.
- **Cause:** each computer turn of The Stardrive writes `JP B897H`
  (`C3 97 B8`) over the engine at `6F60H`, where a blocked step is recorded.
  The jump goes into The Stardrive's own payload. Loading another scenario
  replaces that payload but not the engine, so the jump lands in other data.
- **Fix:** the loader writes the original `30 A7 77` back at `6F60H` after every
  scenario or saved game. The Stardrive patches it again when it needs to.

**Lesson:** when a module patches shared code, restore it when the module goes.

## Known problems, not fixed

- **All scenarios:** a computer unit can, rarely, stall silently with APs left
  when it has a target but no step to take. Simulated: 2 of about 7,300 turns
  in Paradise Valley and 5 of 3,000 for Dead City unit `91H`. The other
  scenarios share the code. In later simulations it was most frequent in The
  Stardrive (15 of about 1,200) and Laser Platoon (15 of about 1,000), and it
  also occurred in Saboteurs (2 of about 870).
- **Stacked units:** E6 does not cover every case. In simulation one turn of
  about 800 in Rescue from the Mines left a unit recorded as standing on
  itself. The Stardrive, which has the publisher's check, ended 3 of about
  1,200 turns with stacked units. The causes were not found.
- **Dead City:** a toilet at row 29, column 39 looks cut in half by a door. The
  cistern belongs to the wall piece above, and the author put a door there.
- **Saboteurs:** a tester reported a freeze during opportunity fire. It was
  never reproduced. E1 may be the cause, but that is not confirmed.
- **The Melter Squad:** a wall opposite the right entrance is see-through and
  shows a door when shot at. This is the scenario's own data (map value
  `3CH`), left as its author made it.
- **The Cyber Hordes:** a tester's soldier was hit to 0 Constitution by a
  Battle Droid but stayed standing, unable to move (2026-10-17). The cause was
  not found: a save from that moment was needed. The original death routine is
  at `8229H`. The tester later called this scenario fine, without mentioning
  this report.

## Not a fault

- **Two crosshairs:** automatic fire goes between two points. The game leaves
  a cross on the first (`925BH`) while the player selects the second.

## P1 to P8: Faults of the port itself

| Fix | Scenarios | Seen | Cause and fix |
| --- | --- | --- | --- |
| P1 | all (reported in Saboteurs) | a game saved on a plain 64K TVC froze when loaded | VT-DOS reaches `C000H` upwards through a 64K+ feature, so the wrong memory was saved; that half is now copied through lower RAM |
| P2 | all | the drive light stayed on during play | VT-DOS stops the drive from an interrupt, which the game keeps off; the port now stops it after each load and save |
| P3 | The Assassins | a closed sliding door looked like empty space | that door state has no CPC tile (the CPC release has the same bug); it now uses the closed double door |
| P4 | Moonbase Assault, Rescue from the Mines | armed soldiers turned white or showed another weapon | sprites were matched by shape; they now follow the CPC's own weapon table |
| P5 | Paradise Valley | the Water Dweller changed into a blue dot or a magenta soldier | its filled water background confused the shape matching; every background colour is now tried |
| P6 | Paradise Valley, The Cyber Hordes, Dead City, The Assassins 2, Hostile Takeover | a dying soldier's body flashed white | the death frames had no CPC tile, or it had been overwritten; they now keep the CPC frames |
| P7 | The Melter Squad, Saboteurs, Return to the Moonbase, The Stardrive | some soldiers turned white, for example on readying a Marsec auto-gun; in The Melter Squad two sides looked the same | sprites with no CPC picture are now drawn in the unit type's own colours |
| P8 | all | the built-in joystick had no fire button | Space now fires, and keyboard and joystick work together |

This table covers faults found by playing the finished port. Conversion work
such as sound, colours, drawing speed and aiming is in [notes.md](notes.md).
