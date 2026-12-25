#!/usr/bin/env python3
"""Build-time Amstrad CPC map graphics for the Laser Squad TVC port.

The CPC release keeps pre-coloured mode 1 tiles whose byte layout is the TVC
GRAPHICS 4 layout, so its tiles are copied unchanged. Each derived Gxx file
holds a tile table plus three lookup pages used by the TVC tile renderer.
"""

from __future__ import annotations

from pathlib import Path

from graphics import (
    LARGE_DESCRIPTOR_ADDR,
    LARGE_GLYPH_COUNT,
    LARGE_HIGH_SIZE,
    LARGE_LOW_SIZE,
    LARGE_NATIVE_SIZE,
    LARGE_SOURCE_ADDR,
    SCENARIO_ADDR,
    SLOT_PATTERNS,
    colorize_native,
    convert_large_glyph,
)


TILE_SIZE = 64
LOW_TILES = LARGE_LOW_SIZE // TILE_SIZE          # 89 tiles at 2880H
MAX_TILES = 171                                 # CPC table size
TEMP_DESCRIPTOR_ADDR = 0xE65F
TEMP_DESCRIPTOR_COUNT = 160
# 6D10H rewrites the glyph of E65FH descriptor (5D26H), the current unit,
# which A2B3H numbers 8CH-9FH. The other E65FH entries never change.
UNIT_DESCRIPTORS = range(0x8C, 0xA0)

# Lookup pages in the high native range (4000H-57FFH). Tiles 89-170 end at
# 547FH; each page is indexed by the low byte only.
HIGH_RUN = 0x4000
PALETTE_RUN = 0x5480        # four TVC palette bytes for ports 60H-63H
MAP_COLUMN_RUN = 0x5500     # E79FH descriptor -> tile
TEMP_COLUMN_RUN = 0x5600    # E65FH descriptor -> tile, or USE_GLYPH
GLYPH_MAP_RUN = 0x5700      # live Spectrum glyph -> tile, or RAW_GLYPH
USE_GLYPH = 0xFE
RAW_GLYPH = 0xFF
# A temp-column value for a unit descriptor: as USE_GLYPH, but the drawn tile
# has pens 1 and 3 swapped (TVC_COPY_LARGE_SWAPPED). A derived scenario uses
# it for a unit kind whose CPC sprites are all another kind's, where only the
# Spectrum attribute told the two sides apart.
USE_GLYPH_SWAP = 0xFD

# CPC scenario blocks are Spectrum-style turbo blocks: flag, data, XOR
# checksum. The custom loader stores bytes downward from the end address, so
# the payload is reversed; every scenario loads at 6369H. Side A carries 64H
# and 65H, Side B 66H, 68H, and 69H.
CPC_SCENARIO_ADDR = 0x6369
CPC_TEMP_COLUMN_ADDR = 0x93FF
CPC_MAP_COLUMN_ADDR = 0x949F
CPC_TILE_ADDR = 0x953F
CPC_PALETTE_ADDR = 0x644E   # Gate Array colours for pens 1-3; pen 0 is black

# 6D10H picks a unit's live glyph from (B71EH)[8 * (B71CH)[kind + weapon] +
# facing]. Both pointers and tables are in the scenario block, and the CPC
# block holds the same table with CPC tile numbers.
UNIT_ROWS_POINTER = 0xB71C
UNIT_GLYPHS_POINTER = 0xB71E

# 83A6H draws a dying unit's last three frames with 60AFH from a 4-byte
# record per unit kind at (B720H): an attribute, then three glyphs. The CPC
# block holds the same table with CPC tile numbers (its attribute bytes may
# differ). Some frames appear nowhere else, such as the body (glyph 114) in
# The Cyber Hordes and Paradise Valley.
DEATH_FRAMES_POINTER = 0xB720
DEATH_RECORD_SIZE = 4
DEATH_RECORD_COUNT = 8

# Other glyphs drawn straight through 60AFH: 7F98H plays the FFH-terminated
# ring sequence at B64EH, 8371H alternates the hit glyphs at B653H and B654H,
# and 6436H draws the framed box, glyph AFH.
RING_GLYPHS_ADDR = 0xB64E
RING_GLYPHS_MAX = 8
HIT_GLYPH_ADDR = 0xB653
BOX_GLYPH = 0xAF

# Map values below 6EH have a 12-byte record at (B726H); byte 8 is the door
# type (1 closed, 2 open, 3 locked) and byte 9 the value after OPEN/CLOSE.
DOOR_RECORDS_POINTER = 0xB726
DOOR_RECORD_SIZE = 12
DOOR_RECORD_COUNT = 0x6E
DOOR_CLOSED = 1
DOOR_OPEN = 2

# Fixed CPC hardware colour -> TVC palette byte (bit 6 intensity, 4 green,
# 2 red, 0 blue). The scenario 1 choices (pink -> bright red, pastel magenta
# -> bright magenta) were picked by the user; pastel blue and cyan keep their
# hue for scenario 2. Other colours are matched per scenario by tvc_palette.
CPC_TO_TVC_COLOR = {
    0x54: 0x00,  # black
    0x47: 0x44,  # pink -> bright red
    0x4F: 0x45,  # pastel magenta -> bright magenta
    0x4B: 0x55,  # bright white
    0x5F: 0x41,  # pastel blue -> bright blue
    0x46: 0x11,  # cyan (half-level teal) -> dim cyan
}
DEFAULT_PALETTE = bytes((0x00, 0x44, 0x45, 0x55))

# Spectrum ink -> palette slot for the fixed black/red/magenta/white palette,
# matching how the CPC release colours the same screens.
INK_SLOTS = (0, 2, 1, 1, 2, 2, 3, 3)

# Largest lit-pixel difference accepted when matching a Spectrum glyph to a
# CPC tile for raw 60AFH callers and live unit sprites.
GLYPH_MATCH_LIMIT = 16

# Largest mean lit-pixel difference over an 8-glyph row of the CPC unit table
# before the row is rejected. Some CPC scenarios reuse the tile numbers of a
# weapon they do not draw (scenario 2's dagger rows name explosion and door
# tiles); those rows average over 60, the rows that hold real sprites under 35.
UNIT_ROW_LIMIT = 48


