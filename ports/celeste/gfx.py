"""Convert cartridge rooms and sprites to TVC data, and generate blit loops."""

from __future__ import annotations

import math

from pack import pack
import sound
from title import FONT, title_pixels

# Attribute bits used by the collision code (see src/player.asm).
SPIKE_BITS = {59: 0x08, 17: 0x20, 27: 0x40, 43: 0x80}
EXTRA_BITS = {**SPIKE_BITS, 23: 0x01}  # a falling floor starts solid
FAKE_WALL = (64, 65, 80, 81)
BIG_CHEST = (96, 97, 112, 113)
TITLE_BUFFER = 41 * 13 + 17 * 7  # bytes of a room title and its time
PLATFORMS_AT = 14  # where the platforms start in an object list
MESSAGE = "-- CELESTE MOUNTAIN --#THIS MEMORIAL TO THOSE# PERISHED ON THE CLIMB"
SPRING, BALLOON, FALL_FLOOR = 18, 22, 23
BLOCKS = (18, 19, 23, 24, 25)  # springs and falling floors in all states
STRINGS = (13, 14, 15)
BLACK = 8  # the TVC's second black: opaque, for tiles in the cloud colour
BANK = 0x8000  # rooms, object lists, and tiles live in U2, seen in page 2
OBJECT_LIST = 64  # bytes copied when a room is loaded (OBJBUF)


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
        spawn = fruit = wall = None
        key = chest = (0, 0)
        special = (0, 0, 0)
        platforms = []
        for x in range(16):  # same order as load_room()
            for y in range(16):
                tile = self.cart.room(room)[y * 16 + x]
                if tile == 1:
                    spawn = (x * 8 + 32, y * 8 + 32)
                elif tile in (11, 12):
                    platforms.append((x * 8 - 4 + 32, y * 8 + 32, 0x80 if tile == 11 else 0))
                elif tile in (26, 28):
                    fruit = (x * 8 + 32, y * 8 + 32, 1 if tile == 28 else 2)
                elif tile == 8:
                    key = (x * 8 + 32, y * 8 + 32)
                elif tile == 20:
                    chest = (x * 8 - 4 + 32, y * 8 + 32)
                elif tile in (86, 96, 118):
                    special = (tile, x * 8 + 32, y * 8 + 32)
                elif tile == 64:
                    wall = (x, y)
        blocks = [
            (tile, x * 8 + 32, y * 8 + 32)
            for x in range(16) for y in range(16)
            for tile in [self.cart.room(room)[y * 16 + x]]
            if tile in (SPRING, BALLOON, FALL_FLOOR)
        ]
        if len(blocks) > 16 or sum(b[0] == BALLOON for b in blocks) > 6:
            raise ValueError(f"room {room} has too many springs, balloons, or floors")
        # The key order of ITEMRESET in src/items.asm.
        items = (*(fruit or (0, 0, 0))[2:], *key, *chest, *special)
        return spawn, platforms, (fruit or (0, 0))[:2], wall or (255, 255), items, blocks

    def tile(self, number) -> list[list[int]]:
        """TVC colours of a tile that becomes part of the background."""
        rows = self.sprite(number)
        if number in (23, 24, 25, *BIG_CHEST):
            rows = [[BLACK if v == 1 else v for v in row] for row in rows]
        if any(v == 1 for row in rows for v in row):
            raise ValueError(f"tile {number} uses the reserved cloud colour")
        return rows

    def bank(self, maps, used) -> tuple[bytes, dict[str, int]]:
        """Return the contents of U2 and the addresses in it."""
        data = bytearray().join(maps)
        lists = []
        for room in self.rooms:
            spawn, platforms, fruit, wall, items, blocks = self.objects(room)
            values = [*spawn, *fruit, *wall, *items]
            if len(values) != PLATFORMS_AT:
                raise ValueError("wrong object list")
            values.append(len(platforms))
            values += [v for platform in platforms for v in platform]
            values += [len(blocks), *(v for block in blocks for v in block)]
            if len(values) > OBJECT_LIST:
                raise ValueError(f"room {room} has too many objects")
            lists.append(bytes(values))
        addresses = {"ROOMS": BANK, "ROOMOBJ": BANK + len(data)}
        place = BANK + len(data) + 2 * len(lists)
        for values in lists:
            data += place.to_bytes(2, "little")
            place += len(values)
        data += b"".join(lists)
        addresses["TILES"] = BANK + len(data)
        for tile in used:
            for row in self.tile(tile):
                data += bytes(pixel_pair(row[x], row[x + 1]) for x in range(0, 8, 2))
        addresses["BALLOONT"] = addresses["TILES"] + 32 * used.index(BALLOON)
        addresses["STRINGT"] = addresses["TILES"] + 32 * used.index(STRINGS[0])
        addresses["TITLEPIC"] = BANK + len(data)  # packed twice, but it stays small
        data += pack(bytes(
            pixel_pair(self.palette[row[x]], self.palette[row[x + 1]])
            for row in title_pixels(self.cart) for x in range(0, 128, 2)
        ))
        sounds = [sound.convert(self.cart, number) for number in sound.USED]
        addresses["SOUNDS"] = BANK + len(data)
        place = BANK + len(data) + 2 * len(sounds)
        for values in sounds:
            data += place.to_bytes(2, "little")
            place += len(values)
        data += b"".join(sounds)
        addresses["TITLEBUF"] = BANK + len(data)  # written by the game
        if len(data) + TITLE_BUFFER > 0x4000:
            raise ValueError("U2 is full")
        addresses["BANKEND"] = BANK + len(data)
        return bytes(data), addresses

    def convert(self) -> str:
        cart, emit = self.cart, self.lines
        maps = [cart.room(room) for room in self.rooms]
        # map() only draws tiles with a layer flag; flag 0 marks object tiles.
        used = sorted(
            {t for m in maps for t in m if cart.flags[t] & 0x0E}
            | {*FAKE_WALL, *BIG_CHEST, *BLOCKS, *STRINGS, BALLOON}
        )
        index = [0] * 256
        for i, tile in enumerate(used):
            if tile not in (*STRINGS, BALLOON):  # not drawn as map tiles
                index[tile] = i + 1
        bank, addresses = self.bank(maps, used)
        emit += [f"{name} EQU {address}" for name, address in addresses.items()]
        emit.append(f"NROOMS EQU {len(maps)}")
        emit.append(f"NPLATAT EQU {PLATFORMS_AT}")
        emit.append(f"SNDLEN EQU {sound.BUFFER}")
        emit += [f"SFX{number} EQU {i}" for i, number in enumerate(sound.USED)]
        emit.append(f"MSGLEN EQU {len(MESSAGE)}")
        emit.append(f"BLACK2 EQU {pixel_pair(BLACK, BLACK)}")
        for name, colour in (("RED", 8), ("WHITE", 7), ("GREEN", 11)):
            value = self.palette[colour]
            emit.append(f"HAIR{name} EQU {pixel_pair(value, value)}")
        reds = {c for n in range(1, 8) for row in cart.sprite(n) for c in row
                if self.palette[c] == self.palette[8]}
        if reds != {8}:
            raise ValueError("the hair colour is not unique in the player's sprites")
        self.label("MSGTEXT")
        emit += _db(MESSAGE.encode())
        self.label("GLYPHS")  # from "-" to "Z": 15 dots, first in the high bit
        for code in range(ord("-"), ord("Z") + 1):
            dots = FONT.get(chr(code), "").replace(" ", "")
            emit.append(f"        DW {sum(1 << 15 - i for i, d in enumerate(dots) if d == '#')}")
        self.label("TILEIDX")
        emit += _db(index)
        self.label("TILEATTR")
        emit += _db(f & 0x13 | EXTRA_BITS.get(t, 0) for t, f in enumerate(cart.flags))

        player = [
            (self.sprite(n, flip, {8: 12} if blue else None), 0, 0)
            for blue in (False, True) for flip in (False, True) for n in range(1, 8)
        ]
        self.table("PLSPR", player, compiled=False)
        big, small = ".###. ##### ##### ##### .###.", ".#. ### .#."
        self.table("HAIRSPR", [
            image for colour in (8, 12, 7, 11)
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
        self.table("KEYSPR", [
            (self.sprite(n, flip), 0, 0) for flip in (False, True) for n in (8, 9, 10)
        ], compiled=False)
        self.table("CHESTSPR", [(self.sprite(20), 0, 0)], compiled=False)
        self.table("FLAGSPR", [(self.sprite(n), 0, 0) for n in (118, 119, 120)], compiled=False)
        self.table("ORBSPR", [(self.sprite(102), 0, 0)], compiled=False)
        self.table("DOTSPR", [(self.shape(".#. ### .#.", 7), -1, -1)], compiled=False)
        rows = [" ".join(FONT[c].split()[y] for c in "1000").replace(" ", ".") for y in range(5)]
        self.table("LIFESPR", [
            (self.shape(" ".join(rows), colour), 0, 0) for colour in (7, 8)
        ], compiled=False)
        self.label("SINT")  # PICO-8 sin() is inverted
        emit += _db(round(-127 * math.sin(i * math.pi / 128)) for i in range(256))
        # Last, because it may lie where the clouds are counted later.
        self.label("PACKED")
        emit += _db(pack(bank))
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
