# Celeste Classic two-room prototype

Reimplement [Celeste Classic](../../ports/celeste/README.md) (PICO-8) for the
TVC. This plan covers a prototype that settles speed and flicker before all
31 rooms are built. No sound.

## Decisions

- Type: `reimplementation`, translated by hand from the cartridge's own Lua.
  CelesteNext (GPL-3.0) is not used as a source.
- Target: plain 64K TVC. 16-colour mode, 128 x 256 lines: every PICO-8 row is
  shown on two lines and nothing is cropped.
- One game update per two TV frames (24.9 Hz; the original runs at 30 Hz).
- Rooms: 100 m (first room) and 700 m (ten moving platforms, worst case).

## Renderer

- `C000H` background with clouds, `E000H` composed picture (both 64 bytes x
  128 rows, U3), `8000H` video RAM.
- Each update restores the changed areas from the background, draws into the
  composed picture, and copies only changed areas to video RAM, starting at
  the frame interrupt. The screen never shows a half-drawn object.
- Clouds change only at their edges. A coverage count per byte (`7000H`)
  handles overlapping clouds.

## Validation

- Measure the T-states of each update in both rooms, against the budget of
  two frames (125,600).
- Compare the player's path with a Python model of the original Lua.
- Screenshots of both rooms.
