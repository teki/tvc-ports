# Laser Squad Spectrum-to-TVC Port Notes

## Current Verified State

The disk port is playable. A user-confirmed end-to-end run passed the initial
questions, player-count and player setup, shopping-screen drawing, and the
required gameplay controls `Q`, `A`, `O`, `P`, and Space. The standalone build
recreates the same DSK as the last working `rtvc/data/porting` build.

The port preserves the original game and data and replaces narrow
hardware-facing boundaries: initial and runtime loading, Spectrum screen and
attribute rendering, palette selection, keyboard scanning, border output,
beeper sound, interrupt integration, and unsafe Spectrum stack assumptions.

The decisive failures found during the working-port investigation were:

| Symptom | Root cause | Implemented fix |
| --- | --- | --- |
| Numeric input stopped at menus or displayed a number without advancing | Laser Squad used several input contracts: its own numeric row scanner, Spectrum ROM `KEY-SCAN` for release/selection, and later a different gameplay handler | Patch every caller path and preserve the return value expected by each one |
| Ink-4 prompt text was invisible | Spectrum ink 4 fell through an incomplete lookup table to TVC palette index 0 (black) | Map ink 4 explicitly to the user-selected bright cyan and map unsupported visible inks to visible fallbacks |
| Shopping-screen drawing intermittently filled the display with data and the CPU later went rogue | The TVC firmware interrupt handler used more stack than Spectrum IM 1; with `SP=5E39H` it overwrote game coordinates, which then redirected drawing into the support code | Move the stack to safe U0 RAM at `4000H` and patch both the initial and post-multiload stack assignments |
| Loading screen worked but later screens were corrupt after adding the packing table | The enlarged support source at `1AB2H-21B1H` overlapped its `2000H-26FFH` runtime destination; forward `LDIR` overwrote source bytes before reading them | Relocate the support image backward with `LDDR` and reject an overlapping forward copy during the build |
| Gameplay controls did not react after the menus worked | The store/tactical handler at `B136H` read ULA rows directly and returned a packed active-low action byte; it did not use the translated ROM scan path | Add a separate TVC scanner preserving bits 0-4 for Space, Q, A, P, and O |

The intermittent drawing failure initially looked like an interrupt mapper
restore bug. Instruction tracing showed that the mapper was restored
correctly; the first meaningful corruption came from interrupt stack overlap.
This distinction matters because later invalid coordinates caused secondary
writes into `2000H-2FFFH`, making the failure look like self-modifying code or
bad paging.

## Diagnostic Checkpoints

The local ignored snapshots under `experiments/snapshots/` preserve the
investigation stages:

| Snapshot | Purpose |
| --- | --- |
| `nogreen.rtvcsnap.zip` | Prompt state where Spectrum green was incorrectly rendered as black |
| `baddraw.rtvcsnap.zip` | State immediately before pressing `1` triggered intermittent shopping-screen corruption |
| `problem.rtvcsnap.zip` | Playable drawing state used to isolate missing gameplay keyboard mappings |

The effective debugging workflow was to stop immediately before the failure,
use deterministic `key_press` input measured in 50 Hz frames, start a bounded
instruction trace, and follow the first invalid memory write back to its input
state. Screenshots established the intended visible result; mapper values,
stack depth, coordinates, and memory writes established the actual cause.

## Promoted Reusable Learnings

Future ports should discover the generalized lessons in the shared knowledge
base. This file remains the evidence record with Laser Squad addresses,
traces, false leads, and exact patches:

