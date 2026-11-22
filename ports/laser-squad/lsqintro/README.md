# Laser Squad TVC Intro

A split-mode TVC intro: a 16-color banner over a 4-color star field and a
2-color ROM-font scroller that moves one pixel a frame, with a two-voice DAC
synth riff, all driven by interrupts.

It is the first file on the Laser Squad disk, so `load "*"` starts it. Space
ends it. The intro restores what BASIC had: registers, stack, paging, the
firmware's IM 1 entry at `0038H`, the CRTC cursor (the firmware's 50 Hz
interrupt), the sound ports and mode from their mirrors. It also restores the
boot palette (00H, 50H, 44H, 41H) on a blank screen, then returns from `USR`.
`build.py` replaces `BASIC_START`'s line with `10 C=USR(6704):LOAD"LOADER"`,
so BASIC goes on to load the game. `../build.py` builds the intro and writes
it to the disk as `INTRO.CAS`, before the game's files.

- `intro.asm`: interrupt-driven source. It `INCBIN`s `banner.tvc` and the
  tables `build.py` generates, and uses `SET_CRTC` and `READ_KEY_ROW` from
  [../src/tvc.inc](../src/tvc.inc).
- `banner.tvc`: 5,760-byte 16-color banner (90 lines of 64 bytes): a space
  marine firing a laser at a combat robot. `banner.py` draws it (and
  `build/banner-preview.png`); run it again after changing the drawing.
- `build.py`: writes the star, scroller-feed, note, and tune tables to
  `build/*.bin`, assembles `dist/intro.cas`,
  patches its BASIC line with `rtvc-basic`, and writes `build/intro.toml` and
  `build/intro.sym`. `build(build_dir, dist_dir)` is what the disk build calls.
- `run.py`: starts headless rtvc with `dist/intro.cas`, saves two screenshots
  to `build/shots/`, and prints the frame counter and screen bands.
- `timing.py`: measures when each cursor interrupt's mode write lands and how
  far ahead of it the last timer tick finished, the samples a frame and the
  T-states between them, when the main loop finishes its frame, and the
  16-color rows in ten screenshots.

## Timing

Port `06H` holds both the video mode (bits 0–1) and the 4-bit DAC sample
(bits 2–5). Two sources share the IM 1 interrupt:

- The CRTC cursor interrupt switches the mode three times a frame: after line
  91 to 4-color, after line 231 to 2-color, and after line 239 to 16-color for
  the border and banner. Each handler moves the cursor (R14–R15) to the next
  switch. The cursor is at column 48, so the request arrives 98 T into the
  200-T line; the mode write ends 52–70 T later, in horizontal blanking. The
  lines either side of the 4- and 2-color switches (90–92 and 230–232) are
  black too, so a late or early write would not show.
- The sound timer, divisor `0FE7H`, interrupts every 400 T (two lines) with
  the next sample, the rate of the old per-line loop. Each cursor handler
  restarts the timer (`IN A,(5BH)`), keeping the ticks locked to the beam,
  and writes its own sample as long after the restart as a tick does after
  its request. The tick before each cursor interrupt turns the timer
  interrupt off and points the `JP` at `0038H` at that cursor handler, so no
  tick can delay the switch. All handlers sit in one page, so that `JP` is
  retargeted by its low byte.

A frame has 157 samples, as before. The main loop waits for the frame counter
that the line-239 handler increments, checks Space, then reloads a feed byte, steps the
tune, makes 35 star moves and shifts the 512 text bytes left one pixel with
`RL (HL)`. It is done by about line 102, long before the text is shown again.

The tune is an original 8-bar synth riff in A minor at 150 bpm, written as
note names in `MELODY` and `BASS` in `build.py`. The melody plays 16th notes
over the chords Am–F–C–G–Am–F–G–E while the bass pumps root and octave.
`build.py` turns it into `TUNE`, 128 two-byte steps of note offsets, and
`NOTES`, their phase steps. Every 5 frames the main loop's `TUNE_STEP` picks
the next step; the line-239 handler loads both voices' steps into `BC′` and
`DE′`.

Lines 232–239 show the scroller in 2-color mode. Each row's new pixel comes
from its byte in `FEED`, shifted with `SLA`; one `FEED` byte a frame is
reloaded from `FEEDTAB`, which `build.py` builds from `MESSAGE` and the ROM
font, with each font column lasting two frames: 16 bytes and 16 frames a
character. `FEED_P` walks round the table. The message is in capitals because
the 8-line band cuts off the descenders of the font's lower-case letters. The
handlers keep their flags in AF′, so the main loop's carry chain survives
them.

The intro sets the CRTC start address (R12–R13) to 0 and the cursor raster
(R10–R11) to 3, a one-line pulse on the last raster of a character row; the
switch lines 91, 231 and 239 are such rasters.

Expected `timing.py` results: mode writes 52–70 T after the request; the last
tick done at least 50 T before it; 157 samples a frame, 380–440 T apart; the
main loop done about 35,100 T after the line-239 handler; and 16-color rows
56–235 (paper lines 0–89) in every screenshot.

The scroller font is read from the rtvc `roms/TVC12_D4.64K` at build time.

```sh
./build.py
./run.py
./timing.py
../../../tools/rtvc -i dist/intro.cas
```
