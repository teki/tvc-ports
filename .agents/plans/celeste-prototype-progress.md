# Celeste two-room prototype progress

## Current state

The whole game except music runs on an emulated plain 64K TVC at 256 lines,
without flicker. The logic runs at the original 30 steps a second with 24.9
pictures; T switches to one step a picture. Busy rooms have pictures that are
one TV frame late; see the measurements in the port's notes.

## Completed

- Cartridge decoder, graphics converter with compiled sprites, build, and
  verification.
- Renderer, clouds, snow, player, hair, spawn, death, platforms, flying fruit,
  breaking wall, smoke, shake, and freeze.
- All 31 rooms in U2, skip keys, and a start screen with controls and credits.
- Springs, balloons, and falling floors, drawn into the background.
- Plain fruit, keys, chests, memorial, big chest, orb with double dash, flag with
  the result, game time, and death count.
- Step 3: room titles with the time, dark sides at the summit, sound effects.
- Reference model of the player, objects, and emulator checks.

## Validation run

- `uv run verify.py` on 2026-12-22: all checks pass. See
  [validation](../../ports/celeste/validation.md) for what is not covered.

## Next steps

- Play test: controls, both speeds, and palette (the purple rock is a
  first choice).
- Keep both speeds (decided 2026-12-22); the start screen names the key.
- Try the 256-line picture on a real TVC.
- Listen to the sound effects and play from start to end.
- Decide about music (one voice, about 900 bytes of program space left).
