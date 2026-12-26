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
| `0100H-18FFH` | lookup tables, variables, current room, stack |
| `19EFH-6C6DH` | program and graphics |
| `6C6EH-873FH` | packed U2 contents, not needed after the start |
| `7000H-7FFFH` | cloud coverage: a count per byte column and pair of rows |
| `8000H-BFFFH` | video RAM; behind it in U2: rooms, object lists, tiles, start screen, sounds, title boxes (to `B516H`) |
| `C000H-DFFFH` | background: tiles and clouds, 64 bytes x 128 rows |
| `E000H-FFFFH` | composed picture: background and objects |

The packed data may extend into page 2: before unpacking it is moved to
`C000H`, which is free then. The program itself has to end below `7000H`.
`pack.py` describes the format. All rooms and tiles go
through one stream, so rooms share their repeating parts: 10.9 KB become
5.4 KB. The start screen is packed inside it once more and is unpacked to
`C000H` when shown. U2 takes the place of the video RAM only while a room is
loaded or a tile is drawn.

## Start screen

`title.py` composes it at build time from the original logo (room 31), a 3 x 5
font drawn for this project, credits, and the controls. The original shows
"matt thorson" and "x+c"; the credit here uses the name Maddy Thorson. The TVC
has no palette in 16-colour mode, so the start flash repaints the picture in
white three times.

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

## Springs, balloons, and falling floors

These rarely change, so they are drawn into the background and cost nothing to
show (`src/blocks.asm`). A change redraws the tile cells, puts the clouds back
from the coverage counts, and notes the area in `DIRTY`; `DRAWALL` copies it
to the composed picture and the next blit to the screen. A falling floor is
solid through bit 0 of its tile attribute, so the collision code has no extra
case. `OBJS` keeps the original's object order (by column, then row, before
the player), which decides what happens within one step.

A balloon can cover 18 rows of its column. `STRIPS` keeps the clean tiles
behind each one. No balloon in the cartridge overlaps a spring or a floor.

## Movement keys

I, J, K, and L move like the joystick, for machines with a weak or broken one.
The keyboard has no diodes
([matrix](https://github.com/teki/rtvc/blob/master/info/tvc.md#keyboard)), and
K, L (row 5) and C, X (row 6) share columns 1 and 2: any three of them also
read as the fourth. `READKEYS` drops K when all four read as pressed, so that
L + C + X dashes to the right. If K was down before, it drops C, so K + L + X
dashes down and right. Two cases stay wrong on a real machine: K + L and then
C also dashes, and K pressed while L and C are held dashes instead of aiming
down. The joystick has no such cases with C and X.

## Keys, chests, memorial, orb, and flag

A room has at most one of each, so `src/items.asm` keeps them in variables.
Keys, chests, the orb, and the flag are sprites. The big chest, the memorial's
text, and the flag's result are drawn into the background. A death after the
big chest or the flag loads the room again to restore it.

The original makes some updates while it draws, and does not draw while the
game is frozen. `ITEMSHOW` holds these. A fruit from a chest or the breaking
wall comes after the player in the object list, all others before
(`FST` = 3 or 2).

The skip keys set the number of dashes: two above 2200 m, where the orb is,
and one up to there.

With two dashes the hair is white and green. `RECOLOUR` makes these player
images from the red ones when it draws them.

## Room titles and the summit

`ROOMTITLE` prints the title and the time once into the composed picture and
keeps the two boxes in U2 (`TITLEBUF`). `TITLEDRAW` copies them over every
picture, before the snow. This costs about 12,000 T-states a picture while the
title is shown; printing it again, when the second changes, costs 60,000 once.

At the summit the black sides are part of the background, one byte column more
or less on each side in a step. The snow stays out of them.

## Sound

`sound.py` turns the cartridge's effects into (frames, divisor, volume)
entries. They lie in U2; `PLAY` copies one to `SNDBUF` and the frame interrupt
sends the entries to the sound ports. The TVC has one square wave, so a new
effect replaces the old one. `PSFX` follows the original's rule that small
effects do not interrupt important ones ("sfx_timer").

The start effect (38) is cut to the length of the buffer: the first room's
sound follows before its end.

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
| 100 m | original | 29.9 | 120,856 | 183,919 | 15 of 192 |
| 100 m | slower | 24.6 | 109,270 | 141,956 | 1 of 192 |
| 400 m (12 falling floors) | original | 29.8 | 127,544 | 181,177 | 30 of 198 |
| 700 m (10 platforms) | original | 29.8 | 133,028 | 190,157 | 30 of 167 |
| 700 m | slower | 24.1 | 115,077 | 161,065 | 6 of 215 |
| 1500 m (floors, spring, balloon) | original | 29.8 | 145,876 | 230,862 | 34 of 98 |
| 2100 m (6 balloons, spring) | original | 29.8 | 137,238 | 231,783 | 40 of 148 |

The table leaves out the pictures up to the end of the room title. They take
129,000-167,000 on average; most of that second the player is still arriving.

Random input takes another course after each change to the program, so the
counts of late pictures vary between builds.

With the player standing still, the rooms take 106,000-132,000 T-states a
picture, except 700 m with 140,000. Special scenes: 146,000 while the memorial's
text appears, 171,000 with the big chest's rays, 151,000 with the orb.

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
  in the original, by up to two pixels. In 27 rooms with random input this
  happened at most twice per run.
- Cloud edges move in steps of two pixels, and cloud rows and heights are even.
- With two or more smoke puffs on the screen, each cloud moves in every second
  update, twice as far.
- In a room with four or more platforms there are 8 clouds instead of 17, they
  always move in every second update, and they stop while there is smoke. At
  most 4 smoke puffs are kept instead of 8.
- A platform that does not move in an update is not redrawn, so a passing
  snowflake can leave a gap in it for an update or two.
- In a room with three or more balloons the clouds also move in every second
  update. A balloon's string changes only when the balloon moves by a pixel,
  and one balloon moves per picture, so some move a picture or two late. Their
  collision box is always exact.
- Falling floors and the big chest are filled with black, not dark blue, which is reserved for
  clouds.
- While the big chest opens, the border flashes instead of the background.
  After it the clouds stay blue and the background black (pink and dark purple
  in the original).
- The rays from the big chest: at most 12 at a time.
- The memorial's text disappears from left to right in eight steps.
- At the summit the sides go dark by up to 2 pixels a step, so a dash can be
  ahead of them. After a death they open again instead of vanishing.
- A room title is in front of the player even just after the arrival.
- One square wave instead of four channels and eight instruments. Noise is a
  random tone in every TV frame, and notes shorter than a frame can be lost.
- Large snowflakes are aligned to two pixels. Smoke is not flipped vertically.
- Screen shake is horizontal only, by two pixels (CRTC R2).
- Death particles have two sizes instead of shrinking gradually.

## Not done yet

- Music. Its three or four voices would need a new one-voice arrangement.
