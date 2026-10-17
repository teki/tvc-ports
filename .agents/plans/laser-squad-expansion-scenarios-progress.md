# Laser Squad expansion scenarios: progress

## Completed (2026-10-17)

- Source survey: TAP blocks 9-12 are the four official expansions; fan
  snapshots 15-20 run on the original engine. Snapshots 8-14 (Russian engine)
  are excluded by user decision.
- `tools/media.py`: `ensure_download` and `read_z80_memory` (v1-v3,
  48K/128K). `port.toml` `[[fan_snapshots]]`, `prepare.py fan_snapshots()`,
  and `sources/README.md` document the snapshots.
- `build.py`: `TAP_SCENARIOS` plus snapshots produce `L64`-`L71` and
  `G64`-`G71`. `EXP.CAS` is assembled from `src/lasersqd_expansion_menu.asm`.
  The disk is 720K.
- Loader: `TVC_MULTILOAD` runs `EXP` for `68H`. `TVC_SCENARIO_NAMES` builds
  the hex file names, and `TVC_LOAD_PAYLOAD` can stop after `B621H-BFFFH`.
  46 bytes of resident support remain.
- `cpc_graphics.py`: out-of-range descriptors map to the blank tile. Fixed
  `E65FH` entries are pre-coloured, which fixed slow scrolling. Scenarios
  without CPC media borrow a donor's CPC tiles (`derive_cpc_scenario`) and
  convert their remaining glyphs.
- The expansion menu has X: BACK. Fixed
  `E65FH` entries are pre-coloured, which fixed slow scrolling. Scenarios
  without CPC media borrow a donor's CPC tiles (`derive_cpc_scenario`) and
  convert their remaining glyphs.
- The expansion menu has X: BACK.
- `verify.py` covers all 13 scenarios, `EXP.CAS`, and the new hooks.

## Validation run

`verify.py` passes. The headless emulator checks are listed in
`ports/laser-squad/validation.md` under Expansion Scenarios.

## Next steps

- Interactive play of the expansions beyond deployment, and a save made from
  within an expansion.
- Optionally, a second engine build for fan scenarios 8-14.
- TODO: hand-convert the remaining Spectrum glyphs and unit sprites to CPC
  style (counts in `notes.md`, "Borrowed CPC tiles").
- TODO: hand-convert the remaining Spectrum glyphs and unit sprites to CPC
  style (counts in `notes.md`, "Borrowed CPC tiles").