- [Spectrum keyboard contracts](../../knowledge/zx-spectrum.md#keyboard)
  summarizes why every polling, ROM-scan, release, and gameplay input path
  needs its original interface preserved.
- [Display and attribute translation](../../knowledge/zx-spectrum.md#display-and-attributes)
  records the visible palette-fallback and authoritative shadow-screen
  patterns.
- [Spectrum interrupts and timing](../../knowledge/zx-spectrum.md#interrupts-and-timing)
  and
  [TVC interrupt integration](../../knowledge/tvc.md#interrupt-integration)
  capture the target stack-depth and later-`SP`-assignment checks.
- [Tape and multi-load games](../../knowledge/zx-spectrum.md#tape-and-multi-load-games)
  and [TVC disk transfer and paging](../../knowledge/tvc.md#disk-transfer-and-paging)
  describe verified direct loading across mapped U2 and U3 without changing
  the original payload.
- [Corruption investigation](../../knowledge/tooling.md#corruption-investigation-pattern)
  preserves the reusable snapshot, deterministic input, bounded trace, and
  first-invalid-write workflow.
- [Reproducible inputs and validation](../../knowledge/porting.md#start-with-reproducible-inputs)
  describes rebuilding narrow overlays from verified source and validating
  content rather than only container shape.

## Loading Path

## Current Loading Path

### TVC disk loader draft

[lasersqd_loader.asm](src/lasersqd_loader.asm) builds the first TVC BASIC loader
artifact. The current strategy is disk-first: generate normal TVC `.CAS`
program files as working inputs to a DSK, then patch runtime loads to named
files.

The loader follows the same shape as
[`TVBALL.CAS`](https://github.com/teki/rtvc/blob/HEAD/progs/TVBALL.CAS):

- the outer CAS file has a 144-byte container header;
- the application metadata at `0080H` marks a BASIC program file
  (`type = 01H`) with autorun enabled (`FFH`);
- the payload is loaded at the BASIC program area address `19EFH`;
- a tokenized line 10 performs `CALL USR(6704)`, which enters code at
  `1A30H`;
- the assembly loader opens `LS1.CAS`, block-reads its payload to `7530H`, and
  calls `7530H`;
- after that returns, it opens `LS2.CAS`, block-reads its payload to `5E28H`,
  and calls `5E28H`.

```basic
10 CALL USR(6704)
```

This preserves the original Spectrum BASIC structure—load first block, call
it, load second block, call it—while moving both targeted loads into assembly
because TVC BASIC cannot load a named file to an explicit address. The second
stage is now the original `LSCODE` payload with a narrow TVC hardware overlay;
the DSK maps the first runtime IDs `64H`, `65H`, `66H`, and `68H` to one named
file each. The sequence for the later repeated `68H` TAP blocks remains to be
verified.

The standalone [lasersqd_loader.asm](src/lasersqd_loader.asm) shares one
`LOAD_BLOCK` routine between both stages. Its call sequence is:

```asm
        LD DE,FIRST_BLOCK_NAME
        LD BC,%FIRST_BLOCK_SIZE%
        LD HL,7530H
        CALL LOAD_BLOCK
        JR NZ,LOADER_DONE
        CALL 7530H

        LD DE,SECOND_BLOCK_NAME
        LD BC,%SECOND_BLOCK_SIZE%
        LD HL,5E28H
        CALL LOAD_BLOCK
        JR NZ,LOADER_DONE
        CALL 5E28H
```

`EA35H` is a BASIC `LOAD` helper: it evaluates the BASIC filename expression
and therefore cannot be called with an assembly filename in `DE`. Low-level
assembly filenames are length-prefixed (`DB 3,"LS2"`). The ROM variable at
`1705H` is the I/O device selector: the high nibble holds the device number
times `10H`, while the low nibble selects the operation. BASIC's verified disk
input setup stores `D0H` there (`50H` disk device plus the `80H` input bit), so
open, block input, and close dispatch as `D3H`, `D2H`, and `D4H`. In contrast,
the `20H` value normally present at the BASIC prompt selects the editor and
must not be inherited by a disk loader.

The generated code dispatches through the writable RAM trampoline at `001BH`.
It block-reads the 16-byte TVC application header to `19DFH`, then block-reads
the payload to its requested destination. The ROM disassembly confirms that
`CAS_BKIN` stores `DE` at `0D10H` and `BC` at `0D09H` before reading.

VT-DOS presents the floppy as a transparent replacement for cassette I/O.
Files inserted into the DSK therefore retain the full 144-byte CAS container;
the disk driver exposes the internal 16-byte application header first.

The checked-in loader source begins with `BASIC_START` and is passed directly
to `rtvc-asm --format cas`. The assembler owns the tokenized `10 CALL
USR(6704)` line, padding to `1A30H`, autorun metadata, and outer CAS container.
The Python build passes the two assembled payload lengths with `-d
FIRST_BLOCK_SIZE=...` and `-d SECOND_BLOCK_SIZE=...` (missing `%NAME%`
definitions fail before assembly) and writes the converted font to
`build/lasersqd_tvc_font.bin`, which the loader `INCBIN`s through `-I build`.

The loader assembles its support image with `PHASE 21BCH` and its hidden
code with `PHASE 0BC00H`, so every label in the TOML symbols is the address
the code runs at; only the `*_IMAGE` and `*_IMAGE_END` labels give the load
addresses that the bootstrap copies from. `ASSERT`s in the source check the
copy direction, the 2880H and 1 KiB limits, and the font size, which the
build script used to check. The LSCODE patches and `EXP.CAS` `IMPORT`
`build/lasersqd_loader_bootstrap.toml` for those addresses instead of taking
them as `-d` definitions. Port sources share the hardware macros in
[tvc.inc](src/tvc.inc), which expand to the instructions they name.

The two-stage path is verified end to end through the real BASIC `CALL
USR(6704)` entry. With breakpoints on both original entry addresses, the
debugger first stopped at `7530H` after the named `LS1.CAS` load, then at
`5E28H` after the first stage returned and the named `LS2.CAS` load completed.
The restored `LS2TVC.BIN` is exactly `57F9H` bytes, matching the original
`LSCODE` block. Current patches place TVC support in page-0 U0 RAM at `21BCH`,
change the immediate border port at `5E38H` from Spectrum `FEH` to TVC `00H`,
and redirect the numeric-key and Spectrum graphics entry points to it.

[build.py](build.py) builds the standalone disk image:

```bash
uv run build.py
```

Intermediate assembler TOML, raw BIN, and CAS files are kept under the ignored
`build/` directory. Only the completed disk image is retained under
`dist/`. The current image is `dist/lasersqd_tvc.dsk`.

Current files on the image:

| File | Source | Meaning |
| --- | --- | --- |
| `LOADER.CAS` | [lasersqd_loader.asm](src/lasersqd_loader.asm) | Autorun BASIC wrapper plus the two-stage assembly disk loader |
| `LS1.CAS` | [lasersqd_ls_7530_tvc.asm](src/lasersqd_ls_7530_tvc.asm) | Converted first-stage payload loaded to `7530H` |
| `LS2.CAS` | [lasersqd_lscode_5e28_tvc.asm](src/lasersqd_lscode_5e28_tvc.asm) | Original `LSCODE` payload plus the TVC hardware overlay, loaded to `5E28H` |
| `L64.CAS`-`L66.CAS` | `LASERSQD.TAP` blocks 6-8 | Scenarios 1-3 loaded at `B621H-FFFFH`, original but for the 3-byte loop fix every `Lxx` file has |
| `L68.CAS`-`L6B.CAS` | `LASERSQD.TAP` blocks 9-12 | Expansion Kits 1 and 2: Cyber Hordes, Paradise Valley, Stardrive, Laser Platoon |
| `L6C.CAS`-`L71.CAS` | `B621H-FFFFH` of fan `.z80` snapshots 15-20 | Dead City, Saboteurs, Melter Squad, Assassins 2, Hostile Takeover, Return to the Moonbase |
| `G64.CAS`-`G71.CAS` | Offline conversion of each scenario's tiles | One native GRAPHICS 4 tile table per scenario, loaded into ordinary U0/U1 RAM |
| `EXP.CAS` | [lasersqd_expansion_menu.asm](src/lasersqd_expansion_menu.asm) | Expansion chooser read to `B621H-BFFFH` for menu option 5 |

[lasersqd_lscode_5e28_tvc.asm](src/lasersqd_lscode_5e28_tvc.asm) is an overlay, not
a replacement implementation. The build takes the pristine `5E28H-B620H`
segment from verified `LASERSQD.TAP` block 5 and applies its patches. Address
`B621H` is
deliberately unavailable for appended TVC code because the original multiload
system loads and calls its first overlay there.

### Restored `LSCODE` startup trace

The original entry at `5E28H` disables interrupts, clears its workspace at
`5B00H-5E25H`, selects a black Spectrum border, sets the stack to `5E39H`, and
jumps to the original initializer at `B1C3H`. The current overlay retains that
original workspace clear, places TVC support in page-0 U0 RAM at `21BCH`, and
translates the border output to TVC port `00H`.

An end-to-end TVC debugger trace reached these original routines in order:

1. `5E28H` — restored `LSCODE` entry;
2. `B1C3H` — main initializer;
3. `602CH` — Spectrum bitmap/attribute clear;
4. `A276H` — initial option selection; and
5. `B0C8H` — input-device dispatch.

At the first input dispatch, `B0C7H` is zero, selecting control method 1 at
`B0E8H`. All four Spectrum control methods (Sinclair, Kempston,
Protek/AGF/cursor, and keyboard) produce the same active-low action byte
(fire, up, down, right, left in bits 0-4). The port reads the keyboard and the
TVC joystick together, so all four handler entries (`B0E8H`, `B0FDH`, `B117H`,
and `B136H`) jump to one TVC scanner: Space, Q, A, P, and O as described below,
plus keyboard row 8 (Fire, Up, Down, Right, Left). The built-in keyboard
joystick has no fire contact (only an external stick provides row 8 C3), so
Space is the fire key there. Row 9 (the other external port) is not read.
Numeric menus do not use this path.

With no method to choose, the `CONTROLS ?` screen at `B0ADH` is skipped: its
entry jumps to a support routine that only selects the normal-game palette
profile and returns, leaving `B0C7H` at `00H`. Both callers are affected: the
start-up path at `5E4CH` and option 1 of the `B1F7H` game-options menu. That
menu now offers three options. Its count at `B205H` is 3, the dispatch compares
at `B20EH`, `B212H`, and `B216H` become 1, 2, and 3 (save, load, verify), and
dictionary word `A9H` at `B071H` is rewritten in place, at its original 59-byte
length, to "1: SAVE GAME/2: LOAD GAME/3: VERIFY GAME". Each line is padded with
spaces to the original 18-character width. The original `CALL B0ADH` fallback
at `B219H` is now unreachable. The message and token data of the original
`CONTROLS ?` screen are left unpatched.

The scenario-selection path calls Spectrum ROM `KEY-SCAN` (`028EH`) at
`6A74H` while waiting for key release and again at `A290H` while accepting the
next selection. Both calls now target a page-0 TVC matrix scanner which returns
the original Spectrum numeric scan codes in `E`: `24H`, `1CH`, `14H`, `0CH`,
and `04H` for keys `1`-`5`, with `FFH` for no key. Codes for `0` and `6`-`9`
are mapped as well. Leaving the release-loop call unpatched can trap the menu
before the translated selection scan. Holding TVC key `1` for several 50 Hz
samples advanced the second module from its numeric wait in an end-to-end
debugger run.

The original keyboard control method 4 (`B0C7H` = `03H`) handler at `B136H`
does not call Spectrum ROM: it reads Spectrum keyboard rows directly through
port `FEH` and returns an active-low action byte with Space, Q, A, P, and O in
bits 0-4 respectively. The shared TVC scanner reads those keys at TVC
row/column positions `7/5`, `2/6`, `4/6`, `3/6`, and `3/2`, preserving the
original action-bit interface for the unchanged game logic.

The same page-0 image replaces only the hardware-specific bodies of the
original `602DH` screen clear, `6072H` normal glyph renderer, `64F7H`
double-height text renderer, and `60AFH` large four-quadrant renderer. It
retains coordinates at `5CFEH`, attributes at `5D00H`, and the original call
interfaces. The build converts the `B139H` font and each scenario's `E8DFH`
large table offline. The replacement renderers read those native masks and
write them directly to VID0 with the active four-color palette profile.

The firing cross is not a glyph. The original `8B7AH` routine XORs 21 pixels
through the common plotter at `8444H`: the center and offsets 1-5 along both
axes. The native port now translates that plotter itself, including set,
clear, XOR, and its logical collision result at `5DA5H`. The cross and later
direct-pixel paths therefore update VID0 without a Spectrum bitmap shadow.

For rapid testing, bypass BASIC and the initial disk input: start from the boot
snapshot with `dist/lasersqd_tvc.dsk` mounted and load
`build/lasersqd_loader_bootstrap.toml` (which includes the font),
`build/lasersqd_ls_7530_tvc.toml`, `build/lasersqd_lscode_5e28_tvc.toml`,
`build/lasersqd_tvc_support.toml`, and `build/lasersqd_tvc_hidden_video.toml`
with the debugger. After a scenario load, also inject the matching generated `Gxx.CAS`
payload at `2880H` (`1640H` bytes) and `4000H` (`1800H` bytes), then set
`PC=5E28H` and continue. The bootstrap TOML supplies the resident loader
prefix, including `LOAD_NATIVE_GRAPHICS` and `TVC_SAVELOAD`, which the game
calls at run time. The support and hidden-code TOMLs hold the same bytes as
`LOADER.CAS`, at their run addresses; all are ignored test intermediates.

This rapid path reached the replacement clear and normal-glyph entries under
debugger breakpoints. A captured framebuffer also showed the two original
large yellow insignia glyphs produced through the converted `60AFH` path.
After translating `64F7H`, the same path displays the original red `LASER
SQUAD` heading, yellow `WHICH SCENARIO ?` prompt, and cyan five-scenario list.
One small cyan glyph at the upper-left remains to be traced to its original
draw call. It is already visible before scenario selection and is not a
multiload status or the selected scenario number.

### Runtime multi-load transport

The original multiload boundary at `B15CH` prepares a `49DFH`-byte payload at
`B621H` and originally enters the Spectrum ROM tape loader through `B199H` and
`B1A0H`. Mode 1 now jumps to the page-0 TVC support while retaining the
original IDs selected by `B1C3H`: `64H`, `65H`, `66H`, and `68H`. `68H`
first runs the expansion chooser (see Expansion scenarios below), which
turns it into one of `68H-71H`. The file names are `L` and `G` followed by
the ID in hex.

Each original payload is stored as one named CAS containing its `49DFH`
bytes, changed only by the hang fixes described below. The page-0 loader maps U2 and U3 together, then block-reads
`09DFH` bytes straight to `B621H-BFFFH`. The remaining `4000H` bytes are read
in `1000H` chunks at `2880H` and copied to `C000H-FFFFH`. VT-DOS uses the
64K+ page-0 alias for any device transfer that reaches `C000H`, so the loader
keeps every read at or below `BFFFH`. The staging area is the low native-glyph
table: the following `Gxx` read replaces it, and a saved-game load rebuilds it
from `E8DFH`.

After that payload succeeds, the selector opens one derived
`G64`/`G65`/`G66`/`G68` file. Two reads from that single file place its first
89 native large glyphs at `2880H-3EBFH` and the remaining 96 at
`4000H-57FFH`. This uses ordinary 64K CPU RAM and VID0 only, while retaining
320 bytes below `SP=4000H`. A direct ID-`64H` test compared the original
scenario and both native destinations byte-for-byte after the ROM calls.

Every device call returns through `TVC_END_DOS`, which selects `B0H`
(U0/U1/U2/U3) and disables interrupts. VT-DOS itself enables interrupts, and
the firmware handler then maps SYS or the disk ROM over page 3. That is how
play reached the VT-DOS command line: `DIR` ran and returned to the game.
Laser Squad does not enable interrupts, so the original frame interrupt is
not part of play.

This replaced an earlier four-file staged transport which had assumed VT-DOS
could not write beneath its page-3 ROM window. The reusable
[direct-U3 disk probe](../../knowledge/tvc-disk-u3-read-probe.asm) disproved
that assumption for TVC 1.2 + VT-DOS.

`LS1` and `LS2` still use `LOAD_BLOCK`. Both end at or below `B620H`, so they
never reach `C000H`. Scenario and saved-game loads use `TVC_LOAD_GAME_PAYLOAD`.
A direct emulator call with mode 1 and ID `64H` reached the success return
under the previous single-transfer loader. The mapped memory at `B621H-FFFFH`
was then compared byte-for-byte with original TAP block 6; all `49DFH` bytes
matched. The split read was compared the same way at `B1E8H` after loading
`L64`: raw U2 `B621H-BFFFH` and raw U3 `C000H-FFFFH` matched the payload.

### Disk save slot

The original `B15CH` interface remains the boundary for menu save and load.
`B15CH` now jumps to loader-resident `TVC_SAVELOAD`, which keeps the original
mode in `A` and block ID in `B`. Mode 0 writes the live `49DFH` bytes at
`B621H-FFFFH`: `B621H-BFFFH` in one block output, then the U3 half in four
`1000H` chunks (see the 2026-12-16 save fix below). Mode 1
with ID `67H` reads that same file back through the split loader. Other mode-1 IDs keep that block ID in `A` and enter
`TVC_MULTILOAD`, which selects the scenario file from it. The file has the
normal 144-byte CAS outer container and 16-byte data-file application header.
The menu's existing state update at `71D7H` still runs before the save call.
VT-DOS replaces the one slot when Save is selected again. A saved-game load
rebuilds the native large-glyph cache from the restored `E79FH` descriptors
and `E8DFH` source glyphs before setting the original `B15BH` success flag.
The original verify mode 2 is still pending.

The control method at `B0C7H` lies in `LSCODE`, outside the saved payload.
A saved game loaded straight after boot therefore keeps the default `00H`.
Because every method uses the combined scanner, "PRESS FIRE TO CONTINUE"
accepts Space or the external-stick fire contact. The original Spectrum game
waits for Sinclair fire (`0`) here.

A TVC 1.2 VT-DOS GUI run from `lsq-menu.rtvcsnap.zip` created `SAVE.CAS` and
the saved payload matched the pre-save `B621H-FFFFH` memory byte-for-byte.
The generated DSK is writable at runtime; running `build.py` creates a fresh
image and removes its local save slot.

Known multiload TVC games often use BASIC only for the first program/bootstrap,
then let machine code perform later loads through ROM cassette routines. The
extension ROM contains cassette entries around `F3FAH`;
`data/TVC12_D7.64K.asm` identifies nearby routines:

| Address | Label | Current note |
| ---: | --- | --- |
| `F3FAH` | `LF3FA` | Cassette entry path referenced by EXT cassette wrappers |
| `F405H` | `CAS_OPEN_READ` | Opens a cassette file for reading |
| `F630H` | `CAS_BKIN` | Reads a block from cassette |
| `F653H` | `CAS_CHOUT` | Writes one character to an open cassette file |
| `F6ADH` | `CAS_BKOUT` | Writes a block to cassette |

The BASIC book photo confirms an internal `SAVE` file payload header before the
program memory image:

```text
byte 0       00H
byte 1       type byte; 01H for program files, 00H for ASCII files
bytes 2-3    size, including terminating 00H
byte 4       auto-run mode; non-zero means run immediately after LOAD
bytes 5-14   currently unused, zero
byte 15      version, zero
```

This 16-byte header is distinct from the outer CAS/tape block metadata.
`TVCBALL.CAS` shows bytes `7-8` set to `19EFH`, the BASIC program load area.
The generated Laser Squad loader mirrors that field. Later multiload blocks may
intentionally bypass or bend the normal file format for copy protection, so keep
that possibility open when designing the runtime loader.

For now, disk packaging reduces the problem: each converted code or data block
can become a named DSK file, and the runtime loader shim can map original
multiload block IDs to filenames.

#### Plain 64K save fix (2026-12-16)

A user on WinTVC reported that a Saboteurs save froze when loaded. Until
then the save wrote `B621H-FFFFH` in one VT-DOS block output. VT-DOS reads
the part from `C000H` through the page-0 U3 alias (`OUT (02H),F8H`), which
only the 64K+ has; on a plain 64K, page 0 stays U0. In rtvc
(`--machine 64k,tvc12,ex0:vtdos12`) 16,183 of the 16,384 saved U3 bytes
equalled U0 `0000H-3FFFH`, and a reload stopped at the redrawn scenario
menu around `74EDH`. Every earlier save test had run on the 64K+
`boot12dos` snapshot.

`TVC_SAVE_GAME` now writes only `B621H-BFFFH` itself and calls
`TVC_SAVE_GAME_U3` at `B15FH`, in LSCODE's Spectrum tape transport, which
has been unreachable since `B15CH` jumps to `TVC_SAVELOAD`. The loader
prefix had 6 free bytes and the support image 42, too few for the 45-byte
routine; an `ASSERT` keeps the code below the `B1A5H` `OUT (FEH)` that
`verify.py` checks. For each `1000H` chunk it swaps the U3 bytes with the
native tiles at `2880H`, writes the chunk from there, and swaps back, so no
`Gxx` reload is needed. The file format is unchanged; saves made on a 64K+
before the fix still load.

Checked in rtvc on both machines, with Saboteurs at the between-turns
option menu: right after the save, U3, U2 `B621H-BFFFH` and U0
`2880H-387FH` were unchanged; after Load Game and scenario 4, U3 equalled
the pre-save bytes exactly, and play continued to the tactical map.

#### Fan scenarios that freeze at high levels (2026-12-16)

The same report had Dead City freezing in 1-player mode, level 4, after the
last unit was deployed. This is in the fan data, not the port, and would
freeze the original Spectrum too. `A2B3H` uses the `B670H` mask table to
enable the computer's units for the chosen level. `A2EEH` then places each
of them at random in its `IX+1DH`-`IX+20H` area and retries until the square
is free and passable for the unit (`B726H` terrain table, `FFH` blocks it).
Some areas are one square, so the retry never ends when that square is
blocked. Checking every unit of all thirteen scenarios found two:

| Scenario | Unit | Area | Square | Levels |
| --- | --- | --- | --- | --- |
| Dead City (`6CH`) | `97H`, type 1 | row 26, column 36 | wall tile `03H` (floor `01H`/`6DH` on either side) | 1-player 3 and 4 |
| The Assassins 2 (`6FH`) | `98H`, type 1 | row 22, column 46 | wall tile `22H` | 1-player 4 |

The Assassins 2 keeps the original Assassins' area for unit `98H` (floor
`0FH` there), but its new map puts a wall on that square. The fan
engine's only differences are its menu text and a TR-DOS loader in place of
tape save/load, so the scenario data matches the published snapshots.

With the user's approval, `build.py` (`FAN_SPAWN_FIXES`) moves these start
squares onto floor in the same row. Each is a one-byte change to the unit's
`IX+1FH`; the build checks the original area bytes, and `verify.py` checks
that only those bytes differ from the snapshots.

| Scenario | Unit | Original column | New column |
| --- | --- | --- | --- |
| Dead City | `97H` | 36 (wall) | 35 (tile `6DH`) |
| Dead City | `98H` | 46 (walled in) | 51 (tile `6DH`) |
| The Assassins 2 | `98H` | 46 (wall) | 47 (tile `21H`) |

The first fix (2026-12-16) put Dead City `97H` in column 37, which is a closed
four-square pocket, and missed `98H`. On 2026-12-22 the tester's WinTVC
monitor showed the game frozen at level 4, turn 1, in the route search
(`PC=B780H`) for unit `98H` (`IX=D57FH`), start waypoint `B788H`=`20H`, target
`B789H`=`0EH`. That search ends after 2.07M T-states. The unit's square, row
22, column 46, has eight impassable neighbours, so the unit finds a route,
cannot step, spends no APs, and `B942H` starts over forever. Column 48 is
nearer but is a one-square alcove behind a door, where the unit also hung.

#### Computer unit loops at 0 APs (2026-12-22)

The tester's video showed a Paradise Valley Water Dweller repeating NOT ENOUGH
ACTION POINTS and its status panel during opportunity fire. This is a bug in
the original computer-player code, present in all thirteen scenario payloads
(addresses here are Paradise Valley's). `BA31H` handles a computer unit that
can be seen: it turns the unit towards the other one (`BD17H`), then tests the
count of units it sees (`5D59H`). If that is zero, `JP Z,B97AH` at `BA5FH`
picks a target again without testing `5D37H`, "this unit is finished". With 0
APs the turn fails, so a unit with no target (`C0A1H`=0) comes straight back
to `BA31H`, forever. It happens when the last AP moves a unit into view while
it faces away.

With the user's approval, `build.py` (`COMPUTER_LOOP_FIX`) replaces that
`JP Z` with `JR Z,+4` / `NOP`, which skips the `CALL BEA2H` and lands on the
existing `5D37H` test. The build requires exactly one matching site per
payload, and `verify.py` checks the site's address and that nothing else
changed. In paired simulated turns the fix changed no finished unit's square
or APs.

Known and not fixed: a computer unit can still, rarely, stall silently with
APs left when it has a target but no step to take (2 of about 7,300 simulated
Paradise Valley turns; 5 of 3,000 for Dead City unit `91H`). It is the
same retry as the walled-in unit above, but from ordinary squares.

A second fix, also approved, is specific to the TVC (`fix_step_pointer`).
`BCCCH` (Paradise Valley) stores each step through the
pointer at `BCE1H`, which is `0000H` in the payload until a computer unit
first wanders (`BB60H` calls `BD03H`, which sets it to `5C0AH`). A unit whose
type has behaviour bit 4 set (`98H`-`9AH`, only in Paradise Valley) can charge
through `BB9BH` and skip that. The writes then go to `0000H` upwards: ROM on
the Spectrum, but U0 on the TVC, where the second step overwrites the memory
map byte at `0003H` and the game crashes. Normal play should not get there,
because on every 1-player level at least two wandering units move before `98H`
on turn 1. It needs all of them to skip wandering, for example by seeing a
soldier at once. The build now stores `5C0AH` at `BCE1H` in the payload, and
`verify.py` checks that only those two bytes differ.

#### Computer units stacked on one square (2026-12-24)

A tester saw Dead City's Combat Droid-1 (`91H`) and Regnix (`9FH`) appear in
the middle of the building. In the attached save `92H` stood on `91H`'s square
with `+16H` (terrain under the unit) = `91H`, `91H` had no map cell, and `94H`
had `+16H` = `9FH`. The map drawing, scanner and cursor all read unit numbers
straight from the map, so a number left there as terrain shows a hidden unit.

Movement (`6F89H`) lets a unit step onto its own side. `702FH` saves the last
free position at `5D40H`; `9A16H` tests whether another unit of the same side
has the same position, and `7042H` then moves the unit back. The computer's
walk loop (`BB73H`) tries eight directions. All its exits end at `BC1AH`,
`CALL 9A16H` / `JP NZ,7042H` / `RET`, except the one with no direction left, a
bare `RET` at `BBB0H`. The Kit scenarios `68H`-`6BH` have the check there too.

With the user's approval, `build.py` (`fix_stacked_units`) makes that `RET` a
`JR BC1AH`. It changes 14 bytes in each of the other nine payloads.

The loop fix above is not the cause: with the original `JP Z` the simulated
turns stack just as often.

#### Route search from waypoint 0 (2026-12-24)

`BD60H` (Dead City addresses) returns the number of the waypoint a unit stands
on, or else the nearest one it can see. The second part keeps its result in
`BD5EH` and never clears it, so with no waypoint in view it returns the last
unit's result, or 0 if there was none. `B78CH` then searches from waypoint 0.
`B732H` skips that many adjacency lists with `DJNZ`, so 0 skips 256 and lands
in unrelated data, where the scan at `B74AH`-`B786H` found no end marker.

With the user's approval, `build.py` (`fix_first_waypoint`) starts the variable
at 1. The hanging turn finished with each of 11 waypoint numbers tried. Making
the lookup report "none" would be cleaner, but the callers have no room for it.

#### The Stardrive patches the engine (2026-12-24)

The computer-turn entry of `6AH` copies `C3 97 B8` from `B894H` to `6F60H`. The
engine there has `JR NC,6F09H` / `LD (HL),A`, which stores the terrain under
the unit as the step result. The Stardrive's version at `B897H` stores 1,
"blocked", instead. The engine is loaded once, so the patch survived into the
next scenario. With the user's approval, `TVC_LOAD_SCENARIO_GRAPHICS`, which
every scenario and saved-game load ends with, restores the three bytes.

#### Floppy LED (2026-12-16)

The user also saw the drive LED stay on through play. VT-DOS switches the
drive off later, from its HBF interrupt service. Each driver call sets the
motor timer at `D036H` to `6EH`. The service counts it down, calls the
page 2 driver at `CB49H` with `A=0` and `B=0`, and clears `D036H`. That
writes `00H` to the drive register at slot base + 4 and clears its `DFFBH`
and `D02CH` copies. Laser Squad runs with interrupts disabled, so that
service never ran after the game's last load or save.

`TVC_END_DOS_DRIVE_OFF` now makes the same call right after each close:
the two scenario-file loads (`TVC_LOAD_PAYLOAD`, `LOAD_NATIVE_GRAPHICS`)
and the save. It lives in LSCODE's unreachable tape transport after
`TVC_SAVE_GAME_U3` (`B18CH-B1A4H`). It maps page 3 to the card (`F0H`),
calls `DB2EH` (VT-DOS's far call) with `DW 0EB49H`, clears `D036H`, and
restores `B0H`. The drive goes off at once rather than 2.2 s later. The
bootstrap's `LOAD_BLOCK` reads are left alone: the scenario menu loads
straight after them. The call assumes port `03H` still selects the HBF
card's slot after the DOS call, as the interrupt service does.

rtvc does not model the drive motor or LED. A breakpoint trace showed the
call write `00H` to port `14H`, with `DFFBH` going from `C1H` to `00H`.

### TAP conversion

The verified source tape is downloaded when absent and converted to readable
TOML:

```bash
uv run prepare.py
```

The ignored `build/prepared/LASERSQD.TAP.toml` preserves all 13 original TAP
blocks. Its expected SHA-256 is recorded in `port.toml`. The sections are
grouped for loader/debugger use, and `tap_order` records the original tape
chronology:

| TAP block | TOML section | Meaning |
| ---: | --- | --- |
| 0 | `headers` | `LSQUAD` BASIC program header |
| 1 | `data_blocks` | `tap_program_0_LSQUAD` BASIC loader payload |
| 2 | `headers` | `LS` CODE header |
| 3 | `segments` | `tap_code_0_LS`, loads at `7530H`, length `067DH` |
| 4 | `headers` | `LSCODE` CODE header |
| 5 | `segments` | `tap_code_1_LSCODE`, loads at `5E28H`, length `57F9H` |
| 6 | `raw_blocks` | multiload/custom payload, flag `64H`, length `49DFH` |
| 7 | `raw_blocks` | multiload/custom payload, flag `65H`, length `49DFH` |
| 8 | `raw_blocks` | multiload/custom payload, flag `66H`, length `49DFH` |
| 9 | `raw_blocks` | multiload/custom payload, flag `68H`, length `49DFH` |
| 10 | `raw_blocks` | multiload/custom payload, flag `68H`, length `49DFH` |
| 11 | `raw_blocks` | multiload/custom payload, flag `68H`, length `49DFH` |
| 12 | `raw_blocks` | multiload/custom payload, flag `68H`, length `49DFH` |

The BASIC loader decodes to:

```basic
10 CLEAR 24100:
   LOAD "" CODE:
   RANDOMIZE USR 30000:
   INK 0:
   PAPER 0:
   PRINT AT 0,0;:
   LOAD "" CODE:
   RANDOMIZE USR 24104
```

This establishes the first-stage load sequence:

1. `CLEAR 24100` moves BASIC's RAMTOP below the machine-code area.
2. `LOAD "" CODE` loads `LS` at `7530H`.
3. `RANDOMIZE USR 30000` jumps to `7530H`.
4. The BASIC loader sets display attributes.
5. `LOAD "" CODE` loads `LSCODE` at `5E28H`.
6. `RANDOMIZE USR 24104` jumps to `5E28H`.

The seven later non-standard TAP blocks are no longer treated as ignorable
trailing data. They are preserved as `raw_blocks` because Laser Squad is a
multiload game. Their first bytes look code-like, for example block 6 begins
`C3 9F B8 C3 C4 BE C3 46 C1 C3 DE C1 C9 00 00 C9`. The destination and timing
for these payloads should be recovered by tracing the runtime loader.

### SkoolKit disassembly

[disassembly/](disassembly/) contains the SkoolKit 10.0
working set derived from `LASERSQD.TAP`: a pinned local Python environment
definition, tape and snapshot reports, an editable control file, the `.skool`
source, and generated labelled Z80 assembly. The canonical disassembly covers
the pristine `LSCODE` payload at `5E28H-B620H`; a separate loader-simulation
snapshot records the program waiting in the Spectrum ROM for its first custom
multiload block.

The rebuild commands and the current static-analysis limitations are documented
in [disassembly/README.md](disassembly/README.md).

### Historical snapshot bridge path

The previous snapshot bridge remains as an experiment, but its reference
snapshot is not a port input. Supply a compatible Spectrum 48K `.z80`
snapshot explicitly when using it:

```bash
uv run experiments/z80-bridge/z80_to_toml.py \
  /path/to/reference.z80 -o /tmp/reference.z80.toml
```

Start rtvc with the debugger, load the decoded RAM through
`scripts/rtvc_debug.py`, then assemble and load
[lasersqd_z80_bridge.asm](experiments/z80-bridge/lasersqd_z80_bridge.asm).

The bridge maps the TVC 64K+ memory layout close to the Spectrum snapshot:

   | CPU range | TVC mapping | Spectrum role |
   | --- | --- | --- |
   | `0000-3FFF` | U0 | ROM shim and bridge code |
   | `4000-7FFF` | VID0 | Spectrum screen/RAM segment |
   | `8000-BFFF` | U2 | Spectrum RAM segment |
   | `C000-FFFF` | U3 | Spectrum RAM segment |

## What Worked

- `experiments/z80-bridge/z80_to_toml.py` decodes a compatible `.z80`
  snapshot into loadable 16 KiB RAM
  segments and preserves the saved register/PC metadata.
- `rtvc-tap2toml` decodes `LASERSQD.TAP` into readable TOML with
  hex values, 16 bytes per line, ASCII gutters, decoded BASIC loader text, and
  complete TAP block coverage through `tap_order`.
- `rtvc-dsk put` can insert host files into a formatted DSK, and
  [build.py](build.py) creates the standalone Laser Squad disk image.
- Mapping `VID0` into page 1 makes Spectrum writes at `4000H` visible on the
  TVC display, which is enough for early graphics bring-up.
- A tiny U0 shim can restore the snapshot register state, provide IM 1/NMI
  handlers, and jump into the saved Spectrum execution point.
- The historical snapshot bridge's ROM keyboard-scan stub at `02ABH` returns
  "no key" instead of falling through unmapped Spectrum ROM code. The active
  disk port translates the actual numeric and gameplay callers instead.

## `LS` Block at `7530H`

The first `CODE` block loaded by BASIC is now extracted and disassembled as
[lasersqd_ls_7530.asm](src/lasersqd_ls_7530.asm):

```bash
rtvc-disasm \
  --origin 7530H \
  --title "Laser Squad LS loader block at 7530H" \
  --data-range 753BH-7622H \
  --data-range 763AH-763EH \
  --data-range 76DCH-76E3H \
  --data-range 787DH-7BADH \
  /tmp/lasersqd_ls_7530.bin \
  -o src/lasersqd_ls_7530.asm
```

Initial control flow:

```asm
7530  XOR A
7531  OUT (FEH),A
7533  CALL 785EH
7536  LD A,01H
7538  JP 7623H
```

Current interpretation:

- `785EH` clears the Spectrum display and attributes (`4000H-5AFFH`).
- `753BH-7622H` is intro/title script data containing text such as
  `TARGET GAMES`, `LASER  SQUAD`, and `A TACTICAL WARFARE SIMULATION`.
- `7623H` initializes script-rendering state and calls `76E4H`.
- `763FH` and `769FH` render characters/glyphs into Spectrum bitmap memory and
  update attributes.
- `76E4H` interprets `|`-delimited script streams and control tokens.
- `7874H` waits for a Spectrum key press by polling `IN (FEH)`.
- `787DH-7BADH` is lookup/font data used by the renderer.

This block appears to be the intro/title renderer launched by
`RANDOMIZE USR 30000`, not the later multiload payload loader.

### First TVC graphics overlay

[lasersqd_ls_7530_tvc.asm](src/lasersqd_ls_7530_tvc.asm) is a hardware-specific
overlay for the original `7530H-7BADH` block, not a replacement title screen.
The build script first assembles the pristine Spectrum block, then applies the
overlay and appends the TVC routines at `7BAEH`. The original interpreter,
script, custom font, lookup tables, and self-modifying state remain intact.

The overlay currently:

- runs at `7530H`, matching the original first-stage entry;
- selects TVC `GRAPHICS 4` directly through the port `06H` shadow, selects
  VID0 through port `0CH`, and clears video RAM with `LDIR`;
- temporarily maps `VID0` at `8000H-BFFFH` and restores the previous mapper
  byte when the original interpreter returns;
- patches only the Spectrum-dependent entry, clear, normal-glyph,
  large-glyph, and key-wait routines;
- translates each eight-pixel Spectrum font row into two GRAPHICS 4 bytes,
  retaining the original 256-pixel logical width;
- preserves the original large-font behavior by duplicating each source row;
- uses palette indices 0 and 1 for the original one-bit glyph data, currently
  black and bright green; and
- scans all eleven TVC keyboard rows until a key is held long enough to be
  observed by the polling loop; and
- after the original interpreter completes, holds the finished loading screen
  for approximately two seconds while alternating a bright cyan/red border
  about every 20 PAL raster lines, then restores the black border before
  returning to the loader.

The first end-to-end run displayed the original `TARGET GAMES`, `LASER SQUAD`,
and `A TACTICAL WARFARE SIMULATION` title content in GRAPHICS 4. The narrow original `T` glyph is hard
to read at the current emulator screenshot scale, but its original font bytes
are present unchanged; this is a later display-tuning issue, not grounds for a
replacement font.

The current assembled artifact is generated as
`build/lasersqd_ls_7530_tvc.toml`.

The `7530H` title renderers now use the same canonical shadow policy as the
main block. Original `769FH` normal glyphs and `763FH` vertically doubled
glyphs first update `4000H-57FFH` and their attributes in `5800H-5AFFH`, then
redraw the affected TVC cells from that state. The original `785EH` clear also
clears both the Spectrum shadow and VID0.

The title script uses Spectrum inks 2, 3, 4, 5, 6, and 7 simultaneously.
GRAPHICS 4 provides only three non-black palette entries, so it cannot display
all six original title colors at once. The current transitional palette maps
green, red, and white exactly; with explicit approval, cyan, yellow, and
magenta now fall back to white so no original title glyph becomes invisible.
The shadow retains every original attribute for the later native four-color
conversion.

## Graphics Conversion Policy

The Spectrum bitmap is 256 pixels wide, or 32 bytes per bitmap row. The TVC
display layout is different, and the final port should patch or rewrite the
graphics routines rather than relying on a global CRTC change.

The loader changes only CRTC register 6 from 60 to 48 displayed character rows
before the first title clear. With four rasters per row this gives the
Spectrum-height 192 active lines and limits the displayed VID0 range to
`0000H-2FFFH`. Registers 4, 5, and 9 remain unchanged, so PAL frame timing
remains 314 raster lines; the start address and cursor interrupt position are
also retained. This does not perform graphics conversion: the native TVC
renderers remain responsible for the different pixel layout. Title and game
clears now cover only the displayed 12 KiB and preserve `3000H-3FFFH`.

The first pass uses GRAPHICS 4. Although TVC two-color mode has 512 physical
pixels, both modes need two TVC bytes to represent one 8-pixel Spectrum source
byte at the intended logical width. GRAPHICS 4 therefore keeps the Spectrum's
256-pixel geometry directly and leaves palette indices 2 and 3 available for
later faithful attribute conversion.

Graphics conversion proceeds routine by routine:

- patch Spectrum bitmap and attribute writes to TVC memory deliberately;
- retain the original renderer, script, font, and data wherever they are not
  hardware-dependent;
- document each patched renderer and table; and
- translate the original Spectrum ink/paper and brightness semantics onto the
  four TVC palette entries as the relevant game routines are reached.

### Transitional Spectrum screen shadow

During porting, the game may write a character's bitmap before its color
attribute or write the attribute first. The final TVC pixels cannot be derived
until both values are known, and GRAPHICS 4 VRAM alone does not preserve the
original one-bit Spectrum bitmap after color expansion.

The agreed solution is to keep the original Spectrum screen memory as the
authoritative shadow:

- `4000H-57FFH` retains every original Spectrum bitmap write;
- `5800H-5AFFH` retains every original Spectrum attribute write; and
- TVC video RAM is only a rendered cache derived from those two regions.

A translated bitmap write first updates the shadow byte, then reads the
corresponding shadow attribute and renders that byte into TVC VRAM. A translated
attribute write first updates the shadow attribute, then redraws all eight
bitmap rows of that character cell from the shadow bitmap. Clearing the screen
clears both the Spectrum shadow and TVC VRAM. This makes bitmap-first and
attribute-first code produce the same final display while preserving the
game's original screen state for later redraws.

Every direct screen or attribute writer reached during the port must either use
this path or receive the same narrow translation; TVC VRAM must never become
the only copy of original pixel data. This is a transitional compatibility
strategy. Once the relevant graphics are deliberately converted to native
four-color data, those converted paths no longer require Spectrum attribute
recombination.

The later main-game compatibility renderer selects its GRAPHICS 4 colors from
a table of four-byte palette profiles. Profile 0 is black, bright cyan, yellow,
and red for the scenario menu; profile 1 is black, bright green,
yellow, and red for subsequent setup screens; profile 2 is black, bright
green, bright cyan, and yellow for team/armour setup; profile 3 is black,
grey, bright cyan, and yellow for deployment; profile 4 is black,
bright cyan, yellow, and magenta for hidden movement; profile 5 is black,
yellow, bright green, and bright cyan for tactical maps; and profile 6 is
black, dim white, yellow, and bright cyan for firing. The common clear routine
applies the currently selected profile to ports `60H-63H`, so additional
game-phase palettes can be added without duplicating the hardware writes.

The skipped `B0ADH` control-screen entry selects profile 1 without changing
the visible screen, so the next screen clear applies the normal-game palette.

Each palette profile also has an eight-entry Spectrum-ink-to-slot map. Profile
2 keeps source green, cyan, and yellow distinct and deliberately maps Spectrum
white to the bright-cyan slot. The supplied `lsq-lvlsel.rtvcsnap.zip` trace
showed that pressing `1` reaches the team/armour setup clear through `9D55H`;
that entry now selects profile 2 before the shared clear.

The placement screenshot pairs show a different priority: both teams may be
visible at once, with cyan ink on blue paper for one team's `D` fields and
yellow ink on red paper for the other. Those five colors including black
cannot coexist in GRAPHICS 4. The accepted profile 3 therefore keeps team
identity in cyan and yellow: Spectrum blue/cyan map to bright cyan, red/yellow
map to yellow, and green/white use grey. The existing equal-slot fallback
makes each `D` black on its cyan or yellow field; deployed soldiers keep those
same team colors.

Debugger tracing located the common placement clear at `A370H`; both player
paths call it, so that entry selects profile 3 before the original clear.
After placement, `5E92H` enters `B1F7H`, which constructs the hidden-movement
interstitial. Its clear selects profile 4. When `B1F7H` returns through
`5E95H`, the compatibility hook immediately applies profile 5 and rebuilds the
resident native large-glyph table before tactical drawing begins. Because the
movement screen uses text but no large map tiles, its wrapper temporarily
marks the large table unloaded while applying profile 4. Unit information at
`874DH` is the same kind of interstitial: `875AH` supplies attribute `46H` to
the non-XOR clear, selects the existing setup profile 1, and shares that
table-preservation helper. Its `8875H` exit restores profile 5 before the
original clear and map redraw, reusing the firing-exit restoration. The table
therefore retains its preceding colorization around both screens, and the
profile-5 restore performs a 185-glyph rebuild only when the retained table is
not already tactical.

Visual testing favored the earlier yellow rendering over neutral gray on the
tactical map. Profile 5 therefore maps Spectrum white, yellow, red, and
magenta to its yellow slot, keeps cyan distinct, and maps blue floor grids
onto the existing green slot. The firing profile keeps dim white because its
yellow slot is reserved for trajectory markers.

The firing display begins at `8495H`. Its original call at `8497H` supplies
attribute `45H` to the non-XOR screen-clear entry; the compatibility wrapper
preserves that value while selecting profile 6. The firing exit at `85C3H`
restores profile 5 before the original clear and tactical-map redraw. This
keeps walls neutral in both phases while reserving yellow for trajectory
markers and cyan for the firing crosshair.

The renderer maps both halves of each Spectrum attribute through the active
profile: bitmap bits set to one use the ink slot, while cleared bits use the
paper slot. The supplied team-setup shadow contained `70H` on the selected
soldier name—black ink on bright-yellow paper. Earlier TVC packing masked the
attribute with `07H` and forced every cleared pixel to black, losing that
reverse-video highlight. The native colorizer now reproduces it without adding
a game-specific inverse flag.

The initial two-slot change exposed a second boundary: the selection
highlighter at `6918H` updates a two-row by eight-column attribute region
directly. Its store at `6941H` changed the Spectrum shadow to `70H`, but did
not redraw the already-rendered TVC cell, so the visible selection remained
yellow-on-black. The overlay now replaces the four-byte
`OR 40H`/store/increment sequence at `693FH-6942H` with a native helper. It
preserves the original transformation and register/flag result, writes the
attribute state, recolors the already-rendered native cell by swapping its
palette-slot encoding, and performs the original `HL` increment.

The completed weapon-selection banner uses Spectrum cyan ink on blue paper.
Profile 2 maps both source colors to its bright-cyan slot, initially producing
cyan-on-cyan. The attribute mapper now detects when ink and a non-black paper
collapse onto the same TVC slot and changes only the ink fallback to black.
This produces high-contrast black-on-cyan for the banner without changing
ordinary cyan weapon graphics drawn on black.

Previously ink 4 fell through to palette index 0, making text such as
`(PRESS 1 OR 2)` disappear against the black background. Colors absent from a
profile's four-entry palette use deliberate visible fallbacks rather than
black.

The previous compatibility renderer computed the selected ink/paper prefix once
per character cell and expands each source nibble through a page-aligned
256-byte table at `2600H`. This replaces the former nested nibble and
palette-slot calls without changing the shadow-screen, inverse-paper, palette,
or mapped-color collision rules. In `rtvc`, a representative
`TVC_REDRAW_SHADOW_CELL` call from `lsql-fire.rtvcsnap.zip` fell from 5,926 to
2,414 Z80 cycles, a 2.46-times speedup. The build validates all 256 table
entries against the GRAPHICS 4 split-plane encoding.

Adding that table grew the loader's embedded support source across its runtime
destination: source `1AB2H-21B1H` and destination `2000H-26FFH`. The original
forward `LDIR` therefore copied correctly only until its destination caught
its source, then replicated already-overwritten bytes into the later drawing
support. This explains why the separately loaded title screen remained good
while subsequent screens were corrupt. That earlier layout used `LDDR` to
protect the overlapping copy. The current layout places support source and
destination together at `21BCH`, so its `LDIR` is an in-place copy; the build
checks the direction again if the ranges move apart and overlap later.

### Native main-game graphics

[graphics.py](graphics.py) now performs the Spectrum-to-TVC conversion during
the build. Every Spectrum bitmap byte becomes two GRAPHICS 4 bytes whose set
pixels select palette slot 3 and whose clear pixels select slot 0. Runtime
colorization remaps those two logical slots to the ink and paper chosen by the
active palette profile; the assets therefore remain reusable across menus,
placement, and gameplay palettes.

The converted memory layout on a 64K TVC is:

| Range | Size | Use |
| --- | ---: | --- |
| `1BB3-21B2H` | `0600H` | Loader-resident slot-3 native font codes `20H-7FH` |
| `21BC-2851H` | `0696H` | TVC runtime support and writable state (limit `287FH`) |
| `2880H-3EBFH` | `1640H` | Tiles 0-88 (CPC-derived since 2026-10-16) |
| `4000H-57FFH` | `1800H` | Tiles 89-170, palette, and three lookup pages |
| `5800H-5AFFH` | `0300H` | Spectrum attribute state retained for game logic |
| `5B00H-FFFFH` | — | Original game workspace/code and scenario payload |

The undisplayed tail of VID0 holds cold mapped-only code: 232 bytes at
`3C00H-3CE7H` (CPU `BC00H`) for raw-glyph conversion and the palette rebuild,
installed before the first VT-DOS operation. The page at `3000H` (CPU `B000H`)
holds the converter's 31-entry nibble table, rebuilt on demand. Hot drawing
code runs from U0 instead, because rtvc charges VID0 wait states on every
opcode fetch. The `B239H` ink/paper pairs are U2 data, so the text renderers
read them before mapping VID0.

`SP=4000H` grows downward with `140H` (320 bytes) clear between the stack top
and the low native table. The high table deliberately occupies the retired
Spectrum bitmap-shadow range. No VID1 or VID2 storage is required: page 2 is
mapped to VID0 only for the actual screen writes.

The printable slot-3 main font is embedded in `LOADER.CAS`. Each unchanged scenario payload has one generated
`G64`/`G65`/`G66`/`G68` companion containing 185 neutral native entries in the
order of the scenario's `E79FH` descriptor table, not source-glyph order. This
retains the same 11,840-byte allocation while allowing one source glyph to have
different fixed descriptor attributes. The loader reads each companion as one
file with two block reads into the non-contiguous ranges above.

After a scenario load, a hidden-VID0 routine rebuilds those entries from the
pristine `E79FH` descriptors and `E8DFH` Spectrum source into final TVC
ink/paper bytes. Palette changes rebuild the table once; repeated screen clears
with the same palette skip the work. The original `B139H` font tail remains a
64-entry ink/paper colorization table for text and other dynamic drawing.

Code running from the VID0 tail must jump back to U0 before `OUT (02H)`
restores U2, so the return is fetched from resident support rather than from
game RAM at the same address. The normal and double-height text renderers
color the slot-3 native font directly, while the large renderer consumes
scanline-ordered native tiles. The original firing code still calls its common
pixel plotter; the patched body at `844CH` performs native set, clear, and XOR
operations and preserves the collision result at `5DA5H`. Attribute-only
selection changes recolor the existing native cell rather than reconstructing
a Spectrum bitmap. Current cycle counts are in the drawing speed pass section
below.

The original `612AH` routine draws an entire 11-by-11 map. Its code is in U1
and its map and descriptor data are in U3, so the port caches only the
U2-resident descriptor pointer before mapping VID0. With the normal `E79FH`
table, the mapped loop now indexes final-color native entries directly and
leaves VID0 mapped across all 121 tiles. Temporary descriptor tables such as
`E65FH`, plus direct `60AFH` glyph callers, convert one original glyph through
the 64-byte scratch area at `3EC0H` to preserve their original semantics.

A controlled `E79FH` draw from `lsql-fire.rtvcsnap.zip` took 269,472
cycles before the drawing speed pass, down from 380,671 for the four-quadrant descriptor-native path and
645,618 for the earlier batched mask/recolor path. Each 16-by-16 tile is stored
as sixteen contiguous four-byte scanlines, and one unrolled writer copies its
64 bytes while advancing by the 64-byte TVC raster stride. The change saves
111,199 cycles (29.2%) over the previous native path and 376,146 cycles (58.3%)
over mask/recolor. The complete map takes 4.31 TVC frames, or 86.2 ms.

The runtime palette rebuild transposes the original four 8-by-8 Spectrum
quadrants into that scanline layout and took 1,295,276 cycles in the same
injected test (1.16M T in the draw-timing probe after the speed pass); it is skipped when a clear reapplies an unchanged palette. A
model comparison of all 11,840 resident bytes against the live descriptor
attributes, source glyphs, collision fallback, and profile-3 color map matched
exactly. The raw-glyph fallback also matched all 64 expected screen bytes and
restored mapper shadow `0003H` to `B0H`.

Text colors each font byte inline as `(mask AND delta) XOR paper`, so black,
inverse, and non-black paper cost the same. Large map tiles no longer recolor
per byte: their descriptor
attribute is resolved at scenario/palette transition time. This requires no
second 11,840-byte table and uses no VID1/VID2 memory on the 64K target. The
separately loaded, one-time title screen still uses its transitional
compatibility shadow.

### Drawing speed pass

The [draw-timing experiment](experiments/draw-timing/) times each drawing
routine from `lsql-fire.rtvcsnap.zip`, once with the pristine `LSCODE` and once
with the current build, and dumps VID0, the attributes, `5DA5H`, and
`5D00H-5D01H` for byte comparison. The Spectrum column is the original code
on the TVC CPU without contention, converted at 3.5 MHz; the TVC column
includes video waits at 3.125 MHz. Every row below produced output
byte-identical to the build before this pass.

| Path | Spectrum | TVC before | TVC now |
| --- | ---: | ---: | ---: |
| `602CH` clear | 41.5 ms | 112.6 ms | 33.9 ms |
| `612AH` 121-tile map | 71.9 ms | 105.9 ms | 88.6 ms |
| `6181H` map (also `646CH`, `64B0H`) | 72.4 ms | 454.9 ms | 96.5 ms |
| `616EH` one tile | 1,963 T | 11,618 T | 2,362 T |
| `60AFH` raw glyph | 1,850 T | 11,504 T | 9,474 T |
| `6072H` text, black / inverse paper | 652 T | 1,395 / 2,593 T | 1,395 T |
| `64F7H` double-height text | 945 T | 5,851 T | 2,150 T |
| `844CH` plot set / clear / XOR | 298 / 272 / 279 T | ~1,630 T | 556 / 504 / 530 T |
| `8495H` firing view | 960 ms | 3,606 ms | 1,372 ms |
| `85C3H` firing exit | 141 ms | 281 ms | 177 ms |
| Palette rebuild, 185 tiles | — | 1.75M T | 1.16M T |

The changes:

- The firing clear shares the unit-information temporary-screen guard, so
  entering and leaving the firing view no longer rebuild the tile cache.
- `616EH` (single tiles, the `6181H`/`646CH`/`64B0H` scroll redraws, and the
  cursor restore) enters the same descriptor lookup as `612AH`, so `E79FH`
  tiles come from the precolored cache.
- The lookup, attribute writes, and a 21-byte looped scanline copier run from
  U0. The copier ends on the `LDI` count, which is faster than the former
  unrolled copier because that one paid VID0 fetch waits.
- `602CH` fills VID0 with `PUSH` while interrupts are disabled, and the
  `B239H` table is rebuilt only when the palette id changes.
- The plotter is a single U0 routine using the cell's `B239H` delta/paper pair
  and an `88H >> (X AND 3)` plane mask, with no per-pixel palette lookups.
- Text renderers share `TVC_TEXT_CELL` (attribute store, `B239H` pair, VID0
  address, mapping) and color each byte inline. `6072H` now returns
  `A=(5D00H)` and `B=0` and preserves C, HL, and DE as the original does;
  `64F7H` preserves all registers. The offline slot-1/slot-2 font variants and
  their direct copier were removed, which shrank `LOADER.CAS` from 7,793 to
  4,047 bytes.
- Raw-glyph conversion uses the `B000H` nibble table. The table is rebuilt
  only when the ink/paper pair changes, and each Spectrum byte becomes two
  table reads.

The plotter now follows the original for every mode value: 1 clears, 2
inverts, and any other value sets and stores the collision mask. The previous
native plotter treated mode 3 as invert, but the game writes only modes 0-2 to
`5DA6H`. A seeded 600-case differential sweep against the previous build
(palettes 1, 2, 3, 5, and 6; 20 attributes; random coordinates and old bytes)
matched the VRAM byte, `5DA5H`, and mapper shadow in all 430 mode 0-2 cases.

A memo of the last converted raw glyph was rejected because the writers of the
`E8DFH` glyph data have not been audited, so a glyph/attribute/palette key
could serve stale pixels. The remaining firing-view gap is the per-pixel cost
of the original plot loop: about 3,600 plots at roughly 260 T extra each,
including the VID0 map and restore around every pixel.

### CPC map graphics and palette (2026-10-16)

With explicit approval, the map tiles, unit sprites, object icons, and colors
now come from the Amstrad CPC release (both sides of the CPCRulez
`Laser_Squad__ENGLISH.zip`, identified in [port.toml](port.toml)). The Spectrum program, map data, descriptor tables,
11-by-11 window, and text font are unchanged. This supersedes the phase
palette profiles and the runtime descriptor recoloring described above for
the map tiles; the earlier text remains as history.

CPC findings used by the build, all read from the tape rather than a
snapshot:

- Scenario blocks are turbo blocks with a flag, the data, and an XOR
  checksum. The loader fills memory downward, so the data is stored reversed;
  every scenario loads at `6369H`. Side A has `64H` and `65H`; Side B has
  `66H`, `68H`, and `69H`.
- The game runs in mode 1. Its byte layout is the TVC GRAPHICS 4 layout
  (pixel n = bit 7-n plus bit 3-n as the high bit), so CPC tile bytes are used
  unchanged.
- `953FH` holds 171 tiles of sixteen 4-byte scanlines, ending at `BFFEH`.
  Tile 0 is never drawn as a tile (its bytes overlap the next table).
- `949FH` holds one CPC tile number per `E79FH` descriptor (185 bytes) and
  `93FFH` one per `E65FH` descriptor (160 bytes). Most numbers equal the
  Spectrum glyph numbers, but some differ by attribute (red and magenta team
  `D` squares are separate CPC tiles) and scenario 2 renumbers many tiles.
- `644EH` holds the Gate Array colors of pens 1-3; pen 0 is black. Scenario 1:
  pink, pastel magenta, bright white. Scenario 2: pastel blue, cyan, bright
  white. Scenario 3: orange, bright red, bright yellow. `68H`: orange, yellow
  (half level), bright yellow. `69H`: pastel magenta, pastel blue, bright
  white.
- The CPC draws straight to the visible `C000H` screen (no double buffer). A
  deployment scroll finishes in under 0.1 s.

Each `Gxx.CAS` keeps its 11,840-byte, two-range size. `2880H` holds tiles
0-88, and `4000H` holds tiles 89-170 followed by the scenario palette at
`5480H` and three page-aligned lookups: `5500H` (`E79FH` descriptor to tile),
`5600H` (`E65FH` descriptor to tile), and `5700H` (Spectrum glyph to tile).
[cpc_graphics.py](cpc_graphics.py) builds them. The glyph map prefers the tile
that the CPC columns pair with each glyph and otherwise the closest lit-pixel
shape within 16 pixels; a value of `FFH` falls back to the raw Spectrum
converter. An `E65FH` entry whose static tile equals its glyph's mapped tile is
stored as `FEH`, so the live glyph decides. This follows `6D10H`, which
rewrites unit glyphs at `E660H+2n` as soldiers turn. Scenario 2's two `E79FH`
entries that name tile 171 (inside CPC screen memory) also use `FEH`.

Live unit glyphs come from `6D10H`: `(B71EH)[8 * (B71CH)[kind + weapon] +
facing]`, with both tables in the scenario block. The CPC block holds the same
table with CPC tile numbers (scenario 2 at `708BH`, equal except glyph 180 →
tile 150). The glyph map takes those tile numbers first, row by row. Many
weapon rows never appear in the descriptor columns, and shape matching sent
them to another weapon's sprite or to the white raw converter. Examples are
scenario 3's dagger and heavy-weapon rows, and scenario 2's dagger facing down
(glyph 118). Some CPC rows name tiles that are not soldiers: scenario 2's
dagger rows (118-122, 150-154) are explosions and doors, and `68H`'s row 1
(155-162) is circles and a door. A row whose mean lit-pixel distance exceeds
48 is rejected, because real sprite rows stay under 35 and those rows exceed
60. Unit glyphs without a CPC sprite take the closest CPC soldier at any
distance, so in scenario 2 a dagger holder uses the nearest other
weapon's soldier sprite rather than drawing white (the user's choice over
team-coloured Spectrum dagger sprites).

Doors use a 12-byte record per map value below `6EH` at `(B726H)` (`67F7H`).
Byte 8 is the door type (1 closed, 2 open, 3 locked) and byte 9 the value
that OPEN/CLOSE writes to the map cell (`79F7H`, `7A19H`). In scenario 1 the
sliding door is 44 closed and 95 open. The other double door is 104 closed and
106 open, with 43 as its locked state. The CPC column draws 95 and 106 as tile
104 and closed 104 as tile 43, but has 0 for 44. Closing that door therefore
left an empty cell. A door state with a zero column now takes the tile of a
same-type state whose toggle target draws the same CPC tile, so 44 uses tile
43. No other scenario has such a state. The CPC rewrites its `93FFH` column at
run time (its `6D10H` stores the tile there), so its zeros do not show what
the CPC itself draws.

The CPC's door records (`77F1H` in its scenario 1 block) match the Spectrum
ones byte for byte, so the CPC also closes 95 to 44, and its `93FFH` column
is rewritten only for units. The original CPC release has the same bug: the
user confirmed that the closed sliding door is invisible on the CPC too. The
port shows it as on the Spectrum.

Other zero column entries were checked for reachability: initial map, door
toggles (`+9`), unlocking (`+0BH`, type 3) and destruction (`8030H`: damage at
least `+3` turns the cell into `+4`, chained by `9868H`). Every other
reachable `E65FH` zero is scenario 3's value 0, which is black on black on the
Spectrum too. The rest are unreachable. The reachable `E79FH` zeros (scenario 1:
46, 95, 106; scenario 2: 35; scenario 3: 0) are 4-24 pixel marks or black.
The CPC leaves them blank on purpose and never rewrites `949FH` (it only loads
it as the table pointer), so the port matches the CPC there.

`TVC_DRAW_LARGE_LOOKUP_MAPPED` now selects the `5500H` or `5600H` column for
the two scenario tables and the glyph page for any other table, then copies
the pre-coloured tile. `60AFH` callers go through the same glyph page. The
runtime table rebuild, its hidden VID0 routine, and the per-profile palettes
are gone. `TVC_APPLY_PALETTE` writes one palette whose pens 1-3 are replaced
after each `Gxx` load. CPC colors map to TVC colors through
`CPC_TO_TVC_COLOR`: pink becomes bright red and pastel magenta bright magenta
(the user's choice), pastel blue becomes bright blue, and cyan becomes dim
cyan. Other colors take, per scenario, the set of distinct unused TVC colors
with the smallest plain RGB distance, giving scenario 3 dim yellow, bright
red, and bright yellow and `68H` bright red, dim yellow, and bright yellow. Spectrum inks map to slots as the CPC colors the same screens: blue,
green, and cyan to pen 2, red and magenta to pen 1, yellow and white to pen 3.
This also turns the `70H` selection bar white, as on the CPC.

All four Gxx files now come from the CPC tapes. The fixed-palette Spectrum
fallback in `cpc_graphics.py` remains for any scenario block missing from them.

`SAVE.CAS` header byte 14 now records the scenario ID. Loading a save reloads
that scenario's `Gxx` file and palette; an older save without an ID keeps the
resident tiles.

Draw-timing probe after the change (same snapshot and method as the speed pass
above):

| Path | Before | Now |
| --- | ---: | ---: |
| `6181H` map through `E65FH` (deployment) | raw per tile, about 1.2 s in play | 100.6 ms |
| `612AH` 121-tile map | 88.6 ms | 90.1 ms |
| `616EH` one tile | 2,362 T | 2,399 T |
| `60AFH` raw glyph | 9,474 T | 2,207 T |
| Scenario table setup | 1.16M T rebuild | 40k T copy |
| `8495H` firing view | 1,372 ms | 1,372 ms |

The remaining slow path is the firing view's per-pixel plotting, not tile
drawing.

### TVC interrupt stack isolation

The Spectrum program originally starts with `SP=5E39H`, immediately above its
`5B00H-5E25H` workspace. That is sufficient for the short Spectrum IM 1 path,
but the inherited TVC firmware interrupt handler saves more state and follows
deeper call chains. With the game stack in its original location, observed
interrupts descended to approximately `5DE7H` and overwrote live game state.
For example, corruption of the coordinate word at `5DEBH` eventually made the
large-character renderer treat `44H,F8H` as a screen row and column. Its shadow
write then landed in `2000H-2FFFH` and modified the renderer itself, producing
timing-dependent garbage on the store screen. The interrupt mapper was restored
correctly; the failure was stack overlap.

The TVC entry now starts the stack at `4000H`, growing downward in U0, and the
original post-multiload `LD SP,5E39H` at `B1E8H` is patched to the same value.
The second assignment is essential: without it, loading the selected scenario
silently restored the unsafe Spectrum stack even though the TVC entry had used
U0. U0 stays mapped in page 0 in both the game mapping and the firmware
interrupt mapping, and the stack remains clear of the support image and its
`3000H-302DH` scratch area. Replays of the pre-store snapshot with the active
stack relocated there ran one million instructions and produced a coherent
store screen without the self-corruption.

Play now leaves interrupts disabled. A VT-DOS return enables them, and the
firmware handler at `0038H` selects SYS (`70H`) or the disk ROM (`F0H`) in
page 3 for the duration of the service. With that handler running, the
VT-DOS command line accepted `DIR` and returned to the interrupted game.
`TVC_END_DOS` disables interrupts and restores `B0H` before control returns
to the scenario.

## Beeper Audio

Laser Squad has no ROM `BEEPER` calls and no speaker writes outside `LSCODE`.
A byte scan of every loaded TAP block for `OUT (FEH),A` and `OUT (C),r` found
three sound routines. `79D1H` is data, `5E37H` is in the replaced original
entry, and `B1A5H` is in the retired tape loader.

| Routine | Original speaker writes | Translation |
| --- | --- | --- |
| `B5BEH` effect player; `B5D5H` replays live state | `B5F8H` toggles bit 4 of state byte `B5BDH` | `B5BDH` now holds the TVC port `06H` level: seeded `81H`, toggled with `XOR 3CH`, written to `06H`. Same bytes and T-states. |
| `8F2CH` projectile chirp (per trajectory step from `89B1H`/`8A20H`) | `8F49H` on, `8F53H` off, `8F60H` `R AND 10H` | On `BDH` and off `81H` to port `06H`; the random write calls `TVC_RANDOM_BEEP`. `5D7BH`/`5D7CH` logic unchanged. |
| `9475H` explosion particles | `94E4H` `R AND 10H` | `94E0H` (the `L9517H` jump target) calls `TVC_RANDOM_BEEP`. |

The 13 ten-byte effect records at `B531H` are outer count, inner count, then
four `(delta, period)` pairs. The disassembly's `B581H` "routine" is the tail
of that table. `TVC_RANDOM_BEEP` occupies the 13 zero bytes at `B614H-B620H`.
No code references them: the expansion scenarios' only `C3 1B B6` lies in the
`E8DFH` glyph data.

With port `05H` bit 4 clear, port `06H` bits 2-5 are a direct DAC. Port `06H`
also carries the video mode and bit 7, so the speaker levels reproduce the
firmware mirror at `0B13H` (`81H` in play): `81H` is amplitude 0 and `BDH` is
amplitude 15. BASIC leaves the port `05H` mirror at `0B12H` as `1FH`, with
bit 4 routing the stopped oscillator into the amplitude, which would silence
DAC writes. The first-stage TVC entry therefore clears bit 4 once and updates
the mirror. A real-disk boot showed `0FH` after the `LS2` load and after the
scenario 1 multi-load.

Timing is a plain translation, as approved. The effect player keeps its
original T-states. The chirp's half-cycles grow by 3 T (high), 36-38 T (low),
and 18 T (after the random write). All routines run at the TVC's 3.125 MHz, so
sounds are about 10.7% lower (roughly two semitones) and 12% longer than on a
3.5 MHz Spectrum.

## Remaining Coverage and Fidelity Work

These are not known blockers for the confirmed playable path. They record
branches or fidelity work that have not been exhaustively validated:

- Play each expansion beyond deployment. All ten load as built (byte-exact
  apart from the `FAN_SPAWN_FIXES`, `COMPUTER_LOOP_FIX`, `fix_stacked_units`, `fix_first_waypoint` and step-pointer bytes) and reach the player prompt,
  and four were driven to a drawn deployment map; none has been played
  through a turn or to victory.
- Decide whether to support fan scenarios 8-14, which need their modified
  Russian engine (see Expansion scenarios).
- TODO: draw CPC-style tiles for the glyphs that `derive_cpc_scenario`
  converts from the Spectrum: 69 in The Stardrive, 61 in Laser Platoon, 15 in
  Dead City, 12 in The Melter Squad, 6 each in The Assassins 2 and Hostile
  Takeover, and 2 each in Saboteurs and Return to the Moonbase. Unmatched unit
  sprites (all of Laser Platoon's, 48 of The Stardrive's 72 table entries) are
  also still Spectrum-coloured. They would be added as overrides keyed by the
  Spectrum bitmap.
- Port `B15CH` verify mode 2 used by saved-game handling.
- Check on real hardware or WinTVC that the drive LED goes off after
  each load and save (rtvc does not model it).
- Investigate TVC cassette copy-protection behavior: a normal `SAVE` program
  file has a 16-byte internal header, but multiload machine-code blocks may use
  lower-level ROM cassette block reads or non-standard block metadata.
- Convert the original title attribute writes, currently rendered with fixed
  palette indices 0 and 1, to their faithful TVC GRAPHICS 4 colors.
- Treat the older snapshot bridge and its `02ABH` no-key ROM stub as a
  historical inspection experiment; the active disk port translates the real
  numeric and gameplay input paths.
- Continue translating later direct Spectrum bitmap and attribute writes into
  the established TVC GRAPHICS 4 layout.
- Add an automated in-game firing scenario for the projectile chirp and
  explosion noise; audio is verified by the routine-level probe and
  interactive play.
- Continue auditing less-used interrupt-sensitive branches even though the
  firmware stack is now isolated from the Spectrum workspace.

### Aiming pixel coordinate correction

The original `844CH` plotter reads `5DA3H` as Y and `5DA4H` as X,
then adds the `0808H` screen inset. The native replacement had reversed
these axes, so aiming P/O moved vertically and Q/A horizontally. It now
retains the original coordinate contract, including the X-based collision
mask. The native mask loop performs X modulo 4 plus one rotations; its
seed is now `11H`, producing `88H,44H,22H,11H` in left-to-right order.
The previous `88H` seed shifted each pixel one place and wrapped within
each byte. These four opcode-byte changes preserve all routine addresses.

The supplied `rtvc/snapshots/lsqd-aim.rtvcsnap.zip` was used for 21
controlled calls of the rebuilt resident plotter: X=24..35 at Y=43 and
Y=40..48 at X=31. Every resulting coordinate, native address, native plane
mask, and Spectrum collision mask matched its independent expected value.
This checks the translated plotter; full interactive key replay remains a
manual regression check.

### Aiming and shooting collision audit

The common plotter is part of hit detection, not just presentation:

- `8B7AH` draws the aiming cross from the original 21 coordinate pairs at
  `8B50H`, in XOR mode. It does not change `5DA5H`.
- `8974H` adds the new projectile position to the trail ring, plots it in
  set mode, then clears the oldest position. The clear must retain the new
  position's collision result.
- `89B1H` advances the original trajectory and tests `5DA5H` after `8974H`;
  a nonzero value terminates the trajectory through `8A20H`.
- `90E4H` reads that same result after the trajectory returns. Zero returns
  without hit handling; nonzero proceeds to the original weapon-dependent
  impact code, including terrain and unit handling (`9175H`).

For mode 0 the original collision value is the selected Spectrum bit mask
AND the pre-write bitmap byte. The native plotter reconstructs that logical
bit by comparing the existing pixel slot with the cell's mapped ink, then
returns the original `80H >> (X & 7)` mask or zero in `5DA5H`. The write
helper leaves B intact until that result is stored. Modes 1 and 2 retain
`5DA5H`; no audited direct caller consumes the plotter's A/flags, native HL,
or clobbered DE/C as a collision result. The native byte in A is not a
byte-for-byte Spectrum register return, but these callers do not need it.

Controlled execution in the supplied aiming snapshot passed 384 combinations
of eight representative attributes, eight pixel offsets, empty/occupied
pixels, and set/clear/XOR modes. Checks covered the output byte, unchanged
neighbour pixels, collision byte, and restored `B0H` mapping. Attributes
included inverse `70H` and mapped-color collision fallback `4DH`.
The original `8974H` routine passed both empty and occupied new-pixel cases
with an occupied old trail pixel: erasing the old pixel retained the correct
new collision. The original `8B7AH` output matched its 21 coordinate pairs
on a mixed background; a second call restored all 12,288 visible video bytes
and left the collision byte untouched.

**Superseded 2026-10-16:** the plotter now treats any non-paper pixel as a
set Spectrum bit, and XOR mode toggles the pixel by `ink XOR paper` instead of
choosing between ink and paper. In play, bullets passed through walls and the
aiming cross erased wall pixels. A wall pixel keeps the color it was drawn in,
but its 8-by-8 cell can later take another attribute (an object blob or
marker in the same cell). The old "shows the cell's ink" test then missed the
wall, and the old XOR turned it into ink and then into paper. The new rule
matches the Spectrum, where a set bit stays set whatever the attribute: a
second XOR restores any color. Set mode still writes the cell's ink and clear
mode writes paper. [plot_attribute_check.py](experiments/draw-timing/plot_attribute_check.py)
checks 32 pixel and attribute combinations: collision after an attribute
change, exact restoration after two XORs, and no collision on cleared pixels.
Fire mode staying open after a hit is original behavior: it ends only with
END FIRE.

The live `E65FH` descriptor attributes in this snapshot were
`04,05,06,07,41,42,43,44,45,46,47,4D,56`. All retain distinguishable ink and
paper under the tactical palette and its equal-slot fallback. This matters
because native-only collision recovery relies on that distinction. This
audit validates the drawing/collision boundary and projectile-trail caller;
it is not an exhaustive playthrough of every weapon, scenario, or damage
branch. No further functional change was required by these checks.

### CPC loading screen (2026-10-17)

With explicit approval, LS1 shows the Amstrad CPC loading picture instead of
running the original `7623H` title script, which stays in the block unused.
The picture is Side A's 16 KiB flag-`FFH` block (stored reversed, mode 0,
160 x 200); its pens are the 16 firmware colours after the 27-byte
firmware-to-hardware table in the flag-`16H` loader block.
`cpc_graphics.cpc_loading_screen` maps them to TVC colours by eye (pastel
yellow and bright yellow both become bright yellow, pink bright magenta).

The TVC shows it in 16-colour mode with CRTC `R1=80` (all 160 pixels) and
`R2=83`: 80 displayed characters, a 3-character front porch, the 8-character
shaped sync, and 9 characters of back porch, which is close to PAL's 12 us
blanking. `R6` stays 48, so the picture fills VID0 `0000H-3BFFH` and leaves
the hidden code at `3C00H`; source lines 0-2 (top of the moon) and 195-199
(ground) are dropped. With 80-byte lines each byte's address is computed from
the VRAM wiring (`MA0-5`, `RA0-1`, `MA6-11`). rtvc's 76-character aperture
crops two characters at each edge; a real TV's overscan may crop more.

The picture is appended to LS1 at `7F00H-BAFFH` and copied through a U1
buffer at `5B00H`, alternating page 2 between U2 and VID0. It stays up while
LSCODE loads; the support-image routine `TVC_END_LOADING_SCREEN` then blanks
the paper and restores `R1=64`, `R2=75`, and GRAPHICS 4 before `5E28H`.

The CPC picture says "Game idea by Target Games" and has Blade's logo, but does
not name Julian Gollop. With the user's wording (2026-12-25) `LOADING_CREDIT`
in `cpc_graphics.py` adds "DESIGNED AND PROGRAMMED BY JULIAN GOLLOP", "(C) 1988
TARGET GAMES", and "PUBLISHED BY BLADE SOFTWARE" in black on the empty ground.
No gap is wide enough for the full lines, so they form three blocks between the
soldiers' feet. The capitals are modelled on the picture's own 3 x 4 letters.
The build fails if a letter would cover anything but the ground colours.

### Expansion scenarios (2026-10-17)

On the Spectrum, menu option 5 asked the tape for the next block with flag
`68H`. `LASERSQD.TAP` holds four of them in a row (blocks 9-12: Cyber Hordes,
Paradise Valley, Stardrive, Laser Platoon), so the player chose by tape
position. They were identified against the Laser Squad Plus tapes and the
k1.spdns.de snapshots. Blocks 9 and 10 differ from the Plus tapes' `68H` and
`69H` in only 145 and 277 bytes, and the Stardrive and Laser Platoon snapshots
equal blocks 11 and 12 exactly.

The same archive holds 13 fan scenarios as `.z80` snapshots taken at the
menu right after a scenario block loaded. In every snapshot that can be
checked against a tape, `B621H-FFFFH` equals the block, so it is used as the
original payload. The engines in the snapshots were compared with `LSCODE`,
ignoring runtime workspace (`5E28H-5E3FH`, `B0C7H`, `B5B3H-B5BCH`, and
several game tables that also differ in official-scenario snapshots):

| Snapshots | Engine differences | Decision |
| --- | --- | --- |
| 18-20 | none | included |
| 15-16 Dead City, Saboteurs | menu text `B050H-B066H` and tape loader `B166H-B213H` | included |
| 17 The Melter Squad | 128K AY music: `OUT (FEH)` → `OUT (FBH)`, `B5BEH` pages in a player, shortened beeper loops at `6904H`, `6FD5H`, `7549H` | included; the TVC keeps the original beeper effects and has no music |
| 8-14 Mafia ... Biowar | Russian TR-DOS edition: gameplay changes at `6646H`, `665AH`, `6775H` (`AC06H`→`AC0AH`), `6D1EH` (`IX+17H`→`IX+23H`), `706AH`, `7646H`, `7EF2H`, `7F76H`, `9696H`, `9BD0H`, `A538H`; new code at `B614H`; rewritten loader and menu | excluded by user decision; would need a second engine build |

`EXP.CAS` replaces the tape search. `TVC_MULTILOAD` reads it with the new
`TVC_LOAD_PAYLOAD` entry and `HL=0000H`, which stops after the `B621H-BFFFH`
half. That leaves the U3 half and the `2880H` tile staging area untouched.
The chosen scenario's payload overwrites the overlay right after it returns.
The overlay clears the screen with `602CH` and prints its own message
through `6557H`, using `675EH`'s double-height settings. The message uses
`F5H` (row, column), `F6H` (attribute pair), and the `FBH`/`FCH` literal-text
codes, with message `6CH`'s attributes. It waits with `6A6DH`, scans
`TVC_KEY_SCAN` for keys 1-9 and 0 (the `A2B3H` table extended), clicks
through `B5BEH`, and returns `68H` plus the key index. X (TVC row 6, column
2) returns `00H`, which `TVC_MULTILOAD` reports as a failed load. `B1C3H`
then redraws the scenario menu exactly as after a tape error, and the
prompt line shows `X: BACK`. The paper shows rows
1-23 only. Ten double-height lines fill rows 4-23, so the overlay leaves out
message `53H`'s LASER SQUAD heading, which would have pushed the last two
lines off the screen.

Laser Platoon's `E79FH` descriptors 176, 177, 180, and 181 are `FFH/FFH`,
past the 185-glyph source table. They map to the blank tile.

The fallback first left every `E65FH` entry live (`FEH` with a raw glyph map).
During play, `8EF4H`, `90E4H`, `9A9CH`, and others point `B716H` at `E65FH`
before a full `612AH` redraw. Every cell then went through the raw
converter, so scrolling in the expansions was slow. Only the unit entries
change: `6D10H` stores into `E660H+2*(5D26H)`, and `A2B3H` numbers the units
from `8CH` (`5D26H`) for 20 slots. The fallback now pre-colours every other
`E65FH` entry and keeps `8CH-9FH` live. This fits the 171-tile table for
every scenario (at most 148 tiles). An `E65FH` `612AH` redraw in the Stardrive
fell from 1,029,396 to 286,036 cycles (16.5 to 4.6 frames), the same as an
`E79FH` redraw. That measurement predates the borrowed CPC tiles below, which
also leave only the unit entries live.

Paradise Valley uses CPC block `69H`. No CPC dump of Expansion Kit 2 exists
(cpcrulez lists only Kit 1), and the fan scenarios never had a CPC release.

The scenario list made the 360K disk too small: each scenario needs about
31 KB, so the image is now 720K (`rtvc-dsk new720`).

#### Borrowed CPC tiles for scenarios without CPC media (2026-10-17)

The user approved giving `6AH-71H` CPC graphics. Glyph bitmaps were compared
with the five CPC-backed scenarios. Assassins 2 and Hostile Takeover use 138
of 138 glyphs from The Assassins, and Saboteurs and Return to the Moonbase use
101 of 101 from Moonbase Assault. Dead City has 130 of 139 and The Melter
Squad 124 of 132 from The Assassins. The Stardrive (21 of 87) and Laser
Platoon (35 of 87) have mostly new art.

`cpc_graphics.derive_cpc_scenario` picks the donor that shares the most
bitmaps and builds a CPC-style scenario block from it:

- The donor's tiles, palette, and block layout are kept.
- Each descriptor whose bitmap a donor descriptor draws takes that CPC tile
  (same Spectrum attribute first, then the donor's most common tile for the
  bitmap).
- Unit table glyphs take the donor's CPC soldier from validated unit rows.
- Every other glyph is converted from the Spectrum bitmap with the fixed
  `INK_SLOTS` colours, which the runtime converter and text also use with the
  donor palette. It goes into a tile slot the scenario does not reference,
  its own glyph number when free.

`cpc_tile_set` then processes the block like a real CPC one, with two
differences. The descriptor-numbering check is skipped. Unit sprites
without a CPC match, and the unit entries `8CH-9FH`, stay on the raw
converter, so they keep their team attribute exactly rather than borrowing
the closest CPC soldier. No non-unit descriptor uses the raw path.

| ID | Donor | Converted tiles | Unit table entries with a CPC soldier |
| --- | --- | ---: | --- |
| `6AH` The Stardrive | `68H` | 69 | 24 of 72 |
| `6BH` Laser Platoon | `64H` | 61 | 0 of 72 |
| `6CH` Dead City | `64H` | 15 | 32 of 32 |
| `6DH` Saboteurs | `65H` | 2 | 102 of 112 |
| `6EH` The Melter Squad | `64H` | 12 | 174 of 2048 |
| `6FH` The Assassins 2 | `64H` | 6 | 32 of 32 |
| `70H` Hostile Takeover | `64H` | 6 | 32 of 32 |
| `71H` Return to the Moonbase | `65H` | 2 | 102 of 112 |

The Melter Squad's 2048-entry unit table comes from a large row index in
its `B71CH` rows; only the reachable rows matter at run time. `verify.py`
checks that every descriptor of a derived Gxx draws either a donor CPC tile or
its exact Spectrum conversion.

#### Water Dweller and death frames in Paradise Valley (2026-12-14)

A tester of the November 5 build reported two Paradise Valley faults: a
dying soldier's body flashed white, and the Water Dweller's sprite switched
between the white creature, a blue dot, and a magenta diagonal soldier as it
turned.

- The CPC draws the Water Dweller (unit row 5, glyphs 134-141) in pen 3 on a
  pen 2 water background. The unit-row check counted every non-zero pen as
  lit, so the row scored 146 against the identical Spectrum shapes and was
  rejected. Each facing then took the closest soldier tile: 69 (a blue disc),
  85, 164 (a magenta soldier), or 138, the only correct one. Shapes are now
  compared against each pen as the background, and the best one counts.
- `83A6H` draws a dying unit's last three frames from a 4-byte record per
  kind at `(B720H)`: attribute, then three glyphs. Paradise Valley's soldiers
  end on glyph 114 (the body) and its Water Dwellers on 100-102. No
  descriptor or unit row names them, so they fell to the raw converter, and
  attribute `47H` drew the body white until the next redraw. The CPC block
  holds the same table with CPC tile numbers. Frames that would be raw now
  take the tile in the same position of that table. The CPC redrew the body
  slightly (distance 38). The Cyber Hordes had the same white body.

In that first fix, only `G68` (glyph 114) and `G69` (100-102, 114, 134-137,
139-141) changed; every other Gxx was byte-identical.

#### Death frames in the other scenarios (2026-12-14)

An audit of every glyph the engine draws straight through `60AFH` found two
more cases, both fixed with the user's approval:

- Scenario 1's kind 2 dies in frames 141, 140, 139. The CPC table names
  tiles 141-139 there too, but they hold different art: sparks over a strip
  of floor, also used by `E65FH` entries 97-99 (whose Spectrum glyphs
  182-184 lie past the table). The CPC therefore shows sparks where the
  Spectrum shows a white crumbling figure. The user chose the CPC sparks, so
  death frames pair by position with no shape check.
- `derive_cpc_scenario` treated every tile no descriptor names as free and
  filled it with converted glyphs. That overwrote the donor's death frames
  (144-146, 148) in Dead City, The Assassins 2 and Hostile Takeover, so a
  dying soldier's body flashed white there too, and tile 1 (the framed box,
  glyph `AFH`, drawn by `6436H`) in every derived scenario. The derivation
  now reserves the donor tile of each direct-draw glyph with the same
  bitmap: death frames by kind, then the hit glyphs at `B653H`/`B654H`, the
  box, and the `B64EH` rings. Glyphs a descriptor or unit row names are
  skipped, since the filler death records of absent kinds name terrain.
  The scenarios on the `64H` tiles have too few free slots for all of
  them (The Assassins 2 needs 6 converted tiles and had 17 candidate
  slots), so reservation stops while converted tiles still fit; the rest
  use the raw converter. For the three Assassins-based scenarios that
  leaves the box and the rings raw. The rings draw byte-identical to the
  CPC tiles (pen 3 on black under attribute `47H`); the box loses its pen 1
  accent, as before the fix.

A drawn-content diff against the previous build changed only those glyphs:
`G64` 139-141; `G6C`, `G6F`, `G70` 139-141, 144-146, 148 (and the rings,
identical in pixels); `G6A` 135, 136, 140, 175; `G6B`, `G6D`, `G71` 175.
Converted tiles moved slots in `G6A`-`G71` but draw the same.

#### Unit colours in the borrowed-tile scenarios (2026-12-17)

A tester of the December 16 build reported that a Melter Squad soldier
turned white on readying a Marsec auto-gun. Units of every derived
scenario were then audited by kind. `_unit_kinds` follows `6D10H`: each of
the 20 unit records at `D39FH` names its kind in byte 0, and the kind's 32
`B71CH` rows (one per in-use object) pick the glyph rows. A fan scenario's
row table can run into other data, so a row counts only when all eight
glyphs are drawable.

- The Melter Squad's player kind 2 (`8CH`, `8DH`, Spectrum white `47H`) draws
  unarmed with The Assassins' kind 2 CPC sprites (magenta and white). Its
  armed row (glyphs 102-106) is new art that no donor tile draws, so it fell
  to the raw converter in white. Saboteurs and Return to the Moonbase have
  the same split for both kinds' dagger rows (glyphs 118-122, 150-154), and
  The Stardrive for kind 0's row 155-162.
- The Melter Squad's player kind 3 (cyan `05H`) uses exactly the sprites of
  enemy kind 0 (yellow `46H`). On the Spectrum only the attribute tells them
  apart; with one set of CPC tiles both sides looked the same (red and
  white).

With the user's approval (CPC-style recolouring rather than Spectrum
colours), `derive_cpc_scenario` now converts a kind's sprites that no donor
tile draws in the kind's most-used CPC pen, into free tile slots, when the
kind has other CPC sprites. With no free slot left (Saboteurs and Return to
the Moonbase kind 1), the glyph takes the kind's closest CPC sprite by shape,
as the user chose for scenario 2's daggers. A kind whose CPC sprites are all
an earlier kind's with another attribute gets the new temp-column value
`FDH` (`USE_GLYPH_SWAP`) for its unit descriptors. `TVC_DRAW_LARGE_LOOKUP_MAPPED`
then sets `TVC_PEN_SWAP`, and the hidden-code `TVC_COPY_LARGE_SWAPPED`
copies the tile with pens 1 and 3 swapped. The Melter Squad's 15 free slots
could not hold a recoloured copy of those 16 sprites; the copy toggles each
pixel's low-nibble bit where the high one is set, so no tile is needed.

Result in The Melter Squad: kind 2's armed sprites are magenta like its
unarmed ones, and kind 3 is white with red trim against kind 0's red with
white. Other unit views (the unit-information screen, death frames) draw
glyphs through `60AFH` and are not swapped.

A comparison with the previous `cpc_graphics.py` changed only `G6A` (tiles
85-89, 91, 92, 94), `G6D` and `G71` (tiles 80, 81, 151-153), and `G6E` (tiles
85, 92, 114, 144, 145 and the `5600H` unit entries), plus each one's glyph
map; the other nine Gxx files are byte-identical.

#### Open reports from the same tester (2026-12-17)

- The Assassins 2 froze while the computer placed its units: the blocked
  start square fixed on 2026-12-16; the tester had the older build.
- The Melter Squad: a wall opposite the right entrance is see-through, and
  shooting it shows an open door in the firing view while the normal view
  keeps a wall. This is the scenario's own data. Value `3CH` (7 squares,
  among them row 33, column 67, in the corridor by the right-hand deployment
  zones) has the record `FF FF FF 36 00 00 ...`: door type 0, so it cannot be
  opened; byte 5 zero, where walls and doors repeat byte 3, so it does not
  block sight; and byte 4 zero, so destroying it leaves value `00H`. Its
  `E79FH` entry is the Spectrum closed-door glyph 87 (the CPC tile has the
  same shape) and its `D2FFH` firing pattern is the door pattern `77H`, drawn
  by the unchanged `8495H` code. The `L6E` payload matches the TAP byte for
  byte, so the Spectrum fan scenario behaves the same; nothing to fix in the
  port.
- Saboteurs froze during opportunity fire. Not reproduced. In rtvc
  (2026-12-17), seven units readied auto-guns with CHANGE and kept over half
  their APs, then ended nine turns (1 player); the computer's units never
  walked into their view, so opportunity fire never started. Opportunity
  fire has not been exercised in any scenario of the port yet. The B1F7H
  options menu, hidden-movement screen and turn changes all ran without a
  freeze. Next step: the tester's WinTVC monitor output (PC and SP at the
  freeze) or a save from just before it.
- The Cyber Hordes (2026-10-17): a soldier at 0 Constitution stayed standing
  and could not move. Cause not found. `8229H` marks a dead unit and puts the
  remains cell `7FH` on the map, so that marking was lost or hit another slot.
  Next step: a save from that moment.
- Readying a weapon with CHANGE sets unit bytes `17H` (an object number,
  `2EH` upwards for side 0), `19H` and `23H`-`24H` (object type and
  ammunition); byte `25H` bit 0 is the unit's side, so a test must not write
  a whole in-use block copied from the other side's units.

### Intro on the disk (2026-11-05)

At the user's request the disk starts with a new TVC intro, `INTRO.CAS` from
`lsqintro/`. The game's own file names are unchanged. `build.py` writes the
intro first because `load "*"` takes the first file in directory order, not
in alphabetical order (`EXP.CAS` would come first). The intro's BASIC line is
`10 C=USR(6704):LOAD"LOADER"`. On Space the intro restores BASIC's state and
returns from `USR`, and the autorun `LOADER.CAS` starts as before. The loader
needs no changes: LS1 sets its own palette and mode. The run is recorded in
`validation.md` under Intro Chaining.