def read_cdt_blocks(path: Path) -> list[bytes]:
    """Return the data of each TZX/CDT standard or turbo data block."""
    data = path.read_bytes()
    if not data.startswith(b"ZXTape!\x1a"):
        raise ValueError(f"{path.name} is not a TZX/CDT image")
    offset = 10
    blocks = []
    while offset < len(data):
        block_id = data[offset]
        if block_id == 0x10:
            length = int.from_bytes(data[offset + 3:offset + 5], "little")
            start = offset + 5
        elif block_id == 0x11:
            length = int.from_bytes(data[offset + 16:offset + 19], "little")
            start = offset + 19
        elif block_id == 0x20:
            offset += 3
            continue
        elif block_id == 0x30:
            offset += 2 + data[offset + 1]
            continue
        else:
            raise ValueError(f"unsupported CDT block {block_id:02X}H")
        blocks.append(data[start:start + length])
        offset = start + length
    return blocks


def read_cpc_scenario(paths: list[Path], flag: int) -> bytes | None:
    """Return the memory image of the scenario block with this flag, if present."""
    for block in (block for path in paths for block in read_cdt_blocks(path)):
        if not block or block[0] != flag:
            continue
        checksum = 0
        for value in block[:-1]:
            checksum ^= value
        if checksum != block[-1]:
            raise ValueError(f"CPC scenario {flag:02X}H checksum mismatch")
        return block[1:-1][::-1]
    return None


def _spectrum_glyph(scenario: bytes, glyph: int) -> bytes:
    start = LARGE_SOURCE_ADDR - SCENARIO_ADDR + glyph * 32
    return scenario[start:start + 32]


def _spectrum_mask(glyph: bytes) -> list[int]:
    rows = []
    for top in (0, 16):
        for row in range(8):
            rows.append((glyph[top + row] << 8) | glyph[top + 8 + row])
    return rows


def _native_mask(tile: bytes) -> list[int]:
    rows = []
    for line in range(16):
        value = 0
        for byte in tile[line * 4:line * 4 + 4]:
            value = (value << 4) | ((byte | (byte >> 4)) & 0x0F)
        rows.append(value)
    return rows


def _mask_distance(left: list[int], right: list[int]) -> int:
    return sum((a ^ b).bit_count() for a, b in zip(left, right))


def _background_masks(tile: bytes) -> list[list[int]]:
    """Return the tile's shape against each pen taken as its background.

    Most CPC sprites are drawn on pen 0, but some fill their background with
    another pen: Paradise Valley's Water Dweller is pen 3 on pen 2 water.
    """
    masks = []
    for background in range(4):
        rows = []
        for line in range(16):
            value = 0
            for byte in tile[line * 4:line * 4 + 4]:
                for pixel in range(4):
                    pen = (byte >> (7 - pixel)) & 1 | ((byte >> (3 - pixel)) & 1) << 1
                    value = value << 1 | (pen != background)
            rows.append(value)
        masks.append(rows)
    return masks


def _shape_distance(glyph: list[int], masks: list[list[int]]) -> int:
    """Lit-pixel distance from a Spectrum glyph to a tile on its best background."""
    return min(_mask_distance(glyph, mask) for mask in masks)


def _accepted_unit_rows(
    scenario: bytes, table: bytes, cpc_table: bytes, tiles: list[bytes],
) -> list[tuple[int, int]]:
    """Return (glyph, CPC tile) pairs from unit table rows that draw the same sprites."""
    pairs = []
    for row in range(0, len(table), 8):
        row_pairs = [
            (glyph, tile)
            for glyph, tile in zip(table[row:row + 8], cpc_table[row:row + 8])
            if 0 < tile < MAX_TILES
        ]
        distance = sum(
            _shape_distance(_spectrum_mask(_spectrum_glyph(scenario, glyph)),
                            _background_masks(tiles[tile]))
            for glyph, tile in row_pairs
        )
        if row_pairs and distance <= UNIT_ROW_LIMIT * len(row_pairs):
            pairs.extend(row_pairs)
    return pairs


def _death_frames(scenario: bytes) -> bytes:
    """Return the (B720H) table of dying-unit attributes and frame glyphs."""
    pointer = DEATH_FRAMES_POINTER - SCENARIO_ADDR
    start = int.from_bytes(scenario[pointer:pointer + 2], "little") - SCENARIO_ADDR
    return scenario[start:start + DEATH_RECORD_SIZE * DEATH_RECORD_COUNT]


def _direct_glyphs(scenario: bytes) -> list[int]:
    """Return glyphs the engine draws straight through 60AFH, most visible first.

    The death frames (83A6H) come first, by kind, then the hit glyphs at
    B653H/B654H (8371H), glyph AFH (6436H), and the ring sequence at B64EH
    (7F98H), which is single-coloured white either way.
    """
    def byte(address: int) -> int:
        return scenario[address - SCENARIO_ADDR]

    frames = _death_frames(scenario)
    glyphs = [glyph for index, glyph in enumerate(frames) if index % DEATH_RECORD_SIZE]
    glyphs += [byte(HIT_GLYPH_ADDR), byte(HIT_GLYPH_ADDR + 1), BOX_GLYPH]
    for address in range(RING_GLYPHS_ADDR, RING_GLYPHS_ADDR + RING_GLYPHS_MAX):
        if byte(address) == 0xFF:
            break
        glyphs.append(byte(address))
    return list(dict.fromkeys(
        glyph for glyph in glyphs
        if 0 < glyph < LARGE_GLYPH_COUNT and any(_spectrum_glyph(scenario, glyph))
    ))


def _cpc_death_frames(cpc: bytes, table: bytes) -> bytes | None:
    """Find the CPC copy of the death frame table, matching the glyph bytes only."""
    frames = [index for index in range(len(table)) if index % DEATH_RECORD_SIZE]

    def score(offset: int) -> int:
        return sum(cpc[offset + index] == table[index] for index in frames)

    best = max(range(len(cpc) - len(table) + 1), key=score)
    if score(best) < len(frames) * 3 // 4:
        return None
    return cpc[best:best + len(table)]


def _descriptors(scenario: bytes, address: int, count: int) -> list[tuple[int, int]]:
    start = address - SCENARIO_ADDR
    table = scenario[start:start + count * 2]
    return [(table[index * 2], table[index * 2 + 1]) for index in range(count)]


