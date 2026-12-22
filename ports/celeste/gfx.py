"""Convert cartridge rooms and sprites to TVC data, and generate blit loops."""

from __future__ import annotations

import math

# Attribute bits used by the collision code (see src/player.asm).
SPIKE_BITS = {59: 0x08, 17: 0x20, 27: 0x40, 43: 0x80}
FAKE_WALL = (64, 65, 80, 81)


def pixel_pair(left: int, right: int) -> int:
    def spread(v):
        return (v & 8) << 3 | (v & 4) << 2 | (v & 2) << 1 | v & 1

    return spread(left) << 1 | spread(right)


def _db(values) -> list[str]:
    values = list(values)
    return [
        "        DB " + ",".join(str(v & 255) for v in values[i : i + 16])
        for i in range(0, len(values), 16)
    ]


class Converter:
    def __init__(self, cart, palette, rooms):
        self.cart, self.palette, self.rooms = cart, palette, rooms
        self.lines: list[str] = []
        self.count = 0

    def label(self, name):
        self.lines.append(f"{name}:")

    def image(self, pixels, ox, oy, compiled):
        """Emit both half-byte phases of a TVC-coloured image, trimmed.

        Header: signed byte column, signed row, width in bytes, height, and
        the address of drawing code for the unclipped image (0 = none).
        """
        rows = [y for y, row in enumerate(pixels) if any(row)]
        top, bottom = min(rows), max(rows) + 1
        names = []
        for shift in (0, 1):
            wide = {}
            for y in range(top, bottom):
                for x, value in enumerate(pixels[y]):
                    if value:
                        column, half = divmod(x + ox + shift, 2)
                        wide.setdefault((y, column), [0, 0])[half] = value
            columns = [c for _, c in wide]
            first, last = min(columns), max(columns) + 1
            name = f"SPR{self.count}"
            self.count += 1
            names.append(name)
            self.label(name)
            self.lines += _db((first, top + oy, last - first, bottom - top))
            self.lines.append(f"        DW {name + 'C' if compiled else 0}")
            for y in range(top, bottom):
                self.lines += _db(
                    pixel_pair(*wide.get((y, c), (0, 0))) for c in range(first, last)
                )
            if compiled:
                self.label(name + "C")
                self.compile({(y - top, c - first): v for (y, c), v in wide.items()})
        return names

    def compile(self, cells):
        """Emit code that draws the bytes at HL, the image's top left."""
        position = 0
        for (y, column), pair in sorted(cells.items()):
            step, position = y * 64 + column - position, y * 64 + column
            if 0 < step <= 3:
                self.lines += ["        INC HL"] * step
            elif step:
                self.lines += [f"        LD DE,{step}", "        ADD HL,DE"]
            value = pixel_pair(*pair)
            if all(pair):
                self.lines.append(f"        LD (HL),{value}")
            else:
                keep = 0x55 if pair[0] else 0xAA
                self.lines += [
                    "        LD A,(HL)", f"        AND {keep}", f"        OR {value}",
                    "        LD (HL),A",
                ]
        self.lines.append("        RET")

    def table(self, name, images, compiled=True):
        """Emit images, then a pointer table with four bytes per image."""
        pointers = [self.image(*image, compiled) for image in images]
        self.label(name)
        self.lines += [f"        DW {a},{b}" for a, b in pointers]

    def sprite(self, number, flip=False, recolour=None):
        colours = list(self.palette)
        for source, target in (recolour or {}).items():
            colours[source] = self.palette[target]
        rows = [[colours[v] for v in row] for row in self.cart.sprite(number)]
        return [row[::-1] for row in rows] if flip else rows

    def shape(self, text, colour):
        value = self.palette[colour]
        return [[value if c == "#" else 0 for c in row] for row in text.split()]

    def objects(self, room):
        spawn = platforms = fruit = wall = None
        platforms = []
        for x in range(16):  # same order as load_room()
            for y in range(16):
                tile = self.cart.room(room)[y * 16 + x]
                if tile == 1:
                    spawn = (x * 8 + 32, y * 8 + 32)
                elif tile in (11, 12):
                    platforms.append((x * 8 - 4 + 32, y * 8 + 32, 0x80 if tile == 11 else 0))
                elif tile == 28:
                    fruit = (x * 8 + 32, y * 8 + 32)
                elif tile == 64:
                    wall = (x, y)
        return spawn, platforms, fruit or (0, 0), wall or (255, 255)

    def convert(self) -> str:
        cart, emit = self.cart, self.lines
        maps = [cart.room(room) for room in self.rooms]
        # map() only draws tiles with a layer flag; flag 0 marks object tiles.
        used = sorted({t for m in maps for t in m if cart.flags[t] & 0x0E} | set(FAKE_WALL))
        index = [0] * 256
        self.label("TILES")
        for i, tile in enumerate(used):
            index[tile] = i + 1
            rows = self.sprite(tile)
            if any(v == 1 for row in rows for v in row):
                raise ValueError(f"tile {tile} uses the reserved cloud colour")
            for row in rows:
                emit += _db(pixel_pair(row[x], row[x + 1]) for x in range(0, 8, 2))
        self.label("TILEIDX")
        emit += _db(index)
        self.label("TILEATTR")
        emit += _db(f & 0x13 | SPIKE_BITS.get(t, 0) for t, f in enumerate(cart.flags))
        self.label("ROOMS")
        for tiles in maps:
            emit += _db(tiles)
        self.label("ROOMOBJ")
        emit.append("        DW " + ",".join(f"OBJ{i}" for i in range(len(maps))))
        for i, room in enumerate(self.rooms):
            spawn, platforms, fruit, wall = self.objects(room)
            self.label(f"OBJ{i}")
            emit += _db((*spawn, *fruit, *wall, len(platforms)))
            for platform in platforms:
                emit += _db(platform)

        player = [
            (self.sprite(n, flip, {8: 12} if blue else None), 0, 0)
            for blue in (False, True) for flip in (False, True) for n in range(1, 8)
        ]
        self.table("PLSPR", player, compiled=False)
        big, small = ".###. ##### ##### ##### .###.", ".#. ### .#."
        self.table("HAIRSPR", [
            image for colour in (8, 12)
            for image in ((self.shape(big, colour), -2, -2), (self.shape(small, colour), -1, -1))
        ])
        self.table("SMKSPR", [
            (self.sprite(n, flip), 0, 0) for flip in (False, True) for n in (29, 30, 31)
        ])
        left, right = self.sprite(11), self.sprite(12)
        self.table("PLATSPR", [([a + b for a, b in zip(left, right)], 0, -1)])
        self.table("WINGSPR", [
            (self.sprite(n, side < 0), side * 6, -2) for side in (-1, 1) for n in (45, 46, 47)
        ])
        self.table("FRUITSPR", [(self.sprite(n), 0, 0) for n in (28, 26)])
        self.table("DEADSPR", [
            (self.shape(shape, colour), offset, offset)
            for shape, offset in (("## ##", 0), ("##### " * 5, -2)) for colour in (14, 15)
        ])
        self.label("SINT")  # PICO-8 sin() is inverted
        emit += _db(round(-127 * math.sin(i * math.pi / 128)) for i in range(256))
        return "\n".join(emit) + "\n"


def blit_loops(widest=16) -> str:
    """One loop per byte width: copy the shadow to two video lines per row.

    HL = shadow, DE = video (upper line of the pair), IYL = rows. Bit 6 of E
    selects the line, so the columns zigzag to save address updates.
    """
    out = ["BLITTAB:"] + [f"        DW BLIT{w}" for w in range(1, widest + 1)]
    for w in range(1, widest + 1):
        out.append(f"BLIT{w}:")
        for i in range(w):
            flip = "SET" if i % 2 == 0 else "RES"
            out += ["        LD A,(HL)", "        LD (DE),A", f"        {flip} 6,E", "        LD (DE),A"]
            if i < w - 1:
                out += ["        INC L", "        INC E"]
        step = 128 - (w - 1) - (64 if w % 2 else 0)
        out += [
            f"        LD BC,{64 - (w - 1)}", "        ADD HL,BC", "        EX DE,HL",
            f"        LD BC,{step}", "        ADD HL,BC", "        EX DE,HL",
            "        DEC IYL", f"        JP NZ,BLIT{w}", "        RET",
        ]
    return "\n".join(out) + "\n"
