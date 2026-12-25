# AGENTS.md — Laser Squad

Read the repository [port-game skill](../../.agents/skills/port-game/SKILL.md),
[Spectrum notes](../../knowledge/zx-spectrum.md), and
[TVC software notes](../../knowledge/tvc.md) before changing the port.

## Invariants

- This is a translation of the original Spectrum program, not a
  reimplementation.
- The verified World of Spectrum `LASERSQD.TAP` member is the build authority
  for original load blocks; `prepare.py` downloads it into the ignored source
  cache when absent.
- Keep original game logic and data intact; isolate TVC hardware translations
  in the tracked assembly overlays and loader support.
- Approved exception: map tiles, sprites, icons, and palettes come from the
  Amstrad CPC release (see the CPC section in `notes.md`). Both CPC tape
  sides are required sources, downloaded and verified by `prepare.py`.
  Scenarios with no CPC release borrow the tiles and palette of the CPC
  scenario sharing the most glyphs; their other glyphs are converted from
  the Spectrum (approved 2026-10-17; see Expansion scenarios in `notes.md`).
- Approved exception: `build.py` patches faults in the scenario payloads: an
  endless loop in every scenario's computer-player code, the missing
  occupied-square check in `STACKED_UNIT_SCENARIOS`, the first waypoint in
  every scenario, Paradise Valley's step pointer, and the start squares in `FAN_SPAWN_FIXES` (see `notes.md`). List every such patch by scenario in `ERRATA.md`.
- Approved exception: the CPC loading picture gets added credits for
  Julian Gollop, Target Games, and Blade Software (`LOADING_CREDIT` in `cpc_graphics.py`; see `notes.md`).
- Preserve the disk file names and multi-load stage-selection behavior.
- Do not commit `build/`, `dist/`, or diagnostic snapshots.

## Entry Points

- `prepare.py`: acquires and verifies the source TAP, then generates its
  ignored TOML description.
- `build.py`: creates `dist/lasersqd_tvc.dsk`.
- `verify.py`: performs a clean build and validates every CAS hash and DSK
  directory entry.
- `notes.md`: port map, findings, decisions, and historical progress.
- `validation.md`: automated and manual smoke checks.

After changing sources, patches, loaders, media handling, or shared tools, run:

```sh
uv run verify.py
```