def _unit_table(scenario: bytes) -> bytes:
    """Return the unit glyph rows that 6D10H indexes through B71CH/B71EH."""
    def word(address: int) -> int:
        offset = address - SCENARIO_ADDR
        return scenario[offset] | scenario[offset + 1] << 8

    rows_addr, glyphs_addr = word(UNIT_ROWS_POINTER), word(UNIT_GLYPHS_POINTER)
    rows = scenario[rows_addr - SCENARIO_ADDR:glyphs_addr - SCENARIO_ADDR]
    start = glyphs_addr - SCENARIO_ADDR
    return scenario[start:start + (max(rows) + 1) * 8]


# The 20 unit records at D39FH (A2B3H numbers them 8CH-9FH, like their
# E65FH descriptors). Byte 0 selects the unit's 32-entry block of B71CH rows,
# rotated right three times (6D10H).
UNIT_RECORD_ADDR = 0xD39F
UNIT_RECORD_SIZE = 0x28


def _unit_kinds(scenario: bytes) -> dict[int, tuple[set[int], list[int], list[int]]]:
    """Return {kind: (attributes, unit descriptors, reachable glyphs)}.

    A unit's glyphs come from the B71CH rows of its kind, one per in-use
    object type (6D10H). Rows past the end of a fan scenario's row table hold
    other data; a row counts only when all eight glyphs are drawable.
    """
    def byte(address: int) -> int:
        return scenario[address - SCENARIO_ADDR]

    def word(address: int) -> int:
        return byte(address) | byte(address + 1) << 8

    rows_addr, glyphs_addr = word(UNIT_ROWS_POINTER), word(UNIT_GLYPHS_POINTER)
    kinds: dict[int, tuple[set[int], list[int], list[int]]] = {}
    for index, descriptor in enumerate(UNIT_DESCRIPTORS):
        kind = byte(UNIT_RECORD_ADDR + index * UNIT_RECORD_SIZE)
        attributes, descriptors, glyphs = kinds.setdefault(kind, (set(), [], []))
        attributes.add(byte(TEMP_DESCRIPTOR_ADDR + 2 * descriptor))
        descriptors.append(descriptor)
        if len(descriptors) > 1:
            continue
        base = ((kind >> 3) | (kind << 5)) & 0xFF
        for offset in range(32):
            row = byte(rows_addr + base + offset)
            row_glyphs = [byte(glyphs_addr + row * 8 + facing) for facing in range(8)]
            if all(0 < glyph < LARGE_GLYPH_COUNT for glyph in row_glyphs):
                glyphs.extend(glyph for glyph in row_glyphs if glyph not in glyphs)
    return dict(sorted(kinds.items()))


def _tile_pens(tile: bytes) -> list[int]:
    """Return the pixel count of each pen 0-3 in a native tile."""
    counts = [0, 0, 0, 0]
    for value in tile:
        for bit in range(4):
            counts[(value >> (7 - bit) & 1) | (value >> (3 - bit) & 1) << 1] += 1
    return counts


def _cpc_unit_table(cpc: bytes, table: bytes) -> bytes:
    """Find the CPC copy of the unit glyph table, which names CPC tiles."""
    best = max(
        range(len(cpc) - len(table) + 1),
        key=lambda offset: sum(
            a == b for a, b in zip(cpc[offset:offset + len(table)], table)),
    )
    found = cpc[best:best + len(table)]
    if sum(a == b for a, b in zip(found, table)) < len(table) * 3 // 4:
        raise ValueError("CPC scenario has no matching unit glyph table")
    return found


def _door_toggles(scenario: bytes) -> dict[int, tuple[int, int]]:
    """Return {map value: (door type, value after OPEN/CLOSE)} for doors."""
    pointer = DOOR_RECORDS_POINTER - SCENARIO_ADDR
    offset = int.from_bytes(scenario[pointer:pointer + 2], "little") - SCENARIO_ADDR
    doors = {}
    for value in range(DOOR_RECORD_COUNT):
        record = scenario[offset + value * DOOR_RECORD_SIZE:][:DOOR_RECORD_SIZE]
        if record[8] in (DOOR_CLOSED, DOOR_OPEN):
            doors[value] = record[8], record[9]
    return doors


def _fill_door_tiles(scenario: bytes, temp_cpc: bytes) -> bytes:
    """Give door states the CPC never names a tile for one of a twin door.

    The CPC column has 0 for some door states the Spectrum logic still
    reaches; scenario 1's sliding door closes from 95 to 44, and only the
    other door's closed state (104) has a tile. A state takes the tile of a
    door state of the same type whose toggle target draws the same CPC tile.
    """
    doors = _door_toggles(scenario)
    result = bytearray(temp_cpc)
    for value, (kind, target) in doors.items():
        if temp_cpc[value] or not temp_cpc[target]:
            continue
        twins = [
            temp_cpc[other]
            for other, (other_kind, other_target) in doors.items()
            if other != value and other_kind == kind and temp_cpc[other]
            and temp_cpc[other_target] == temp_cpc[target]
        ]
        if twins:
            result[value] = twins[0]
    return bytes(result)


def _colorize(native: bytes, attribute: int) -> bytes:
    ink = INK_SLOTS[attribute & 7]
    paper = INK_SLOTS[(attribute >> 3) & 7]
    if paper and ink == paper:
        ink = 0
    delta = SLOT_PATTERNS[ink] ^ SLOT_PATTERNS[paper]
    return bytes(SLOT_PATTERNS[paper] ^ (value & delta) for value in native)


def _glyph_map(
    scenario: bytes,
    tiles: list[bytes],
    pairs: list[tuple[int, int]],
    unit_pairs: dict[int, int],
    unit_glyphs: set[int],
) -> bytes:
    """Map each Spectrum glyph to a tile for raw draws and live unit glyphs.

    A unit glyph takes the tile the CPC unit table names for it. Otherwise
    prefer the tile the CPC descriptor columns pair with that glyph (its own
    number first), then the closest lit-pixel shape. A unit glyph without a
    CPC sprite takes the closest shape at any distance rather than the raw
    converter, so it stays a coloured CPC soldier.
    """
    masks = [_native_mask(tile) for tile in tiles]
    result = bytearray([RAW_GLYPH] * 256)
    result[0] = 0
    for glyph in range(1, LARGE_GLYPH_COUNT):
        source = _spectrum_mask(_spectrum_glyph(scenario, glyph))
        if not any(source):
            result[glyph] = 0
            continue
        if glyph in unit_pairs:
            result[glyph] = unit_pairs[glyph]
            continue
        paired = [tile for spectrum, tile in pairs if spectrum == glyph and tile]
        if paired:
            result[glyph] = glyph if glyph in paired else max(
                set(paired), key=lambda tile: (paired.count(tile), -tile)
            )
            continue
        best = None
        for tile, mask in enumerate(masks):
            if tile == 0:
                continue
            distance = _mask_distance(source, mask)
            key = (distance, tile != glyph, tile)
            if best is None or key < best[0]:
                best = (key, tile)
        if best and (best[0][0] <= GLYPH_MATCH_LIMIT or glyph in unit_glyphs):
            result[glyph] = best[1]
    return bytes(result)


