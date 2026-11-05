#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Build the TVC intro with rtvc-asm."""

from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools"))

from rtvc import find_runtime_root, find_tool, parse_rtvc_toml, run_tool

BUILD_DIR = ROOT / "build"
DIST_DIR = ROOT / "dist"
LOAD_ADDR = 0x19EF  # BASIC program start: BASIC_START's line, then the code
CODE_ADDR = 0x1A30  # START, called by the line's USR(6704)
# The intro returns from USR when Space is pressed, and the line goes on to
# load the game's loader from the same disk.
BASIC_LINE = '10 C=USR(6704):LOAD"LOADER"'
ROM_NAME = "TVC12_D4.64K"
FONT = 0x474


def rom_path() -> Path:
    return find_runtime_root(find_tool("rtvc")) / "roms" / ROM_NAME


def db_lines(data: bytes) -> str:
    rows = []
    for offset in range(0, len(data), 16):
        chunk = data[offset : offset + 16]
        rows.append("        DB " + ",".join(f"{byte:02X}H" for byte in chunk))
    return "\n".join(rows)


# The scroller's message, in capitals: the text band is 8 lines high, which
# cuts off the descenders of the ROM font's lower-case letters.
MESSAGE = (
    "HI TVC FANS! THIS IS A PORT OF LASER SQUAD FROM THE ZX SPECTRUM (GAME CODE) "
    "AND AMSTRAD CPC (GRAPHICS), PLUS THE TWO EXPANSION KITS AND A FEW EXTRA "
    "FAN-MADE LEVELS. PLEASE ENJOY! PORTED BY X.COM/TEKI, TESTING BY GABOR O."
    "        "
)


