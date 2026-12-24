# Laser Squad

This is the ZX Spectrum 48K to TVC port of Laser Squad.

The port is disk-based. It builds an autorun `LOADER.CAS`, two initial program
files, one payload file for each later multi-load (original data plus small
fixes listed in [ERRATA.md](ERRATA.md)), and one matching
offline-converted native graphics file into a 720 KiB TVC DSK image.

The disk's first file is `INTRO.CAS`, a new TVC intro built from
[lsqintro/](lsqintro/README.md), so `load "*"` starts it. Space ends the
intro and loads `LOADER.CAS`; `load "loader"` skips the intro.

## Scenarios

The scenario menu keeps the original five options. Option 5, EXPANSION, which
on tape loaded whichever expansion block came next, opens a second menu:

| Key | Expansion | Origin |
| --- | --- | --- |
| 1 | The Cyber Hordes | Expansion Kit 1 |
| 2 | Paradise Valley | Expansion Kit 1 |
| 3 | The Stardrive | Expansion Kit 2 |
| 4 | Laser Platoon | Expansion Kit 2 |
| 5 | Dead City | fan-made |
| 6 | Saboteurs | fan-made |
| 7 | The Melter Squad | fan-made (128K AY music not carried over) |
| 8 | The Assassins 2 | fan-made |
| 9 | Hostile Takeover | fan-made |
| 0 | Return to the Moonbase | fan-made |

The two Kit 1 scenarios use CPC graphics like the main three. The others have
no CPC release. They borrow the CPC tiles and palette of the scenario they
share the most artwork with, and their remaining glyphs are converted from the
Spectrum. The fan scenarios reuse almost all of their art from the base game.
The Stardrive and Laser Platoon have mostly new art, so most of their tiles
are conversions. Seven more
fan scenarios (Mafia, Blue Planet, Rescue Rangers, The Aliens, Amazones, Coal
Corp, Biowar) need a modified Russian engine and are not included.

Some scenarios can hang or crash because of faults in their original data.
[ERRATA.md](ERRATA.md) lists each fault and fix by scenario.

## Build

Install [uv](https://docs.astral.sh/uv/); it runs the scripts with Python 3.11
or newer. The TVC sources are assembled with `rtvc-asm` from the
[rtvc](https://github.com/teki/rtvc) project
([reference](https://github.com/teki/rtvc/blob/master/info/assembler.md)).
Build compatible `rtvc` command-line tools, or set
`RTVC_BIN_DIR` or `RTVC_ROOT`. With sibling `rtvc` and `tvc-ports` checkouts,
run:

```sh
uv run prepare.py
uv run build.py
```

The first preparation downloads the exact Laser Squad TAP archive from World
of Spectrum and verifies both the ZIP and selected TAP member. Later builds use
the ignored local cache.

The map graphics and palettes come from the Amstrad CPC release, which
preparation also downloads (from CPCRulez) and verifies. It also downloads
the six fan scenario snapshots listed in [sources/README.md](sources/README.md).

The final image is written to:

```text
dist/lasersqd_tvc.dsk
```

Launch it from this directory with:

```sh
../../tools/rtvc -d dist/lasersqd_tvc.dsk
```

Run the clean post-change smoke checks with:

```sh
uv run verify.py
```

Generated `build/` and `dist/` files are ignored.
The game menu's Save option writes one `SAVE.CAS` slot to the mounted DSK;
Load Game then scenario 4 reads it. Keep a copy of the DSK if you want to
retain that save across `build.py`, which recreates the image.

## Port Documentation

- [Current technical notes and history](notes.md)
- [Validation scenarios](validation.md)
- [Original and reference media](sources/README.md)
- [Recovered disassembly](disassembly/README.md)
- [Port-specific agent instructions](AGENTS.md)

The earlier files remain in `rtvc/data/porting` until this copy has been
reviewed and the old repository is cleaned separately.