def _cpc_rgb(color: int) -> tuple[int, int, int]:
    """Return the 0/1/2 channel levels of a CPC Gate Array hardware colour."""
    firmware = (
        13, 13, 19, 25, 1, 7, 10, 16, 7, 25, 24, 26, 6, 8, 15, 17,
        1, 19, 18, 20, 0, 2, 9, 11, 4, 22, 21, 23, 3, 5, 12, 14,
    )[color & 0x1F]
    return firmware // 3 % 3, firmware // 9, firmware % 3  # red, green, blue


def _tvc_rgb(byte: int) -> tuple[int, int, int]:
    level = 0xFF if byte & 0x40 else 0x7F
    return tuple(level if byte & bit else 0 for bit in (0x04, 0x10, 0x01))


# The 15 non-black TVC colours.
TVC_COLORS = tuple(
    intensity | green | red | blue
    for intensity in (0x00, 0x40) for green in (0x00, 0x10)
    for red in (0x00, 0x04) for blue in (0x00, 0x01)
    if green | red | blue
) + (0x40,)


def _distance(color: int, byte: int) -> int:
    """Squared RGB distance between a CPC and a TVC colour. Unweighted, so
    hue wins over brightness (olive maps to dim yellow, not grey)."""
    cpc = tuple((0, 0x80, 0xFF)[level] for level in _cpc_rgb(color))
    return sum((a - b) ** 2 for a, b in zip(cpc, _tvc_rgb(byte)))


def tvc_palette(colors: bytes) -> bytes:
    """Map CPC pens 1-3 to distinct TVC colours; pen 0 stays black.

    Fixed mappings come from CPC_TO_TVC_COLOR; the remaining pens take the
    combination of unused colours with the smallest total distance.
    """
    fixed = [CPC_TO_TVC_COLOR.get(color) for color in colors]
    free = [index for index, value in enumerate(fixed) if value is None]
    used = {0x00} | {value for value in fixed if value is not None}
    best = None

    def search(position, chosen, cost):
        nonlocal best
        if position == len(free):
            if best is None or cost < best[0]:
                best = (cost, list(chosen))
            return
        color = colors[free[position]]
        for byte in TVC_COLORS:
            if byte not in used and byte not in chosen:
                search(position + 1, chosen + [byte], cost + _distance(color, byte))

    search(0, [], 0)
    for index, byte in zip(free, best[1]):
        fixed[index] = byte
    return bytes([0x00] + fixed)


def cpc_palette(cpc: bytes) -> bytes:
    start = CPC_PALETTE_ADDR - CPC_SCENARIO_ADDR
    return tvc_palette(cpc[start:start + 3])


def cpc_tile_set(
    scenario: bytes, cpc: bytes, derived_units: bytes | None = None,
    derived_frames: dict[int, int] | None = None,
) -> tuple[list[bytes], bytes, bytes, bytes]:
    """Use the CPC tiles and lookup columns for one scenario.

    derived_units marks a block from derive_cpc_scenario and gives its unit
    table. Unit sprites without a CPC match then stay on the raw converter,
    which colours them with their live team attribute, instead of borrowing
    the closest CPC soldier. derived_frames gives the donor's tiles for
    glyphs drawn straight through 60AFH.
    """
    def cpc_bytes(address: int, size: int) -> bytes:
        start = address - CPC_SCENARIO_ADDR
        return cpc[start:start + size]

    tiles = [bytes(TILE_SIZE)] + [
        cpc_bytes(CPC_TILE_ADDR + tile * TILE_SIZE, TILE_SIZE)
        for tile in range(1, MAX_TILES)
    ]
    map_column = cpc_bytes(CPC_MAP_COLUMN_ADDR, LARGE_GLYPH_COUNT)
    temp_cpc = _fill_door_tiles(
        scenario, cpc_bytes(CPC_TEMP_COLUMN_ADDR, TEMP_DESCRIPTOR_COUNT))

    # The CPC copy of the scenario must describe the same map as the
    # Spectrum one; most descriptor glyphs keep their numbers.
    spectrum_map = [glyph for _, glyph in _descriptors(
        scenario, LARGE_DESCRIPTOR_ADDR, LARGE_GLYPH_COUNT)]
    same = sum(1 for a, b in zip(spectrum_map, map_column) if a == b)
    if derived_units is None and same < LARGE_GLYPH_COUNT * 3 // 4:
        raise ValueError("CPC scenario does not match the Spectrum descriptors")

    temp_glyphs = [glyph for _, glyph in _descriptors(
        scenario, TEMP_DESCRIPTOR_ADDR, TEMP_DESCRIPTOR_COUNT)]
    pairs = [
        (glyph, tile)
        for glyph, tile in zip(spectrum_map + temp_glyphs, map_column + temp_cpc)
        if tile < MAX_TILES
    ]
    units = _unit_table(scenario)
    if derived_units is None:
        cpc_units = _cpc_unit_table(cpc, units)
    else:
        cpc_units = derived_units
        unit_slots = set(range(LARGE_GLYPH_COUNT + UNIT_DESCRIPTORS.start,
                               LARGE_GLYPH_COUNT + UNIT_DESCRIPTORS.stop))
        pairs = [
            (glyph, tile)
            for index, (glyph, tile) in enumerate(
                zip(spectrum_map + temp_glyphs, map_column + temp_cpc))
            if tile < MAX_TILES and index not in unit_slots
        ]
    unit_pairs = dict(_accepted_unit_rows(scenario, units, cpc_units, tiles))
    glyph_map = _glyph_map(
        scenario, tiles, pairs, unit_pairs,
        set(units) if derived_units is None else set(unit_pairs),
    )
    if derived_units is None:
        # Death frames that nothing else names would fall to the raw
        # converter; take the frame the CPC's own table draws. Frames pair by
        # position, so no shape check: the CPC redrew the body (114), and
        # scenario 1's kind 2 dies in CPC sparks (139-141) instead of the
        # Spectrum's crumbling figure (the user's choice).
        frames = _death_frames(scenario)
        cpc_frames = _cpc_death_frames(cpc, frames)
        if cpc_frames is not None:
            glyph_map = bytearray(glyph_map)
            for index, (glyph, tile) in enumerate(zip(frames, cpc_frames)):
                if (index % DEATH_RECORD_SIZE and glyph < LARGE_GLYPH_COUNT
                        and glyph_map[glyph] == RAW_GLYPH and 0 < tile < MAX_TILES):
                    glyph_map[glyph] = tile
            glyph_map = bytes(glyph_map)
    else:
        glyph_map = bytes(
            RAW_GLYPH if glyph in units and glyph not in unit_pairs
            and value not in (0, RAW_GLYPH) else value
            for glyph, value in enumerate(glyph_map)
        )
        # Direct draws take the donor's tile; unit glyphs keep the rule above.
        glyph_map = bytes(
            derived_frames[glyph]
            if derived_frames and glyph in derived_frames and glyph not in units
            else value
            for glyph, value in enumerate(glyph_map)
        )
        # A kind whose CPC sprites are all an earlier kind's, with another
        # Spectrum attribute, would look the same as that kind: in The Melter
        # Squad the player's cyan kind 3 shares the yellow kind 0 enemy's
        # red and white sprites. Draw it with pens 1 and 3 swapped (white
        # body, red trim).
        swapped: set[int] = set()
        kind_tiles: list[tuple[set[int], set[int]]] = []
        for attributes, descriptors, glyphs in _unit_kinds(scenario).values():
            drawn = {glyph_map[glyph] for glyph in glyphs
                     if 0 < glyph_map[glyph] < MAX_TILES}
            if drawn and any(drawn <= earlier and attributes != earlier_attributes
                             for earlier_attributes, earlier in kind_tiles):
                swapped.update(descriptors)
            kind_tiles.append((attributes, drawn))
        temp_cpc = bytes(
            (USE_GLYPH_SWAP if index in swapped else USE_GLYPH)
            if index in UNIT_DESCRIPTORS else tile
            for index, tile in enumerate(temp_cpc)
        )
    # Entries past the CPC table (scenario 2's 171) follow the glyph map. In
    # E65FH, 6D10H also rewrites unit glyphs at run time: an entry whose static
    # CPC tile is what its glyph maps to follows those writes.
    map_column = bytes(
        USE_GLYPH if tile >= MAX_TILES else tile for tile in map_column
    )
    temp_column = bytes(
        tile if tile == USE_GLYPH_SWAP
        else USE_GLYPH if tile >= MAX_TILES or glyph_map[glyph] == tile else tile
        for glyph, tile in zip(temp_glyphs, temp_cpc)
    )
    return tiles, map_column, temp_column, glyph_map


