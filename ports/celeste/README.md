# Celeste Classic for the TVC

A reimplementation of [Celeste Classic](https://www.lexaloffle.com/bbs/?pid=11722)
by Maddy Thorson and Noel Berry (PICO-8, 2015) for the TVC. The game logic is
translated by hand from the Lua in the original cartridge; maps and sprites
are converted from it at build time.

**Status: all 31 rooms with all their objects**, without sound. It runs on a
plain 64K TVC. Room titles, the time display, and the last effect at the summit
are missing. Nobody has played it from start to end yet.

## Build and run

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
| Move, aim | cursor keys | stick |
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

The cartridge page states no license that we found. The cartridge, the
generated CAS, and everything under `build/` stay local. Ask the authors
before distributing a build.
