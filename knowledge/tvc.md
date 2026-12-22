# TVC Software Environment

This document records TVC behavior visible to ported software: ROM and
operating-system services, loader conventions, calling patterns, and reusable
translation techniques. For hardware registers, timing, paging, video, and
interrupt behavior, use the current
[TVC hardware reference](https://github.com/teki/rtvc/blob/HEAD/info/tvc.md).

## ROM and VT-DOS File I/O

The following behavior was verified while building the Laser Squad disk
loader and should be rechecked when another TVC ROM/DOS version matters:

- VT-DOS presents disk files through the cassette-style ROM I/O interface.
- A CAS stored on DSK retains its 144-byte outer CAS container.
- Opening it through the disk driver exposes the internal 16-byte application
  header first, followed by the application payload.
- The device/function byte at `1705H` uses the high nibble for the device and
  the low nibble for the operation. Verified disk input used `D0H`; disk output
  used `50H`.
- Porting code must set the complete device/function state deliberately rather
  than inherit cassette input state.
- `LOAD "*"` loads the first file in directory order, that is, the order the
  files were written to the disk, not the alphabetically first one. With
  `INTRO.CAS` written before `EXP.CAS`, VT-DOS loaded `INTRO.CAS`.
- A machine-code program loaded as a BASIC program (`rtvc-asm` `BASIC_START`)
  can chain to the next program on the disk. Make its line
  `10 C=USR(6704):LOAD"NAME"`, and have the code return from `USR` with
  BASIC's registers, stack, paging and `0038H` entry restored. An autorun
  `NAME.CAS` then starts. Laser Squad's intro does this to start
  `LOADER.CAS`.

Relevant extension-ROM entry points identified in the current TVC 1.2 work:

| Address | Name | Purpose |
| --- | --- | --- |
| `F405H` | `CAS_OPEN_READ` | Open a cassette-style file for reading |
| `F630H` | `CAS_BKIN` | Read a block |
| `F653H` | `CAS_CHOUT` | Write one character |
| `F6ADH` | `CAS_BKOUT` | Write a block |

The exact register contracts and ROM-version applicability still need a
dedicated software API pass before this becomes a complete reference.

The
[Laser Squad disk-loader investigation](../ports/laser-squad/notes.md#tvc-disk-loader-draft)
contains the originating ROM trace, container/header distinction, and
end-to-end load evidence.

## Disk Transfer and Paging

The TVC 1.2 ROM/VT-DOS block-input path can write directly into U3 at
`C000H`. Before issuing the device call, select U3 in page 3 and update the
firmware paging shadow at `0003H`. The device call returns with that requested
U3 mapping still selected.

This was verified with
[tvc-disk-u3-read-probe.asm](tvc-disk-u3-read-probe.asm): a 32-byte block read
returned status `00H`, the paging shadow after the call was `B0H`, close
returned `00H`, and raw U3 at `C000H` matched the source byte-for-byte. The
result applies to the tested TVC 1.2 and VT-DOS configuration; recheck other
ROM or disk-driver versions.

A transfer that reaches `C000H` is not a plain page-3 write. With the ceiling
flag clear, VT-DOS copies the tail by selecting page 0 as U3 (`OUT (02H),F8H`
in the disk ROM). That alias exists on 64K+ machines, which is the VT-DOS
target. The
[Laser Squad multi-load implementation](../ports/laser-squad/notes.md#runtime-multi-load-transport)
keeps each device read at or below `BFFFH` and copies the U3 half itself.
Block output reads its source through the same alias, so on a plain 64K a
write that reaches `C000H` saves U0 `0000H-3FFFH` instead of U3. The
[Laser Squad save fix](../ports/laser-squad/notes.md#plain-64k-save-fix-2026-12-16)
confirmed this in rtvc on `64k,tvc12,ex0:vtdos12`. It writes the U3 half
in chunks staged below `C000H`. Test saves on a plain 64K as well as the
64K+.

A device call returns with interrupts enabled. The firmware IM 1 stub at
`0038H` then selects SYS in page 3 (`OUT (02H),70H`), and expansion service
can select the disk ROM there (`F0H`). Code or data in U3 is not visible
until the handler restores the saved shadow. The disk command line is one of
those ROM entries and returns to its caller after a command. A program whose
play code lives in U3 should disable interrupts and select U3 again before
the instruction after the device call.

VT-DOS 1.2 also switches the drive off from that interrupt service. Each
driver call sets the motor timer at `D036H` (HBF private RAM) to `6EH`,
about 2.2 s of interrupts. At zero, the service calls the page 2 driver at
`CB49H` with `A=0` and `B=0`. That writes `00H` to the drive register
(slot base + 4), clears its `DFFBH` copy and the selected-drive byte at
`D02CH`, and then the service clears `D036H`. A program that keeps
interrupts disabled after its last disk access leaves the drive motor and
LED on. It can make the same call itself, with page 3 on the card
(`OUT (02H),F0H` from a `B0H` mapping): `XOR A`, `LD B,A`,
`CALL 0DB2EH`, `DW 0EB49H` (the HBF far call: ROM page 2, `CB49H`), then
`XOR A`, `LD (0D036H),A`. Laser Squad does this after each close; see its
[floppy LED notes](../ports/laser-squad/notes.md#floppy-led-2026-12-16).
This was checked in rtvc with VT-DOS 1.2 in slot 0. It relies on page 3
selecting the HBF card, which assumes port `03H` still selects the card's
slot after the DOS call.

## Interrupt Integration

Calling inherited firmware interrupt handling from a port can consume
substantially more stack than the source game expected. One verified failure
placed the game stack close enough to live data that the firmware handler
overwrote it and produced timing-dependent drawing corruption.

A compatibility interrupt path should:

- reserve a dedicated safe interrupt stack when necessary;
- save and restore the interrupted stack;
- preserve the mapper state expected by the game;
- acknowledge the TVC interrupt correctly; and
- document which firmware services it retains.

The originating
[Laser Squad stack-isolation evidence](../ports/laser-squad/notes.md#tvc-interrupt-stack-isolation)
also shows why all later source-side `SP` assignments must be audited after
choosing a safe target stack.

## Beeper Output Through the Sound DAC

A one-bit speaker maps to the four-bit amplitude in port `06H` bits 2-5 when
port `05H` bit 4 is clear (direct DAC). The same port `06H` byte carries the
video mode and bit 7. Derive both speaker levels from the firmware mirror at
`0B13H` rather than writing a bare amplitude.

The TVC 1.2 BASIC mirror of port `05H` at `0B12H` was `1FH` in play: bit 4
set, oscillator stopped. In that state the stopped square wave gates the
amplitude, so DAC writes may be silent. Clear bit 4 and update `0B12H` once
before the first speaker write. In Laser Squad the cleared value survived
later VT-DOS loads. The firmware's `TONE_SET` writes both mirrors, so code
that calls the OS sound services must restore direct-DAC mode afterwards.

Verified in the
[Laser Squad beeper translation](../ports/laser-squad/notes.md#beeper-audio),
including a differential timing probe against the original routines.

## 256-line Picture

The picture can be extended from 240 to 256 lines, which uses the 16 KiB video
bank completely (64 rows of 4 lines, 64 bytes each). In 16-colour mode this
shows 128 x 128 pixels with every row doubled. Change these CRTC registers
from the firmware values:

| Register | Firmware | 256 lines | Reason |
| --- | ---: | ---: | --- |
| R6 | 60 | 64 | displayed rows |
| R7 | 66 | 68 | keeps the picture centred |
| R14-R15 | `0EFFH` | `0FFFH` | frame interrupt on the new last line |

The frame stays at 314 lines (49.76 Hz). The time from the frame interrupt to
the next picture shrinks from 74 to 58 lines, about 11,600 T-states. Set all
registers explicitly, because VT-DOS leaves other cursor values.

**Observed** in rtvc on 64K and 64K+ configurations: the receiver model stays
locked. It has not been tried on a real TVC; a television with much overscan
may hide some lines. Originating use:
[Celeste](../ports/celeste/notes.md#display).

## Flicker-free Objects Without a Second Screen

A plain 64K TVC has one video bank. Celeste keeps a background and a composed
picture in U3 and copies only finished rectangles to the screen, starting at
the frame interrupt. For moving scenery behind objects, compare the composed
byte with the old background byte: if they are equal, no object covers it and
the new byte can go to the screen at once. Measured costs and the update order
are in the [Celeste notes](../ports/celeste/notes.md#one-picture).

## BASIC Retained Screen Characters and Command Injection

The TVC has only graphics video RAM: displayed characters are rasterized into
pixels rather than stored in hardware text memory. TVC BASIC 1.2 nevertheless
keeps a software character image in U0 so its editor can recover the text on
the current line.

This was verified with the checked-in TVC 1.2 VT-DOS snapshot
`rtvc/snapshots/boot12dos.rtvcsnap.zip`:

- the 64-column character image begins at raw U0 `0100H`;
- each character row occupies `40H` bytes;
- the visible `42255  bytes free` text is present as ASCII at `01C0H`;
- `ok` is at `0240H`; and
- the empty command row immediately below it starts at `0280H`.

Writing characters to this buffer does not draw pixels. It changes BASIC's
retained representation, which is sufficient for submitting a command when
the editor metadata agrees with it. In this snapshot, `0E56H` is the current
line length: a before/after comparison showed it changing from `00H` to `01H`
when one character was entered.

For example, the following debugger sequence injects `load "*"` without
synthesizing the command as keyboard input:

```text
pause
write 0x0280 6C 6F 61 64 20 22 2A 22 bank=u0
write 0x0E56 08 bank=u0
continue
key_press 13 10
```

Only Return is sent through the keyboard matrix. Use raw `u0` writes so the
operation does not depend on the CPU's current page-0 mapping.

Two tempting alternatives are insufficient:

- writing only the screen row while leaving `0E56H=00H` makes BASIC accept an
  empty line; and
- writing the documented keyboard input buffer at `1831H` does not update the
  editor's current-line state and is discarded when Return rebuilds it.

The addresses above are verified for TVC BASIC 1.2 in the named VT-DOS boot
snapshot. For another ROM, editor state, or scrolled screen, locate a known
visible ASCII string in raw U0, determine the active 64-byte command row, and
confirm the line-length variable with a before/after RAM comparison rather
than assuming `0280H` is still the prompt.

The originating end-to-end use is the
[Laser Squad fast-boot validation](../ports/laser-squad/validation.md#build-for-interactive-testing),
where this sequence successfully started the mounted DSK and reached the
loading screen.

## Reusable Disk-write Probe

[tvc-disk-write-probe.asm](tvc-disk-write-probe.asm) creates `PROBE.CAS`
through the ROM/VT-DOS write interface. It was originally an experiment, but
is retained here because it demonstrates and tests the software contract
described above.

Build and run instructions are kept in the source comments. Treat the observed
output format as evidence for a specific ROM/VT-DOS configuration, not as a
replacement for the hardware reference.

## Direct U3 Disk-read Probe

[tvc-disk-u3-read-probe.asm](tvc-disk-u3-read-probe.asm) tests whether the
normal ROM/VT-DOS block-input path can write directly to U3 at `C000H`. It
reopens its own CAS as known input, guards the physical U3 destination,
requests the direct read, remaps U3, and compares the result.

The TVC 1.2 + VT-DOS emulator run returned result `01H`: direct input
succeeded, the mapper shadow remained `B0H`, and all 32 target bytes matched.
Build, run, result-address, and border-pattern instructions are kept in the
source comments.
