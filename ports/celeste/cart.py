"""Decode the PICO-8 cartridge PNG: 32 KiB of cartridge data in the low bits."""

from __future__ import annotations

from pathlib import Path
import struct
import zlib

_CODE_CHARS = "\n 0123456789abcdefghijklmnopqrstuvwxyz!#%(){}[]<>+=/*:;.,~_"


def _png_pixels(data: bytes) -> bytes:
    """Return RGBA bytes of an 8-bit non-interlaced RGBA PNG."""
    position, idat, size = 8, b"", None
    while position < len(data):
        (length,) = struct.unpack(">I", data[position : position + 4])
        kind = data[position + 4 : position + 8]
        body = data[position + 8 : position + 8 + length]
        if kind == b"IHDR":
            size = struct.unpack(">II", body[:8])
            if body[8:] != bytes((8, 6, 0, 0, 0)):
                raise ValueError("cartridge is not a plain 8-bit RGBA PNG")
        elif kind == b"IDAT":
            idat += body
        position += 12 + length
    width, height = size
    raw, stride = zlib.decompress(idat), width * 4
    previous, pixels = bytearray(stride), bytearray()
    for y in range(height):
        start = y * (stride + 1)
        method, line = raw[start], bytearray(raw[start + 1 : start + 1 + stride])
        for i in range(stride):
            a = line[i - 4] if i > 3 else 0
            b = previous[i]
            c = previous[i - 4] if i > 3 else 0
            if method == 0:
                break
            if method == 1:
                predicted = a
            elif method == 2:
                predicted = b
            elif method == 3:
                predicted = (a + b) // 2
            else:
                estimate = a + b - c
                pa, pb, pc = abs(estimate - a), abs(estimate - b), abs(estimate - c)
                predicted = a if pa <= pb and pa <= pc else b if pb <= pc else c
            line[i] = (line[i] + predicted) & 255
        pixels += line
        previous = line
    return bytes(pixels)


class Cart:
    def __init__(self, path: Path):
        px = _png_pixels(path.read_bytes())
        self.rom = bytes(
            (px[i + 3] & 3) << 6 | (px[i] & 3) << 4 | (px[i + 1] & 3) << 2 | px[i + 2] & 3
            for i in range(0, len(px), 4)
        )[:0x8000]
        self.flags = self.rom[0x3000:0x3100]

    def room(self, index: int) -> bytes:
        """Return the 256 tile numbers of one 16x16 room, row by row."""
        x0, y0 = index % 8 * 16, index // 8 * 16
        rows = []
        for y in range(y0, y0 + 16):
            # Map rows 32-63 share memory with the lower half of the sprites.
            base = 0x2000 + y * 128 if y < 32 else 0x1000 + (y - 32) * 128
            rows.append(self.rom[base + x0 : base + x0 + 16])
        return b"".join(rows)

    def sprite(self, number: int) -> list[list[int]]:
        """Return 8 rows of 8 PICO-8 colours."""
        base = number // 16 * 512 + number % 16 * 4
        return [
            [n for b in self.rom[base + y * 64 : base + y * 64 + 4] for n in (b & 15, b >> 4)]
            for y in range(8)
        ]

    def lua(self) -> str:
        """Return the program text (the old ':c:' compression)."""
        code = self.rom[0x4300:]
        if code[:4] != b":c:\0":
            raise ValueError("unexpected cartridge code format")
        length, out, i = code[4] * 256 + code[5], "", 8
        while len(out) < length:
            value = code[i]
            i += 1
            if value == 0:
                out += chr(code[i])
                i += 1
            elif value < 0x3C:
                out += _CODE_CHARS[value - 1]
            else:
                offset = (value - 0x3C) * 16 + (code[i] & 15)
                for _ in range((code[i] >> 4) + 2):
                    out += out[-offset]
                i += 1
        return out