def _donor_tiles(scenario: bytes, cpc: bytes):
    """Return CPC tiles keyed by Spectrum bitmap: (exact, loose, units).

    exact maps (bitmap, attribute) and loose maps bitmap alone from the
    descriptor columns; units maps bitmap from validated unit table rows.
    """
    def cpc_bytes(address: int, size: int) -> bytes:
        start = address - CPC_SCENARIO_ADDR
        return cpc[start:start + size]

    exact: dict[tuple[bytes, int], int] = {}
    loose: dict[bytes, dict[int, int]] = {}
    columns = (
        (LARGE_DESCRIPTOR_ADDR, LARGE_GLYPH_COUNT,
         cpc_bytes(CPC_MAP_COLUMN_ADDR, LARGE_GLYPH_COUNT), ()),
        (TEMP_DESCRIPTOR_ADDR, TEMP_DESCRIPTOR_COUNT,
         _fill_door_tiles(scenario, cpc_bytes(CPC_TEMP_COLUMN_ADDR, TEMP_DESCRIPTOR_COUNT)),
         UNIT_DESCRIPTORS),
    )
    for address, count, column, skipped in columns:
        for index, ((attribute, glyph), tile) in enumerate(
                zip(_descriptors(scenario, address, count), column)):
            if index in skipped or not 0 < tile < MAX_TILES or glyph >= LARGE_GLYPH_COUNT:
                continue
            bitmap = _spectrum_glyph(scenario, glyph)
            if not any(bitmap):
                continue
            exact.setdefault((bitmap, attribute), tile)
            counts = loose.setdefault(bitmap, {})
            counts[tile] = counts.get(tile, 0) + 1

    tiles = [bytes(TILE_SIZE)] + [
        cpc_bytes(CPC_TILE_ADDR + tile * TILE_SIZE, TILE_SIZE)
        for tile in range(1, MAX_TILES)
    ]
    table = _unit_table(scenario)
    cpc_units = _cpc_unit_table(cpc, table)
    units: dict[bytes, int] = {}
    for glyph, tile in _accepted_unit_rows(scenario, table, cpc_units, tiles):
        units.setdefault(_spectrum_glyph(scenario, glyph), tile)
    loose_best = {
        bitmap: max(counts, key=lambda tile: (counts[tile], -tile))
        for bitmap, counts in loose.items()
    }
    return exact, loose_best, units


