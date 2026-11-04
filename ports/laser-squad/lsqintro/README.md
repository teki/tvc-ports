# Laser Squad TVC Intro

A split-mode TVC intro: a 16-color banner over a 4-color star field and a
2-color ROM-font scroller that moves one pixel a frame, with one DAC sample
written on every scanline.

- `intro.asm`: hand-timed source; `build.py` fills its `{{...}}` data markers.
- `banner.tvc`: 5,760-byte 16-color banner (90 lines of 64 bytes).
- `build.py`: generates `build/intro.gen.asm`, assembles `dist/intro.cas`,
  and writes `build/intro.toml` and `build/intro.sym`.
- `run.py`: starts headless rtvc with `dist/intro.cas`, saves two screenshots
  to `build/shots/`, and prints the frame counter and screen bands.
- `timing.py`: measures the T-states of every scanline type, where the
  labelled mode-change and scroller lines start, 300 frame periods at
  `FRAME_SYNCED`, and the 16-color rows in ten screenshots.

## Timing

Each `OUT (06H)` writes both the DAC sample and the video mode, so the loop
must stay locked to the beam. Every line pair takes 400 T-states including
video RAM wait states; a star pair, for example, is a 197-T music line and a
203-T work line (200 T plus 2–3 T of waits). The loop is 314 lines, one CRTC
frame of 62,800 T, minus 92 T that `FRAME_WAIT` spends polling the frame
interrupt request (port `59H` bit 4) before acknowledging it on port `07H`.

Lines 232–239 show the scroller in 2-color mode. Lines 92–219 shift its 512
bytes left one pixel with `RL (HL)`, 8 bytes a line pair, finishing before
the text is drawn, so it never tears. The carry crosses the music code in
F′. Each row's new pixel comes from its byte in `FEED`, which is shifted with
`SLA`; one `FEED` byte a frame is reloaded from the 256-byte `FEEDTAB`, which
`build.py` builds from the ROM font, with each font column lasting two frames.
Video RAM waits make the chain's timing differ from the nominal T-states, so
its padding was tuned with `timing.py`.

The intro sets the CRTC start address (R12–R13) to 0 and the cursor address
(R14–R15) to the firmware value `0EFFH`, so the request follows the last paper
line. VT-DOS leaves `0AFFH`, which would request it at line 175.

Expected `timing.py` results: line pairs of 400 T; the labelled line starts
within 1 T of 200 T a line (14 T late after a loop exit, as noted in the
script); every frame period 62,800 T, with `FRAME_SYNCED` on the 62,800-T
grid; and 16-color rows 56–235 (paper lines 0–89) in every screenshot.

The scroller font is read from the rtvc `roms/TVC12_D4.64K` at build time.

```sh
./build.py
./run.py
./timing.py
../../../tools/rtvc -i dist/intro.cas
```
