# Celeste Classic for the TVC

A reimplementation of [Celeste Classic](https://www.lexaloffle.com/bbs/?pid=11722)
by Maddy Thorson and Noel Berry (PICO-8, 2015) for the TVC. The game logic is
translated by hand from the Lua in the original cartridge; maps and sprites
are converted from it at build time.

**Status: complete except for the music.** All 31 rooms with their objects,
room titles, time, sound effects, and the summit. It runs on a plain 64K TVC.
Nobody has played it from start to end yet.

## Download

Version 1.1 is on [itch.io](https://teki-gm.itch.io/celeste-classic-tvc), where
it can also be played in the browser. The older version 1.0 is on
[archive.org](https://archive.org/details/celeste-classic-videoton-tvc).
Load `celeste.cas` in an emulator or on the machine.

## Build and run

The port is written in Z80 assembly (`src/`) for `rtvc-asm`, the assembler of
the [rtvc](https://github.com/teki/rtvc) emulator project. `build.py` runs it to
make the CAS; other assemblers are not supported. Its syntax is described in the
[assembler reference](https://github.com/teki/rtvc/blob/master/info/assembler.md).

You need [uv](https://docs.astral.sh/uv/) and the `rtvc` tools. Either unpack a
[release](https://github.com/teki/rtvc/releases) and set `RTVC_BIN_DIR` to its
folder, or build the source in an `rtvc` checkout next to this repository.

From this directory:

```sh
uv run prepare.py
uv run build.py
../../tools/rtvc -m 64k,tvc12 -i dist/celeste.cas
```

`prepare.py` downloads the cartridge into the ignored `sources/` directory and
checks its SHA-256. `rtvc -i` loads and starts the CAS directly.

| Action | Keyboard | Joystick |
| --- | --- | --- |
| Move, aim | I, J, K, L | stick (built-in or external) |
| Jump | C | fire |
| Dash | X | accelerator |
| Change speed | T | |
| Previous, next room | B, N | |
| Start screen | Esc | |

The game starts at the original speed. **T** switches to one logic step per
picture, which is 17% slower but moves more evenly. The border flashes green
for the original speed and red for the slower one.

`uv run verify.py` makes a clean build and runs the emulator checks; see
[validation.md](validation.md). Design and measurements are in
[notes.md](notes.md).

## Rights

This is an unofficial, free fan port, not affiliated with or endorsed by the
original authors. The original game, its graphics, and its levels belong to
Maddy Thorson and Noel Berry. The cartridge page states no license that we
found, and the authors have not been asked for permission. The repository's
MIT License does not cover the game-derived material in the CAS.

The CAS is published on itch.io and archive.org. The cartridge, the generated
CAS, and everything under `build/` are not committed here. For removal requests,
open an issue in this repository.