def derive_cpc_scenario(
    scenario: bytes, donors: dict[int, tuple[bytes, bytes]],
) -> tuple[bytes, bytes, dict[int, int], int, int]:
    """Build a CPC-style scenario block for a scenario with no CPC release.

    The donor is the CPC scenario that shares the most glyph bitmaps. A
    glyph drawn by a donor descriptor takes its CPC tile (same attribute
    first); a unit glyph takes the donor's CPC soldier. Every other glyph is
    converted from the Spectrum bitmap with the INK_SLOTS colours and placed
    in a tile slot the scenario does not use, its own glyph number when free.
    Returns (block, CPC unit table, direct-draw glyph tiles, donor ID,
    converted tile count).
    """
    def used_bitmaps(source: bytes) -> list[bytes]:
        result = []
        for address, count in ((LARGE_DESCRIPTOR_ADDR, LARGE_GLYPH_COUNT),
                               (TEMP_DESCRIPTOR_ADDR, TEMP_DESCRIPTOR_COUNT)):
            for _attribute, glyph in _descriptors(source, address, count):
                if glyph < LARGE_GLYPH_COUNT and any(_spectrum_glyph(source, glyph)):
                    result.append(_spectrum_glyph(source, glyph))
        return result

    wanted = set(used_bitmaps(scenario))
    lookups = {
        donor_id: _donor_tiles(donor, cpc) for donor_id, (donor, cpc) in donors.items()
    }
    donor_id = max(
        lookups,
        key=lambda key: (sum(bitmap in lookups[key][1] for bitmap in wanted), -key),
    )
    exact, loose, unit_tiles = lookups[donor_id]
    donor_cpc = donors[donor_id][1]

    new_tiles: dict[bytes, list[int]] = {}

    def tile_for(attribute: int, glyph: int) -> int | tuple[bytes, int]:
        if glyph >= LARGE_GLYPH_COUNT:
            return 0
        bitmap = _spectrum_glyph(scenario, glyph)
        if not any(bitmap):
            return 0
        if (bitmap, attribute) in exact:
            return exact[(bitmap, attribute)]
        if bitmap in loose:
            return loose[bitmap]
        tile = _colorize(convert_large_glyph(bitmap), attribute)
        if not any(tile):
            return 0
        new_tiles.setdefault(tile, []).append(glyph)
        return tile, glyph

    map_column = [
        tile_for(attribute, glyph)
        for attribute, glyph in _descriptors(scenario, LARGE_DESCRIPTOR_ADDR, LARGE_GLYPH_COUNT)
    ]
    temp_column = [
        0 if index in UNIT_DESCRIPTORS else tile_for(attribute, glyph)
        for index, (attribute, glyph) in enumerate(
            _descriptors(scenario, TEMP_DESCRIPTOR_ADDR, TEMP_DESCRIPTOR_COUNT))
    ]
    units = bytes(
        unit_tiles.get(_spectrum_glyph(scenario, glyph), 0)
        for glyph in _unit_table(scenario)
    )

    # Glyphs drawn straight through 60AFH (death frames, hit glyphs, the
    # framed box, rings) take the tile the donor draws for the same bitmap,
    # and those slots stay out of the free list. Before, converted tiles
    # could overwrite them: Dead City, The Assassins 2 and Hostile Takeover
    # drew the dying soldier's body in the raw converter's white. Glyphs a
    # descriptor or unit row also names are left out (filler death records
    # of absent kinds name terrain glyphs). The 171-tile table is nearly
    # full for scenarios on the 64H tiles, so tiles are reserved in
    # _direct_glyphs order while the converted tiles still fit. The rest use
    # the raw converter rather than a shape match, which would find a
    # converted tile (the first ring matched a filled pen-2 dot); the CPC
    # rings are pen 3 on black, which is what the raw converter draws.
    def direct_only(source: bytes) -> list[int]:
        named = {glyph for _attribute, glyph in _descriptors(
            source, LARGE_DESCRIPTOR_ADDR, LARGE_GLYPH_COUNT)}
        named |= {glyph for _attribute, glyph in _descriptors(
            source, TEMP_DESCRIPTOR_ADDR, TEMP_DESCRIPTOR_COUNT)}
        named |= set(_unit_table(source))
        return [glyph for glyph in _direct_glyphs(source) if glyph not in named]

    donor_scenario = donors[donor_id][0]
    donor_map = cpc_tile_set(donor_scenario, donor_cpc)[3]
    donor_bitmaps: dict[bytes, int] = {}
    for glyph in direct_only(donor_scenario):
        if 0 < donor_map[glyph] < MAX_TILES:
            donor_bitmaps.setdefault(_spectrum_glyph(donor_scenario, glyph), donor_map[glyph])

    used = {tile for tile in map_column + temp_column if isinstance(tile, int)}
    used |= set(units)
    frames: dict[int, int] = {}
    for glyph in direct_only(scenario):
        tile = donor_bitmaps.get(_spectrum_glyph(scenario, glyph))
        if tile is None:
            continue
        if tile not in used:
            if sum(slot not in used for slot in range(1, MAX_TILES)) <= len(new_tiles):
                frames[glyph] = RAW_GLYPH
                continue
            used.add(tile)
        frames[glyph] = tile
    free = [tile for tile in range(1, MAX_TILES) if tile not in used]
    slots: dict[bytes, int] = {}
    for tile, glyphs in new_tiles.items():
        preferred = [glyph for glyph in glyphs if glyph in free]
        slot = preferred[0] if preferred else (free[0] if free else None)
        if slot is None:
            raise ValueError("derived CPC scenario needs more than 171 tiles")
        free.remove(slot)
        slots[tile] = slot

    def resolve(tile) -> int:
        return slots[tile[0]] if isinstance(tile, tuple) else tile

    # A unit kind drawn with donor CPC sprites can have sprites the donor
    # lacks, such as The Melter Squad's armed kind 2. The raw converter would
    # draw those in the unit's Spectrum attribute (white there), unlike the
    # kind's other sprites. Convert them in the kind's main CPC pen into free
    # slots instead; without a free slot, take the kind's closest CPC sprite.
    def donor_tile(tile: int) -> bytes:
        start = CPC_TILE_ADDR - CPC_SCENARIO_ADDR + tile * TILE_SIZE
        return donor_cpc[start:start + TILE_SIZE]

    table = _unit_table(scenario)
    units = bytearray(units)
    unit_slots: dict[bytes, int] = {}
    for _attributes, _unit_descriptors, glyphs in _unit_kinds(scenario).values():
        tiled = {
            glyph: unit_tiles[_spectrum_glyph(scenario, glyph)] for glyph in glyphs
            if _spectrum_glyph(scenario, glyph) in unit_tiles
        }
        missing = [glyph for glyph in glyphs if glyph not in tiled
                   and any(_spectrum_glyph(scenario, glyph))]
        if not tiled or not missing:
            continue
        pens = [sum(_tile_pens(donor_tile(tile))[pen] for tile in set(tiled.values()))
                for pen in range(4)]
        pen = max(range(1, 4), key=lambda slot: pens[slot])
        for glyph in missing:
            bitmap = _spectrum_glyph(scenario, glyph)
            tile = colorize_native(convert_large_glyph(bitmap), pen)
            if tile in unit_slots:
                slot = unit_slots[tile]
            elif free:
                slot = unit_slots[tile] = free.pop(0)
            else:
                mask = _spectrum_mask(bitmap)
                slot = min(set(tiled.values()), key=lambda candidate: (
                    _shape_distance(mask, _background_masks(donor_tile(candidate))),
                    candidate))
            for index, value in enumerate(table):
                if value == glyph:
                    units[index] = slot
    units = bytes(units)

    block = bytearray(donor_cpc)

    def put(address: int, data: bytes):
        start = address - CPC_SCENARIO_ADDR
        block[start:start + len(data)] = data

    put(CPC_MAP_COLUMN_ADDR, bytes(resolve(tile) for tile in map_column))
    put(CPC_TEMP_COLUMN_ADDR, bytes(resolve(tile) for tile in temp_column))
    for tile, slot in {**slots, **unit_slots}.items():
        put(CPC_TILE_ADDR + slot * TILE_SIZE, tile)
    return bytes(block), units, frames, donor_id, len(slots) + len(unit_slots)


