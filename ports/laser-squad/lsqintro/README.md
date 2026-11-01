# Laser Squad TVC Intro

A split-mode TVC intro: a 16-color banner over a 4-color star field and a
ROM-font scroller, with one DAC sample written on every scanline.

- `intro.asm`: hand-timed source; `build.py` fills its `{{...}}` data markers.
- `banner.tvc`: 5,760-byte 16-color banner (90 lines of 64 bytes).
- `build.py`: generates `build/intro.gen.asm`, assembles `dist/intro.cas`,
  and writes `build/intro.toml` and `build/intro.sym`.
- `run.py`: starts headless rtvc with `dist/intro.cas`, saves two screenshots
  to `build/shots/`, and prints the frame counter and screen bands.
- `timing.py`: measures the T-states of every scanline type, 300 frame
  periods at `FRAME_SYNCED`, and the 16-color rows in ten screenshots.

## Timing

Each `OUT (06H)` writes both the DAC sample and the video mode, so the loop
must stay locked to the beam. Every scanline takes 200 T-states including
video RAM wait states: a `*_MUSIC2` line is 197 T and the following work line
203 T (200 T plus 2–3 T of waits). The loop is 314 lines, one CRTC frame of
62,800 T, minus 105 T that `FRAME_WAIT` spends polling the frame interrupt
request (port `59H` bit 4) before acknowledging it on port `07H`.

The intro sets the CRTC start address (R12–R13) to 0 and the cursor address
(R14–R15) to the firmware value `0EFFH`, so the request follows the last paper
line. VT-DOS leaves `0AFFH`, which would request it at line 175.

Expected `timing.py` results: frame periods of 62,800 T with an occasional
62,801 T (half-T wait carries) and a 62,773 T poll correction about every 110
frames; `FRAME_SYNCED` within about 28 T of a 62,800-T grid; and 16-color rows
56–235 (paper lines 0–89) in every screenshot.

The scroller font is read from the rtvc `roms/TVC12_D4.64K` at build time.

```sh
./build.py
./run.py
./timing.py
../../../tools/rtvc -i dist/intro.cas
```
