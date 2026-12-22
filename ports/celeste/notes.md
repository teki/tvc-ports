# Celeste implementation notes

## Sources

- The cartridge (`port.toml`) is the only source for behavior, constants,
  maps, and graphics. `prepare.py` writes its Lua to `build/celeste.lua`.
- [CelesteNext](https://github.com/dcrespo3d/CelesteNext) (Spectrum Next,
  GPL-3.0) was looked at for feasibility only. Do not copy from it: this
  repository is MIT-licensed.

## Display

16-colour mode gives 128 pixels a line, the PICO-8 width. Each of the 128 rows
is shown on two lines, so the picture has 256 lines and fills the 16 KiB of
video RAM exactly. The CRTC values are described in the
[TVC knowledge document](../../knowledge/tvc.md#256-line-picture).

PICO-8 colours map to TVC colours in `port.toml`. TVC dark blue is reserved
for clouds, which lets the code tell cloud pixels from tile pixels.

## Memory

| Address | Use |
| --- | --- |
| `0038H` | interrupt handler, counts TV frames |
| `0100H-18FFH` | lookup tables, variables, stack |
| `19EFH-5ADCH` | program and graphics (two rooms) |
| `7000H-7FFFH` | cloud coverage: a count per byte column and pair of rows |
| `8000H-BFFFH` | video RAM |
| `C000H-DFFFH` | background: tiles and clouds, 64 bytes x 128 rows |
| `E000H-FFFFH` | composed picture: background and objects |

## One picture

A picture takes two TV frames (125,600 T-states, 24.9 Hz). It starts at the
frame interrupt on the last picture line:

1. `BLITALL` copies the areas that changed to the screen.
2. `TICK` runs the game logic ("_update") once or twice; see below.
3. `CLOUDUPD` changes the background at the cloud edges. If the composed
   picture has the same byte as the background, no object is there, and the
   new byte goes straight to the composed picture and the screen.
4. `ERASEALL` restores the composed picture under last update's objects.
5. The objects are drawn into the composed picture.

Every object has a slot with its old and new rectangle. The screen only ever
receives finished pictures of an area, so nothing flickers without a second
screen buffer. A moving object can still tear when the beam crosses the copy.

Sprites are stored for both half-byte positions. Except for the player's, they
also exist as code that is used when the sprite is not clipped.

## Game speed

The original logic runs 30 times a second. Its constants are not rescaled for
25 Hz: timers of a few steps do not divide, and the movement loop runs
`abs(amount) + 1` times, so distance is not proportional to speed. Instead,
`STEP` holds everything that changes the game, and `TICK` decides how often to
run it. Every TV frame adds 3/5 of a step to `STEPC`, so most pictures get one
step, every fifth gets two, and a late picture is made up for (at most two
steps a picture). Snow and clouds move once a picture, 1.2 times as far.

`SPD30` = 0 (the T key) gives one step a picture.

## Measurements

2026-12-22, rtvc, plain 64K, 250 pictures of random input
(`tests/check_game.py`):

| Room | Speed | Steps/s | Mean T-states | Maximum | Late pictures |
| --- | --- | ---: | ---: | ---: | ---: |
| 100 m | original | 29.8 | 116,446 | 174,545 | 11 |
| 100 m | slower | 24.8 | 105,512 | 141,507 | 1 |
| 700 m | original | 29.9 | 127,991 | 207,325 | 38 |
| 700 m | slower | 24.3 | 119,919 | 198,211 | 12 |

A single picture over 125,600 does no harm: the next one starts at once and
catches up. A late picture means that one picture lasted three TV frames.
Loading a room takes about half a second.

Rough costs per update: clouds 52,000 (17 clouds), snow 21,000, player and
hair 12,000 to draw, one smoke puff 4,500, one moving platform 4,000-5,000.

## Differences from the original

- 24.9 pictures a second instead of 30. The logic keeps its 30 steps, so about
  every fifth picture moves things twice as far.
- Speeds and remainders are 8.8 fixed point instead of 16.16. A step that ends
  next to a rounding point can move the player one step earlier or later than
  in the original, by up to two pixels. In nine random runs this happened at
  most once per run.
- Cloud edges move in steps of two pixels, and cloud rows and heights are even.
- With two or more smoke puffs on the screen, each cloud moves in every second
  update, twice as far.
- In a room with four or more platforms there are 8 clouds instead of 17, they
  always move in every second update, and they stop while there is smoke. At
  most 4 smoke puffs are kept instead of 8.
- A platform that does not move in an update is not redrawn, so a passing
  snowflake can leave a gap in it for an update or two.
- Large snowflakes are aligned to two pixels. Smoke is not flipped vertically.
- Screen shake is horizontal only, by two pixels (CRTC R2).
- Death particles have two sizes instead of shrinking gradually.

## Not done yet

- The other 29 rooms and their objects: springs, balloons, falling floors,
  keys, chests, the message, the big chest, the orb, and the flag.
- Title screen, room title, timer, "1000" after a fruit, ending, and sound.
- Rooms are stored unpacked (256 bytes each). All 32 take about 3.5 KB with
  zlib.
