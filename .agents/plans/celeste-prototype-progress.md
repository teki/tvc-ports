# Celeste two-room prototype progress

## Current state

Both rooms are playable on an emulated plain 64K TVC at 256 lines, without
flicker. The logic runs at the original 30 steps a second with 24.9 pictures;
T switches to one step a picture for comparison. In the 700 m stress room 38
of 250 pictures are one TV frame late. The question behind the prototype is answered:
the full game is feasible on a plain 64K.

## Completed

- Cartridge decoder, graphics converter with compiled sprites, build, and
  verification.
- Renderer, clouds, snow, player, hair, spawn, death, platforms, flying fruit,
  breaking wall, smoke, shake, and freeze.
- Reference model of the player and emulator checks.

## Validation run

- `uv run verify.py` on 2026-12-22: all path and picture checks pass. See
  [validation](../../ports/celeste/validation.md) for what is not covered.

## Next steps

- Play test: controls, both speeds, and palette (the purple rock is a
  first choice).
- Keep both speeds (decided 2026-12-22); offer the choice on the title screen too.
- Try the 256-line picture on a real TVC.
- Full game: remaining objects, room packing, title, ending, sound.