def feed_bytes() -> bytes:
    """Return the scroller's feed table, one entry a frame, looping.

    Each frame shifts every text row left one pixel and takes the new right-hand
    pixel from bit 7 of that row's feed byte, with SLA: FEED+0 feeds row 7 and
    FEED+7 row 0. Before shifting, frame k reloads FEED+(k & 7) from entry k,
    so entry k holds its row's pixels for frames k to k+7, frame k in bit 7.
    Each font column lasts two frames, keeping the 4-color scroller's glyph
    width in 2-color pixels, so a character takes 16 frames. Frame 1 starts
    in the message's last character, a space, so the feed bytes may start as
    zero; the message then enters from the right.
    """
    rom = rom_path().read_bytes()
    if not MESSAGE.endswith(" ") or MESSAGE != MESSAGE.upper():
        raise SystemExit("MESSAGE must be in capitals and end with a space")
    glyphs = [rom[FONT + ord(ch) * 10 : FONT + ord(ch) * 10 + 8] for ch in MESSAGE]
    frames = len(MESSAGE) * 16

    def pixel(row: int, frame: int) -> int:
        column = (frame - 1 + frames - 16) % frames
        return glyphs[column // 16][row] >> (7 - column % 16 // 2) & 1

    out = bytearray()
    for frame in range(frames):
        row = 7 - (frame & 7)
        out.append(sum(pixel(row, frame + j) << (7 - j) for j in range(8)))
    return bytes(out)


# The tune: an original 8-bar synth riff in A minor, one token a 16th note.
# The melody plays a hook over the chords; the bass pumps root and octave.
# "." is a rest; "-" holds the previous note.
MELODY = [
    "A4 . A4 C5  E5 . A5 .   G5 E5 . C5  D5 E5 . .",   # Am
    "F4 . F4 A4  C5 . F5 .   E5 C5 . A4  C5 D5 . .",   # F
    "G4 . G4 C5  E5 . G5 .   F5 E5 . C5  D5 E5 . G5",  # C
    "B4 . D5 G5  F5 . D5 .   B4 D5 G5 -  - - . .",     # G
    "A4 . A4 C5  E5 . A5 .   G5 E5 . C5  D5 E5 . .",   # Am
    "F4 . F4 A4  C5 . F5 .   E5 C5 . A4  C5 D5 . .",   # F
    "G4 . B4 D5  G5 . F5 .   D5 B4 . D5  F5 G5 . .",   # G
    "E4 . G#4 B4 E5 . G#5 .  B4 D5 . E5  G#4 . B4 .",  # E
]
BASS = ["A1", "F1", "C2", "G1", "A1", "F1", "G1", "E1"]
SAMPLE_RATE = 3_125_000 / 400  # one sample a timer tick
NOTE_NAMES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def note_step(name: str) -> int:
    """Phase step for a note such as "G#4": 65536 steps a cycle."""
    semitone = NOTE_NAMES[name[0]] + name[1:-1].count("#")
    midi = 12 * (int(name[-1]) + 1) + semitone
    freq = 440 * 2 ** ((midi - 69) / 12)
    return round(freq * 65536 / SAMPLE_RATE)


def tune_tables() -> tuple[bytes, bytes]:
    """Return NOTES (phase steps, offset 0 a rest) and TUNE (128 2-byte steps)."""
    melody: list[str] = []
    for bar in MELODY:
        tokens = bar.split()
        if len(tokens) != 16:
            raise SystemExit(f"bar has {len(tokens)} 16ths, need 16: {bar}")
        for token in tokens:
            melody.append(melody[-1] if token == "-" else token)
    bass = []
    for root in BASS:
        octave = root[:-1] + str(int(root[-1]) + 1)
        bass += [root, octave] * 8
    names = ["."] + sorted({n for n in melody + bass if n != "."}, key=note_step)
    if len(names) > 64:
        raise SystemExit("more than 64 notes")
    notes = bytearray()
    for name in names:
        notes += (0 if name == "." else note_step(name)).to_bytes(2, "little")
    tune = bytearray()
    for m, b in zip(melody, bass):
        tune += bytes([2 * names.index(m), 2 * names.index(b)])
    return bytes(notes), bytes(tune)


def star_bytes() -> bytes:
    state = 0x1234
    used = set()
    addrs = []
    while len(addrs) < 32:
        state = (state * 1103515245 + 12345) & 0x7FFFFFFF
        y = 90 + (state % 141)
        state = (state * 1103515245 + 12345) & 0x7FFFFFFF
        col = state % 64
        addr = 0x8000 + y * 64 + col
        # Lines 90-92 and 228-231 stay black around the mode switches.
        if addr in used or not 93 <= y <= 227:
            continue
        used.add(addr)
        addrs.append(addr)
    blob = bytearray()
    for addr in addrs:
        blob.append(addr & 0xFF)
        blob.append(addr >> 8)
    return bytes(blob)


def source() -> str:
    text = (ROOT / "intro.asm").read_text(encoding="utf-8")
    banner = (ROOT / "banner.tvc").read_bytes()
    if len(banner) != 5760:
        raise SystemExit(f"banner.tvc is {len(banner)} bytes, need 5760")
    notes, tune = tune_tables()
    replacements = {
        "; {{STARS}}": db_lines(star_bytes()),
        "; {{FEED}}": db_lines(feed_bytes()),
        "; {{NOTES}}": db_lines(notes),
        "; {{TUNE}}": db_lines(tune),
        "; {{BANNER}}": db_lines(banner),
    }
    for marker, block in replacements.items():
        if marker not in text:
            raise SystemExit(f"missing {marker} in intro.asm")
        text = text.replace(marker, block, 1)
    return text


def basic_line(build_dir: Path) -> bytes:
    """Tokenise BASIC_LINE, with the program's terminating zero byte."""
    bas = build_dir / "intro-line.bas"
    tokens = build_dir / "intro-line.bin"
    bas.write_text(BASIC_LINE + "\n", encoding="ascii")
    run_tool("rtvc-basic", ["--format", "bin", bas, "-o", tokens])
    data = tokens.read_bytes()
    if data[-2:] != b"\xff\x00" or len(data) > CODE_ADDR - LOAD_ADDR:
        raise SystemExit(f"unexpected tokenised line {data.hex(' ')}")
    return data


def patch_basic_line(cas_path: Path, line: bytes) -> None:
    """Replace BASIC_START's line with BASIC_LINE, padded with zeros to START."""
    cas = bytearray(cas_path.read_bytes())
    payload = 0x90  # the TVC CAS payload follows the 128-byte and 16-byte headers
    stub = cas[payload : payload + CODE_ADDR - LOAD_ADDR]
    if b"USR" not in stub or any(stub[stub.index(b"\xff\x00") + 2 :]):
        raise SystemExit("BASIC_START's line is not where it was expected")
    cas[payload : payload + len(stub)] = line.ljust(len(stub), b"\x00")
    cas_path.write_bytes(cas)


def build(build_dir: Path = BUILD_DIR, dist_dir: Path = DIST_DIR) -> Path:
    """Assemble the intro into dist_dir/intro.cas and return its path."""
    build_dir.mkdir(parents=True, exist_ok=True)
    dist_dir.mkdir(parents=True, exist_ok=True)
    generated = build_dir / "intro.gen.asm"
    toml = build_dir / "intro.toml"
    cas = dist_dir / "intro.cas"
    generated.write_text(source(), encoding="utf-8")
    run_tool("rtvc-asm", ["--format", "cas", generated, "-o", cas])
    run_tool("rtvc-asm", ["--format", "toml", generated, "-o", toml])
    doc = parse_rtvc_toml(toml)
    segments = doc["segments"]
    if len(segments) != 1:
        raise SystemExit(f"expected one segment, got {len(segments)}")
    segment = segments[0]
    if segment["addr"] != LOAD_ADDR:
        raise SystemExit(f"segment starts at {segment['addr']:04X}")
    end = doc["next_addr"]
    symbols = {name.lower(): value for name, value in doc["symbols"].items()}
    if symbols["start"] != CODE_ADDR:
        raise SystemExit(f"START is at {symbols['start']:04X}, USR calls {CODE_ADDR:04X}")
    patch_basic_line(cas, basic_line(build_dir))
    lines = [f"{name:24} ${value:04X}" for name, value in sorted(symbols.items(), key=lambda kv: kv[1])]
    (build_dir / "intro.sym").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{cas} ${segment['addr']:04X}-${end - 1:04X}")
    return cas


def main() -> None:
    build()


if __name__ == "__main__":
    main()