def spectrum_tile_set(scenario: bytes) -> tuple[list[bytes], bytes, bytes, bytes]:
    """Fixed-palette Spectrum tiles for scenarios without CPC media.

    E79FH and the fixed E65FH entries get pre-coloured tiles. The unit
    entries, whose glyph 6D10H rewrites, and any entry left without a tile
    slot use the raw converter, which colours the live glyph exactly.
    """
    tiles = [bytes(TILE_SIZE)]
    index: dict[bytes, int] = {}

    def tile_for(attribute: int, glyph: int, full: int | None = None) -> int:
        # Laser Platoon leaves descriptors 176, 177, 180, and 181 as FFH/FFH,
        # past the 185-glyph source table; treat such entries as blank.
        if glyph >= LARGE_GLYPH_COUNT:
            return 0
        tile = _colorize(convert_large_glyph(_spectrum_glyph(scenario, glyph)), attribute)
        if not any(tile):
            return 0
        if tile not in index:
            if len(tiles) >= MAX_TILES:
                if full is not None:
                    return full
                raise ValueError("Spectrum fallback needs more than 171 tiles")
            index[tile] = len(tiles)
            tiles.append(tile)
        return index[tile]

    map_column = bytes(
        tile_for(attribute, glyph)
        for attribute, glyph in _descriptors(
            scenario, LARGE_DESCRIPTOR_ADDR, LARGE_GLYPH_COUNT)
    )
    temp_column = bytes(
        USE_GLYPH if descriptor in UNIT_DESCRIPTORS
        else tile_for(attribute, glyph, full=USE_GLYPH)
        for descriptor, (attribute, glyph) in enumerate(_descriptors(
            scenario, TEMP_DESCRIPTOR_ADDR, TEMP_DESCRIPTOR_COUNT))
    )
    glyph_map = bytes([0] + [RAW_GLYPH] * 255)
    while len(tiles) < MAX_TILES:
        tiles.append(bytes(TILE_SIZE))
    return tiles, map_column, temp_column, glyph_map


def build_native_graphics(
    scenario: bytes, cpc: bytes | None, derived_units: bytes | None = None,
    derived_frames: dict[int, int] | None = None,
) -> tuple[bytes, bytes]:
    """Return the U0 low and U1 high images loaded from one Gxx file."""
    if cpc is None:
        tiles, map_column, temp_column, glyph_map = spectrum_tile_set(scenario)
        palette = DEFAULT_PALETTE
    else:
        tiles, map_column, temp_column, glyph_map = cpc_tile_set(
            scenario, cpc, derived_units, derived_frames)
        palette = cpc_palette(cpc)
    if len(tiles) != MAX_TILES or any(len(tile) != TILE_SIZE for tile in tiles):
        raise ValueError("unexpected tile table shape")
    low = b"".join(tiles[:LOW_TILES])
    high = bytearray(LARGE_HIGH_SIZE)
    tiles_high = b"".join(tiles[LOW_TILES:])
    high[:len(tiles_high)] = tiles_high
    if HIGH_RUN + len(tiles_high) > PALETTE_RUN:
        raise ValueError("high tiles overlap the lookup pages")
    for run, page in (
        (PALETTE_RUN, palette),
        (MAP_COLUMN_RUN, map_column),
        (TEMP_COLUMN_RUN, temp_column),
        (GLYPH_MAP_RUN, glyph_map),
    ):
        offset = run - HIGH_RUN
        high[offset:offset + len(page)] = page
    if len(low) != LARGE_LOW_SIZE or len(high) != LARGE_HIGH_SIZE:
        raise ValueError("unexpected native graphics split")
    if len(low) + len(high) != LARGE_NATIVE_SIZE:
        raise ValueError("unexpected native graphics size")
    return low, bytes(high)


# The CPC loading screen is Side A's 16 KiB flag-FFH block, stored reversed
# like the scenarios, in mode 0 (160 x 200, 16 pens). The preceding loader
# block (flag 16H) sets the pens from 16 firmware colours that follow its
# 27-byte firmware -> hardware colour table.
CPC_SCREEN_FLAG = 0xFF
CPC_SCREEN_SIZE = 0x4000
CPC_SCREEN_LOADER_FLAG = 0x16
CPC_FIRMWARE_TO_HARDWARE = bytes.fromhex("1404151c181d0c050d1606171e001f0e070f1202131a191b0a030b")

# Loading-screen firmware colour -> TVC colour byte, picked by eye against the
# CPC display: the pastel-yellow ground becomes bright yellow, pink bright
# magenta, sky blue bright blue, and orange dim yellow.
CPC_FIRMWARE_TO_TVC = {
    0: 0x00,   # black
    2: 0x01,   # bright blue -> dim blue
    3: 0x04,   # red -> dim red
    6: 0x44,   # bright red
    10: 0x11,  # cyan -> dim cyan
    11: 0x41,  # sky blue -> bright blue
    15: 0x14,  # orange -> dim yellow
    16: 0x45,  # pink -> bright magenta
    20: 0x51,  # bright cyan
    22: 0x15,  # pastel green -> dim white (unused pen)
    24: 0x54,  # bright yellow
    25: 0x54,  # pastel yellow -> bright yellow
    26: 0x55,  # bright white
}

# The TVC shows the picture on the port's 192-line paper with the CRTC line
# widened to 80 bytes (160 16-colour pixels). Lines 0-2 hold only the top of
# the moon and lines 195-199 only ground, so those eight are dropped.
LOADING_SCREEN_TOP = 3
LOADING_SCREEN_LINES = 192
LOADING_SCREEN_BYTES_PER_LINE = 80
LOADING_SCREEN_SIZE = 0x3C00

