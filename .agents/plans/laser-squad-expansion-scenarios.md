# Laser Squad expansion scenarios

## Scope

Ship every Laser Squad scenario that runs on the original `LSCODE` engine:
the three base scenarios plus ten expansions on a 720K disk.

| ID | Key | Scenario | Source |
| --- | --- | --- | --- |
| `68H` | 1 | The Cyber Hordes | `LASERSQD.TAP` block 9 (Kit 1) |
| `69H` | 2 | Paradise Valley | `LASERSQD.TAP` block 10 (Kit 1) |
| `6AH` | 3 | The Stardrive | `LASERSQD.TAP` block 11 (Kit 2) |
| `6BH` | 4 | Laser Platoon | `LASERSQD.TAP` block 12 (Kit 2) |
| `6CH` | 5 | Dead City | k1.spdns.de fan snapshot 15 |
| `6DH` | 6 | Saboteurs | k1.spdns.de fan snapshot 16 |
| `6EH` | 7 | The Melter Squad | k1.spdns.de fan snapshot 17 |
| `6FH` | 8 | The Assassins 2 | k1.spdns.de fan snapshot 18 |
| `70H` | 9 | Hostile Takeover | k1.spdns.de fan snapshot 19 |
| `71H` | 0 | Return to the Moonbase | k1.spdns.de fan snapshot 20 |

Excluded by user decision (2026-10-17): fan scenarios 8-14 (Mafia, Blue
Planet, Rescue Rangers, The Aliens, Amazones, Coal Corp, Biowar). Their
snapshots run a Russian TR-DOS engine with gameplay changes at about twelve
sites, and its new sound routine at `B614H` collides with the TVC overlay.

## Source findings

- Each snapshot's `B621H-FFFFH` equals the unchanged `49DFH` tape payload:
  the Stardrive and Laser Platoon snapshots match TAP blocks 11 and 12, and
  snapshots 1-5 match the Laser Squad Plus tape blocks byte-for-byte.
- Snapshots 18-20 run the unchanged `LSCODE`. Dead City and Saboteurs change
  only menu text and the tape loader. The Melter Squad snapshot is a 128K
  AY-music hack: beeper `OUT (FEH)` becomes `OUT (FBH)` and `B5BEH` pages in
  a music player. Its scenario data loads into the original engine; the
  AY music is not carried over.
- No CPC dump of Expansion Kit 2 exists on cpcrulez, so Stardrive, Laser
  Platoon, and the fan scenarios use the Spectrum tile fallback.

## Integration

- The original menu option 5 still passes ID `68H`. On the Spectrum this
  loaded whatever expansion block came next on the tape. `TVC_MULTILOAD` now
  loads a small `EXP.CAS` overlay to `B621H`. That area is about to be
  replaced by the scenario payload. The overlay prints the expansion list with
  the engine's own message printer and returns the chosen ID `68H-71H`.
- File names follow the ID: `Lxx.CAS` payload and `Gxx.CAS` graphics, where
  `xx` is the hex ID. Existing saves with ID `68H` still select Cyber Hordes.
- `prepare.py` downloads and verifies each snapshot by URL and SHA-256.
  `tools/media.py` gains a generic URL download and `.z80` memory reader.
- The disk becomes 720K (`rtvc-dsk new720`).

## Validation

Run `verify.py`. In the emulator, choose each expansion from the submenu,
reach deployment and the first turn, and compare `B621H-FFFFH` after load
with the source payload. Test save/load from an expansion scenario.