# TVC addition, worded by the user: designed and programmed by Julian Gollop,
# (C) 1988 Target Games, published by Blade Software. It is drawn in black on
# the empty ground, in three blocks between the soldiers' feet. The letters
# follow the picture's own 3 x 4 capitals; the digits need a fifth row, above
# the line. Positions are (x, displayed line, text).
LOADING_CREDIT = (
    (6, 170, "DESIGNED AND"),
    (6, 176, "PROGRAMMED"),
    (6, 182, "BY JULIAN"),
    (6, 188, "GOLLOP"),
    (64, 178, "(C) 1988"),
    (64, 183, "TARGET"),
    (64, 188, "GAMES"),
    (107, 176, "PUBLISHED"),
    (107, 182, "BY BLADE"),
    (107, 188, "SOFTWARE"),
)
LOADING_CREDIT_INK = 0x00
LOADING_CREDIT_GROUND = {0x54, 0x55}   # the letters may only cover these
LOADING_CREDIT_FONT = {
    "A": ("###", "# #", "###", "# #"),
    "B": ("## ", "###", "# #", "###"),
    "C": ("###", "#  ", "#  ", "###"),
    "D": ("## ", "# #", "# #", "## "),
    "E": ("###", "## ", "#  ", "###"),
    "F": ("###", "## ", "#  ", "#  "),
    "G": ("###", "#  ", "# #", "###"),
    "H": ("# #", "###", "# #", "# #"),
    "I": ("#", "#", "#", "#"),
    "J": ("  #", "  #", "# #", "###"),
    "L": ("# ", "# ", "# ", "##"),
    "M": ("#####", "# # #", "# # #", "# # #"),
    "N": ("###", "# #", "# #", "# #"),
    "O": ("###", "# #", "# #", "###"),
    "P": ("###", "# #", "###", "#  "),
    "R": ("###", "# #", "## ", "# #"),
    "S": ("###", "#  ", " ##", "###"),
    "T": ("###", " # ", " # ", " # "),
    "U": ("# #", "# #", "# #", "###"),
    "W": ("# # #", "# # #", "# # #", "#####"),
    "Y": ("# #", "# #", " # ", " # "),
    "1": ("#", "#", "#", "#", "#"),
    "8": ("###", "# #", "###", "# #", "###"),
    "9": ("###", "# #", "###", "  #", "###"),
    "(": (" #", "# ", "# ", " #"),
    ")": ("# ", " #", " #", "# "),
    " ": (" ", " ", " ", " "),
}


def _cpc_flag_block(paths: list[Path], flag: int, checked: bool = True) -> bytes:
    """Return the data of the first block with this flag. The loader block
    does not carry an XOR checksum; the tapes themselves are SHA-verified."""
    for block in (block for path in paths for block in read_cdt_blocks(path)):
        if block and block[0] == flag:
            if not checked:
                return block[1:]
            checksum = 0
            for value in block[:-1]:
                checksum ^= value
            if checksum != block[-1]:
                raise ValueError(f"CPC block {flag:02X}H checksum mismatch")
            return block[1:-1]
    raise ValueError(f"CPC block {flag:02X}H not found")


def _loading_screen_address(column: int, line: int) -> int:
    """Return the VID0 offset of a byte column and displayed line."""
    address = (line // 4) * LOADING_SCREEN_BYTES_PER_LINE + column
    return (line % 4) << 6 | address & 0x3F | (address & 0xFC0) << 2


def _draw_loading_credit(image: bytearray) -> None:
    for x, top, text in LOADING_CREDIT:
        for letter in text:
            glyph = LOADING_CREDIT_FONT[letter]
            for row, pixels in enumerate(glyph):
                for offset, pixel in enumerate(pixels):
                    if pixel != "#":
                        continue
                    column, odd = divmod(x + offset, 2)
                    vram = _loading_screen_address(column, top + 4 - len(glyph) + row)
                    shift = 0 if odd else 1
                    if image[vram] >> shift & 0x55 not in LOADING_CREDIT_GROUND:
                        raise ValueError("loading-screen credit covers the picture")
                    image[vram] &= ~(0x55 << shift) & 0xFF
                    image[vram] |= LOADING_CREDIT_INK << shift
            x += len(glyph[0]) + 1


def cpc_loading_screen(paths: list[Path]) -> bytes:
    """Return the VID0 image (0000H-3BFFH) of the CPC loading screen for the
    TVC 16-colour mode with CRTC R1=80 and R6=48, with LOADING_CREDIT added.

    The TVC wires VRAM bits 0-5 to MA0-5, bits 6-7 to RA0-1, and bits 8-13 to
    MA6-11, so with 80-byte lines each byte lands at a computed address.
    """
    screen = _cpc_flag_block(paths, CPC_SCREEN_FLAG)[::-1]
    if len(screen) != CPC_SCREEN_SIZE:
        raise ValueError("unexpected CPC loading screen size")
    loader = _cpc_flag_block(paths, CPC_SCREEN_LOADER_FLAG, checked=False)
    table = loader.find(CPC_FIRMWARE_TO_HARDWARE)
    if table < 0:
        raise ValueError("CPC loading-screen pens not found")
    pens = loader[table + len(CPC_FIRMWARE_TO_HARDWARE):][:16]
    colors = [CPC_FIRMWARE_TO_TVC[pen] for pen in pens]
    image = bytearray(LOADING_SCREEN_SIZE)
    for line in range(LOADING_SCREEN_LINES):
        source_line = LOADING_SCREEN_TOP + line
        source = (source_line // 8) * 80 + (source_line % 8) * 0x800
        for column, byte in enumerate(screen[source:source + 80]):
            # Mode 0: left pixel bits 7,3,5,1 and right pixel bits 6,2,4,0,
            # each listed from pen bit 0 to bit 3.
            left = (byte >> 7 & 1) | (byte >> 2 & 2) | (byte >> 3 & 4) | (byte << 2 & 8)
            byte <<= 1
            right = (byte >> 7 & 1) | (byte >> 2 & 2) | (byte >> 3 & 4) | (byte << 2 & 8)
            vram = _loading_screen_address(column, line)
            # TVC 16-colour byte: left pixel IGRB in bits 7,5,3,1, right in 6,4,2,0.
            image[vram] = colors[left] << 1 | colors[right]
    _draw_loading_credit(image)
    return bytes(image)
