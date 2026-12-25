#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Clean-build and smoke-check the Laser Squad TVC disk image."""

from __future__ import annotations

from pathlib import Path
import re
import sys
import tempfile


PORT_ROOT = Path(__file__).resolve().parent
REPO_ROOT = PORT_ROOT.parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import build as laser_build
from graphics import (
    FONT_NATIVE_SIZE,
    LARGE_DESCRIPTOR_ADDR,
    LARGE_DESCRIPTOR_SIZE,
    LARGE_GLYPH_COUNT,
    LARGE_HIGH_SIZE,
    LARGE_LOW_SIZE,
    LARGE_SOURCE_ADDR,
    LARGE_SOURCE_SIZE,
    SCENARIO_ADDR,
    convert_bitmap_byte,
    convert_large_glyph,
    extract_main_font,
)
import cpc_graphics
from media import read_tap_block_data, read_tvc_cas, read_z80_memory, sha256_file
from rtvc import parse_rtvc_toml, run_tool


EXPECTED_PATCHED_CAS = {
    "LOADER.CAS": ("lasersqd_loader.cas", "88f4f164c4b53242f8b12d1efbd5b6bdae006339a6bd1d9d50f049f7db207e31"),
    "LS1.CAS": ("lasersqd_ls_7530_tvc.cas", "c26c56cda91ac602156082f7bd6209a87112be81ce17affdf5bdc683f8f82e32"),
    "LS2.CAS": ("lasersqd_lscode_5e28_tvc.cas", "1b80a5cd844bce03a25a87a1633989d8ef2dd6fd345fcf0ca4376cc6f4ba805c"),
}

EXPECTED_PATCHED_SIZES = {
    "LOADER.CAS": 4048,
    "LS1.CAS": 18016,
    "LS2.CAS": 22665,
}

# Translated speaker writes in LS2: TVC port 06H with amplitude 0 (81H) or 15
# (BDH). The only OUT (FEH) left are in the replaced entry and tape loader.
EXPECTED_SOUND_PATCHES = {
    0x8F47: bytes.fromhex("3ebdd306"),
    0x8F52: bytes.fromhex("3e81d306"),
    0x8F5D: bytes.fromhex("cd14b6"),
    0x94E0: bytes.fromhex("cd14b6"),
    0xB5BD: bytes.fromhex("81"),
    0xB5F3: bytes.fromhex("ee3c"),
    0xB5F8: bytes.fromhex("d306"),
    0xB614: bytes.fromhex("ed5fe6103e8128023ebdd306c9"),
}
UNREACHABLE_SPECTRUM_SPEAKER_WRITES = [0x5E37, 0xB1A5]

# One palette for every screen, initially scenario 1's CPC pens: black, bright
# red, bright magenta, and bright white. Spectrum inks map as the CPC colours
# them. Each Gxx file carries its scenario's own palette at 5480H.
EXPECTED_PALETTES = bytes((0x00, 0x44, 0x45, 0x55))
# Expected TVC palettes and the CPC Gate Array pens they come from, per scenario.
EXPECTED_SCENARIO_PALETTES = {
    "G64": (bytes((0x47, 0x4F, 0x4B)), bytes((0x00, 0x44, 0x45, 0x55))),  # pink, pastel magenta, white
    "G65": (bytes((0x5F, 0x46, 0x4B)), bytes((0x00, 0x41, 0x11, 0x55))),  # pastel blue, cyan, white
    "G66": (bytes((0x4E, 0x4C, 0x4A)), bytes((0x00, 0x14, 0x44, 0x54))),  # orange, bright red, bright yellow
    "G68": (bytes((0x4E, 0x5E, 0x4A)), bytes((0x00, 0x44, 0x14, 0x54))),  # orange, yellow, bright yellow
    "G69": (bytes((0x4F, 0x5F, 0x4B)), bytes((0x00, 0x45, 0x41, 0x55))),  # pastel magenta, pastel blue, white
}
# E65FH door states whose CPC column is 0 but the Spectrum logic reaches:
# scenario 1's sliding door closes from 95 to 44, drawn as the closed double
# door (tile 43) like its twin 104.
EXPECTED_DOOR_TILES = {"G64": {0x2C: 43}}
# Unit descriptors drawn with pens 1 and 3 swapped (FDH): The Melter Squad's
# player kind 3 shares the kind 0 enemy's CPC sprites.
EXPECTED_SWAPPED_UNITS = {"G6E": {0x8E, 0x8F, 0x90, 0x99, 0x9A, 0x9B, 0x9C, 0x9D, 0x9E}}
EXPECTED_INK_PALETTE_MAPS = bytes((0, 2, 1, 1, 2, 2, 3, 3) * 7)
REFERENCE_SLOT_BYTES = (0x00, 0xF0, 0x0F, 0xFF)


def reference_bitmap_byte(value):
    """Encode one row independently, one pixel and plane pair at a time."""
    output = bytearray(2)
    for pixel in range(8):
        if value & (0x80 >> pixel):
            output[pixel // 4] |= 0x88 >> (pixel % 4)
    return bytes(output)


def reference_spectrum_tile(scenario, attribute, glyph):
    """Convert one Spectrum glyph to fixed-palette native bytes independently."""
    if glyph >= LARGE_GLYPH_COUNT:
        return bytes(64)        # unused descriptor past the glyph table
    source_start = LARGE_SOURCE_ADDR - SCENARIO_ADDR + glyph * 32
    source = scenario[source_start:source_start + 32]
    ink = EXPECTED_INK_PALETTE_MAPS[attribute & 7]
    paper = EXPECTED_INK_PALETTE_MAPS[(attribute >> 3) & 7]
    if paper and ink == paper:
        ink = 0
    output = bytearray()
    for left, right in ((0, 8), (16, 24)):
        for row in range(8):
            for value in (source[left + row], source[right + row]):
                for mask in reference_bitmap_byte(value):
                    output.append(
                        (REFERENCE_SLOT_BYTES[ink] & mask)
                        | (REFERENCE_SLOT_BYTES[paper] & ~mask & 0xFF)
                    )
    return bytes(output)


def check_native_graphics(block_name, scenario, cpc, payload, derived=None):
    """Check a Gxx file against the CPC tape or the Spectrum source.

    derived is (palette key, CPC unit table) for a block built by
    derive_cpc_scenario; cpc is then that derived block.
    """
    low = payload[:LARGE_LOW_SIZE]
    high = payload[LARGE_LOW_SIZE:]

    def tile(number):
        if number < 89:
            return low[number * 64:number * 64 + 64]
        return high[(number - 89) * 64:(number - 89) * 64 + 64]

    palette = high[0x1480:0x1484]
    map_column = high[0x1500:0x1500 + LARGE_GLYPH_COUNT]
    temp_column = high[0x1600:0x1600 + 160]
    glyph_map = high[0x1700:0x1800]
    descriptors = scenario[
        LARGE_DESCRIPTOR_ADDR - SCENARIO_ADDR:
        LARGE_DESCRIPTOR_ADDR - SCENARIO_ADDR + LARGE_DESCRIPTOR_SIZE
    ]
    temp = scenario[0xE65F - SCENARIO_ADDR:0xE65F - SCENARIO_ADDR + 320]
    if any(value != 0xFF and value >= 171 for value in glyph_map):
        raise ValueError(f"{block_name}.CAS glyph map references a missing tile")
    if tile(0) != bytes(64):
        raise ValueError(f"{block_name}.CAS tile 0 is not blank")

    if cpc is None:
        for descriptor in range(LARGE_GLYPH_COUNT):
            attribute, glyph = descriptors[descriptor * 2:descriptor * 2 + 2]
            expected = reference_spectrum_tile(scenario, attribute, glyph)
            if tile(map_column[descriptor]) != expected:
                raise ValueError(
                    f"{block_name}.CAS descriptor {descriptor:02X}H differs"
                )
        for descriptor in range(160):
            attribute, glyph = temp[descriptor * 2:descriptor * 2 + 2]
            if descriptor in range(0x8C, 0xA0):
                if temp_column[descriptor] != 0xFE:
                    raise ValueError(
                        f"{block_name}.CAS unit E65FH {descriptor:02X}H is not live"
                    )
            elif tile(temp_column[descriptor]) != reference_spectrum_tile(
                scenario, attribute, glyph
            ):
                raise ValueError(f"{block_name}.CAS E65FH {descriptor:02X}H differs")
        if glyph_map != bytes([0] + [0xFF] * 255):
            raise ValueError(f"{block_name}.CAS fallback glyph map is not raw")
        if palette != EXPECTED_PALETTES:
            raise ValueError(f"{block_name}.CAS fallback palette differs")
        return "Spectrum"

    def cpc_bytes(address, size):
        return cpc[address - 0x6369:address - 0x6369 + size]

    palette_key = derived[0] if derived else block_name
    donor_tiles = derived[1] if derived else set()
    expected_pens, expected_palette = EXPECTED_SCENARIO_PALETTES[palette_key]
    if cpc_bytes(0x644E, 3) != expected_pens:
        raise ValueError(f"{block_name} CPC pens differ from the recorded tape")
    if palette != expected_palette:
        raise ValueError(f"{block_name}.CAS palette differs from the CPC pens")

    door_column = bytearray(cpc_bytes(0x93FF, 160))
    if derived:
        swapped = EXPECTED_SWAPPED_UNITS.get(block_name, set())
        for descriptor in range(0x8C, 0xA0):
            expected = 0xFD if descriptor in swapped else 0xFE
            if temp_column[descriptor] != expected:
                raise ValueError(
                    f"{block_name}.CAS unit E65FH {descriptor:02X}H is not live"
                )
            temp_column = temp_column[:descriptor] + b"\xfe" + temp_column[descriptor + 1:]
            door_column[descriptor] = 0xFE
    for descriptor, door_tile in EXPECTED_DOOR_TILES.get(block_name, {}).items():
        if door_column[descriptor] != 0:
            raise ValueError(f"{block_name} CPC E65FH {descriptor:02X}H is not blank")
        door_column[descriptor] = door_tile
    for column, source_column, count, name in (
        (map_column, cpc_bytes(0x949F, LARGE_GLYPH_COUNT), LARGE_GLYPH_COUNT, "E79FH"),
        (temp_column, door_column, 160, "E65FH"),
    ):
        for descriptor in range(count):
            value = column[descriptor]
            source = source_column[descriptor]
            if source == 0xFE and name == "E65FH" and derived:
                continue
            if value < 0xFE:
                if value != source:
                    raise ValueError(f"{block_name}.CAS {name} {descriptor:02X}H differs")
            elif value == 0xFE and source < 171:
                live = temp[descriptor * 2 + 1] if name == "E65FH" else None
                if live is None or glyph_map[live] != source:
                    raise ValueError(
                        f"{block_name}.CAS {name} {descriptor:02X}H defers wrongly"
                    )
            elif value != 0xFE:
                raise ValueError(f"{block_name}.CAS {name} {descriptor:02X}H is invalid")
    for number in range(1, 171):
        if tile(number) != cpc_bytes(0x953F + number * 64, 64):
            raise ValueError(f"{block_name}.CAS tile {number} differs from the CPC tape")
    if derived:
        # Every descriptor tile is either the donor's CPC tile or the
        # Spectrum glyph converted with the fixed ink slots.
        for address, count, column in (
            (LARGE_DESCRIPTOR_ADDR, LARGE_GLYPH_COUNT, map_column),
            (0xE65F, 160, temp_column),
        ):
            start = address - SCENARIO_ADDR
            for descriptor in range(count):
                if address == 0xE65F and descriptor in range(0x8C, 0xA0):
                    continue
                attribute, glyph = scenario[start + descriptor * 2:start + descriptor * 2 + 2]
                value = column[descriptor]
                drawn = tile(value) if value < 0xFE else (
                    tile(glyph_map[glyph]) if glyph_map[glyph] != 0xFF else None)
                spectrum = reference_spectrum_tile(scenario, attribute, glyph)
                if drawn is None or not any(spectrum) and any(drawn):
                    raise ValueError(f"{block_name}.CAS {address:04X}H {descriptor:02X}H is unresolved")
                if drawn == spectrum or not any(spectrum):
                    continue
                if drawn not in donor_tiles:
                    raise ValueError(f"{block_name}.CAS {address:04X}H {descriptor:02X}H is neither CPC nor converted")
        return f"CPC {palette_key} + converted"
    return "CPC"


# Address of the JP Z that fix_computer_loop replaces, per scenario block.
EXPECTED_COMPUTER_LOOP_SITES = {
    0x64: 0xBA2D, 0x65: 0xBA1C, 0x66: 0xBA34, 0x68: 0xBA85, 0x69: 0xBA5F,
    0x6A: 0xBA30, 0x6B: 0xBA30, 0x6C: 0xBA2D, 0x6D: 0xBA1C, 0x6E: 0xBA2D,
    0x6F: 0xBA2D, 0x70: 0xBA2D, 0x71: 0xBA1C,
}


def fixed_computer_loop(scenario_id, payload):
    """Return the payload with the loop fix, checked against its known site."""
    fixed = laser_build.fix_computer_loop(scenario_id, payload)
    site = EXPECTED_COMPUTER_LOOP_SITES[scenario_id] - 0xB621
    if fixed != payload[:site] + b"\x28\x04\x00" + payload[site + 3:]:
        raise ValueError(f"{scenario_id:02X}H loop fix changed unexpected bytes")
    return fixed


# Address of the RET that fix_stacked_units replaces, per scenario block.
EXPECTED_STACKED_UNIT_SITES = {
    0x64: 0xBBB0, 0x65: 0xBB9F, 0x66: 0xBBB7, 0x6C: 0xBBB0, 0x6D: 0xBB9F,
    0x6E: 0xBBB0, 0x6F: 0xBBB0, 0x70: 0xBBB0, 0x71: 0xBB9F,
}


def fixed_stacked_units(scenario_id, payload):
    """Return the payload with the stacked-unit fix, checked at its known site."""
    fixed = laser_build.fix_stacked_units(scenario_id, payload)
    site = EXPECTED_STACKED_UNIT_SITES[scenario_id] - 0xB621
    expected = bytearray(payload)
    expected[site - 4] = 0x05
    expected[site:site + 13] = bytes.fromhex("18682a3e5d7ecdf767fd7e083d")
    if fixed != expected:
        raise ValueError(f"{scenario_id:02X}H stacked-unit fix changed unexpected bytes")
    return fixed


# Address of the lookup result that fix_first_waypoint sets, per scenario block.
EXPECTED_WAYPOINT_RESULTS = {
    0x64: 0xBD5E, 0x65: 0xBD4D, 0x66: 0xBD65, 0x68: 0xBDC3, 0x69: 0xBDD5,
    0x6A: 0xBD6D, 0x6B: 0xBD67, 0x6C: 0xBD5E, 0x6D: 0xBD4D, 0x6E: 0xBD5E,
    0x6F: 0xBD5E, 0x70: 0xBD5E, 0x71: 0xBD4D,
}

# The Stardrive overwrites 6F60H-6F62H. LOADER.CAS must put these engine bytes
# back after each scenario load: LD HL,A730H / LD (6F60H),HL / LD HL,6F62H /
# LD (HL),77H / RET.
ENGINE_RESTORE_ADDR = 0x6F60
ENGINE_RESTORE_BYTES = bytes.fromhex("30a777")
ENGINE_RESTORE_CODE = bytes.fromhex("2130a722606f21626f3677c9")


def fixed_first_waypoint(scenario_id, payload):
    """Return the payload with the waypoint fix, checked at its known address."""
    fixed = laser_build.fix_first_waypoint(scenario_id, payload)
    result = EXPECTED_WAYPOINT_RESULTS[scenario_id] - 0xB621
    if fixed != payload[:result] + b"\x01" + payload[result + 1:]:
        raise ValueError(f"{scenario_id:02X}H waypoint fix changed unexpected bytes")
    return fixed


def scenario_sources():
    """Return {block ID: (payload from the original media, source label)}."""
    source_tap = PORT_ROOT / "sources" / "LASERSQD.TAP"
    sources = {
        scenario_id: (
            fixed_computer_loop(scenario_id, read_tap_block_data(source_tap, block_index)),
            f"TAP block {block_index}",
        )
        for scenario_id, (block_index, _flag) in laser_build.TAP_SCENARIOS.items()
    }
    # Paradise Valley's step pointer at BCE1H starts at 5C0AH instead of 0000H.
    payload, origin = sources[0x69]
    fixed = laser_build.fix_step_pointer(payload)
    pointer = 0xBCE1 - 0xB621
    if fixed != payload[:pointer] + b"\x0A\x5C" + payload[pointer + 2:]:
        raise ValueError("69H step pointer fix changed unexpected bytes")
    sources[0x69] = (fixed, origin)
    for scenario_id in laser_build.TAP_SCENARIOS:
        if scenario_id in EXPECTED_STACKED_UNIT_SITES:
            payload, origin = sources[scenario_id]
            sources[scenario_id] = (fixed_stacked_units(scenario_id, payload), origin)
    for scenario_id, _title, snapshot in laser_build.fan_snapshots():
        payload = read_z80_memory(snapshot)[0xB621:]
        fixed = laser_build.fix_fan_spawns(scenario_id, payload)
        changed = sum(a != b for a, b in zip(payload, fixed))
        if changed != len(laser_build.FAN_SPAWN_FIXES.get(scenario_id, ())):
            raise ValueError(f"{snapshot.name} spawn fixes changed {changed} bytes")
        fixed = fixed_computer_loop(scenario_id, fixed)
        sources[scenario_id] = (fixed_stacked_units(scenario_id, fixed), snapshot.name)
    return {
        scenario_id: (fixed_first_waypoint(scenario_id, payload), origin)
        for scenario_id, (payload, origin) in sources.items()
    }


def check_intro(path: Path) -> int:
    """Check the intro's CAS and return its size on the disk."""
    cas = read_tvc_cas(path)
    if cas.file_type != 1 or not cas.auto_run or cas.load_address != 0x19EF:
        raise ValueError("INTRO.CAS has unexpected TVC metadata")
    stub = cas.payload[:0x1A30 - 0x19EF]
    if b'USR\x966704\x95' not in stub or b'\xe8"LOADER"\xff\x00' not in stub:
        raise ValueError("INTRO.CAS BASIC line does not USR(6704) and LOAD\"LOADER\"")
    if cas.payload[len(stub)] != 0xF3:
        raise ValueError("INTRO.CAS code does not start with DI at 1A30H")
    return 144 + len(cas.payload)


def expected_sizes(scenario_ids, intro_size):
    sizes = dict(EXPECTED_PATCHED_SIZES)
    sizes[laser_build.INTRO_DISK_NAME] = intro_size
    for scenario_id in scenario_ids:
        sizes[f"L{scenario_id:02X}.CAS"] = 144 + 0x49DF
        sizes[f"G{scenario_id:02X}.CAS"] = 144 + LARGE_LOW_SIZE + LARGE_HIGH_SIZE
    sizes["EXP.CAS"] = 144 + laser_build.EXPANSION_MENU_SIZE
    return sizes


def parse_directory(text: str):
    entries = {}
    for line in text.splitlines():
        match = re.fullmatch(r"(\S+)\s+(\d+)\s*", line)
        if match:
            entries[match.group(1)] = int(match.group(2))
    return entries


def verify():
    for value in range(0x100):
        if convert_bitmap_byte(value) != reference_bitmap_byte(value):
            raise ValueError(f"native row conversion failed for {value:02X}H")
    ordered_probe = bytes(range(32))
    expected_probe = bytearray()
    for left, right in ((0, 8), (16, 24)):
        for row in range(8):
            expected_probe.extend(reference_bitmap_byte(ordered_probe[left + row]))
            expected_probe.extend(reference_bitmap_byte(ordered_probe[right + row]))
    if convert_large_glyph(ordered_probe) != expected_probe:
        raise ValueError("large-glyph scanline ordering failed")

    with tempfile.TemporaryDirectory(prefix="laser-squad-verify-") as temporary:
        root = Path(temporary)
        build_dir = root / "build"
        dist_dir = root / "dist"
        disk = laser_build.build(build_dir, dist_dir)

        for disk_name, (build_name, expected_hash) in EXPECTED_PATCHED_CAS.items():
            path = build_dir / build_name
            actual = sha256_file(path)
            if actual != expected_hash:
                raise ValueError(
                    f"{disk_name} SHA-256 mismatch: "
                    f"expected {expected_hash}, found {actual}"
                )
            cas = read_tvc_cas(path)
            expected_file_type = 1 if disk_name == "LOADER.CAS" else 0
            if cas.file_type != expected_file_type:
                raise ValueError(f"{disk_name} has unexpected TVC file type")
            if cas.auto_run != (disk_name == "LOADER.CAS"):
                raise ValueError(f"{disk_name} has unexpected autorun metadata")
            if cas.load_address != 0x19EF:
                raise ValueError(f"{disk_name} has unexpected load address")

        source_tap = laser_build.SOURCES_DIR / "LASERSQD.TAP"
        lscode = read_tap_block_data(source_tap, 5)
        expected_font = extract_main_font(lscode)
        loader = read_tvc_cas(build_dir / "lasersqd_loader.cas")
        restore = ENGINE_RESTORE_ADDR - 0x5E28
        if lscode[restore:restore + 3] != ENGINE_RESTORE_BYTES:
            raise ValueError("engine bytes at 6F60H are not the ones the loader restores")
        if loader.payload.count(ENGINE_RESTORE_CODE) != 1:
            raise ValueError("LOADER.CAS does not restore the engine bytes at 6F60H")
        symbols = parse_rtvc_toml(
            build_dir / "lasersqd_loader_bootstrap.toml"
        )["symbols"]

        def loader_bytes(addr, length):
            """LOADER.CAS bytes that run at addr, inside a PHASE block or not."""
            for part in ("TVC_SUPPORT", "TVC_HIDDEN_CODE"):
                run = symbols[f"{part}_RUN"]
                if run <= addr < symbols[f"{part}_RUN_END"]:
                    addr += symbols[f"{part}_IMAGE"] - run
                    break
            offset = addr - loader.load_address
            return loader.payload[offset:offset + length]

        if loader_bytes(symbols["TVC_PALETTES"], len(EXPECTED_PALETTES)) != EXPECTED_PALETTES:
            raise ValueError("LOADER.CAS has unexpected TVC palette profiles")
        if loader_bytes(
            symbols["TVC_INK_PALETTE_MAPS"], len(EXPECTED_INK_PALETTE_MAPS)
        ) != EXPECTED_INK_PALETTE_MAPS:
            raise ValueError("LOADER.CAS has unexpected Spectrum ink maps")
        lscode_cas = read_tvc_cas(build_dir / "lasersqd_lscode_5e28_tvc.cas")

        def lscode_call(addr):
            offset = addr - 0x5E28
            return bytes(lscode_cas.payload[offset:offset + 3])

        def expected_call(name):
            target = symbols[name]
            return bytes((0xCD, target & 0xFF, target >> 8))

        def expected_jump(name):
            target = symbols[name]
            return bytes((0xC3, target & 0xFF, target >> 8))

        if lscode_call(0x875A) != expected_call("TVC_UNIT_INFO_SCREEN_CLEAR"):
            raise ValueError("LS2.CAS unit-information entry is not hooked")
        if lscode_call(0x8875) != expected_call("TVC_UNIT_INFO_SCREEN_EXIT"):
            raise ValueError("LS2.CAS unit-information exit is not hooked")
        if lscode_call(0xB1F7) != expected_call("TVC_MOVEMENT_SCREEN_CLEAR"):
            raise ValueError("LS2.CAS hidden-movement entry is not hooked")
        if symbols["TVC_UNIT_INFO_SCREEN_EXIT"] != symbols["TVC_FIRE_SCREEN_EXIT"]:
            raise ValueError("unit-information and firing exits must share restoration")
        game_keys = expected_jump("TVC_GAME_KEYS")
        for addr in (0xB0E8, 0xB0FD, 0xB117, 0xB136):
            if lscode_call(addr) != game_keys:
                raise ValueError(f"LS2.CAS control method at {addr:04X}H is not hooked")
        if lscode_call(0xB0AD) != expected_jump("TVC_CONTROLS_SKIP"):
            raise ValueError("LS2.CAS controls selector is not skipped")
        options_word = bytes(lscode_cas.payload[0xB070 - 0x5E28:0xB0AD - 0x5E28])
        if options_word != b"|1: SAVE GAME      /2: LOAD GAME      /3: VERIFY GAME       |":
            raise ValueError("LS2.CAS game-options word A9H differs")
        for addr, expected in EXPECTED_SOUND_PATCHES.items():
            offset = addr - 0x5E28
            if bytes(lscode_cas.payload[offset:offset + len(expected)]) != expected:
                raise ValueError(f"LS2.CAS speaker translation differs at {addr:04X}H")
        payload = lscode_cas.payload
        speaker_writes = [
            0x5E28 + i for i in range(len(payload) - 1)
            if payload[i] == 0xD3 and payload[i + 1] == 0xFE
        ]
        if speaker_writes != UNREACHABLE_SPECTRUM_SPEAKER_WRITES:
            raise ValueError(
                "LS2.CAS has untranslated OUT (FEH) at "
                + ", ".join(f"{a:04X}H" for a in speaker_writes)
            )
        save_entry = symbols["TVC_SAVELOAD"]
        if lscode_call(0xB15C) != bytes((0xC3, save_entry & 0xFF, save_entry >> 8)):
            raise ValueError("LS2.CAS save/load entry is not hooked")
        if loader_bytes(symbols["TVC_MULTILOAD"], 2) != b"\xfe\x68":
            raise ValueError("TVC_MULTILOAD does not offer the expansion menu for 68H")
        scenario_id = symbols["TVC_SCENARIO_ID"]
        if loader_bytes(symbols["TVC_MULTILOAD.ID"], 3) != bytes(
            (0x32, scenario_id & 0xFF, scenario_id >> 8)
        ):
            raise ValueError("TVC_MULTILOAD does not record the block ID in A")
        if loader_bytes(symbols["TVC_EXPANSION_NAME"], 4) != b"\x03EXP":
            raise ValueError("LOADER.CAS expansion menu is not EXP.CAS")

        menu = read_tvc_cas(build_dir / "exp.cas")
        menu_segment = parse_rtvc_toml(
            build_dir / "lasersqd_expansion_menu.toml"
        )["segments"][0]
        menu_code = bytes(menu_segment["bytes"])
        if menu.file_type != 0 or menu.auto_run or menu.load_address != 0x19EF:
            raise ValueError("EXP.CAS has unexpected TVC metadata")
        if len(menu.payload) != 0xC000 - 0xB621 or menu_segment["addr"] != 0xB621:
            raise ValueError("EXP.CAS does not fill B621H-BFFFH")
        if menu.payload[:len(menu_code)] != menu_code or any(
            menu.payload[len(menu_code):]
        ):
            raise ValueError("EXP.CAS does not match its assembled menu")
        key_scan = symbols["TVC_KEY_SCAN"]
        if bytes((0xCD, key_scan & 0xFF, key_scan >> 8)) not in menu_code:
            raise ValueError("EXP.CAS does not call TVC_KEY_SCAN")
        if bytes.fromhex("241c140c04030b131b23") not in menu_code:
            raise ValueError("EXP.CAS key table is not 1-9 and 0")
        if loader_bytes(symbols["TVC_SAVE_HEADER"], 16) != (
            b"\x00\x00\xdf\x49" + bytes(12)
        ):
            raise ValueError("LOADER.CAS save header is not a 49DFH data file")
        if loader_bytes(symbols["TVC_SAVE_NAME"], 5) != b"\x04SAVE":
            raise ValueError("LOADER.CAS save slot is not SAVE.CAS")
        if loader_bytes(symbols["TVC_NATIVE_FONT"], FONT_NATIVE_SIZE) != expected_font:
            raise ValueError("LOADER.CAS does not contain the converted main font")

        # The debugger copies of the PHASE blocks match the CAS bytes.
        for name, part in (
            ("lasersqd_tvc_support.toml", "TVC_SUPPORT"),
            ("lasersqd_tvc_hidden_video.toml", "TVC_HIDDEN_CODE"),
        ):
            segment = parse_rtvc_toml(build_dir / name)["segments"][0]
            run, run_end = symbols[f"{part}_RUN"], symbols[f"{part}_RUN_END"]
            if segment["addr"] != run:
                raise ValueError(f"{name} has an unexpected run address")
            if bytes(segment["bytes"]) != loader_bytes(run, run_end - run):
                raise ValueError(f"{name} does not match LOADER.CAS")

        scenarios = scenario_sources()
        expected_ids = {0x64, 0x65, 0x66, *range(0x68, 0x72)}
        if set(scenarios) != expected_ids:
            raise ValueError("scenario IDs are not 64H-66H and 68H-71H")
        scenario_files = 0
        for scenario_id, (payload, label) in scenarios.items():
            disk_name = f"L{scenario_id:02X}.CAS"
            cas = read_tvc_cas(build_dir / disk_name.lower())
            if cas.file_type != 0 or cas.auto_run:
                raise ValueError(f"{disk_name} has unexpected TVC metadata")
            if cas.load_address != 0x19EF:
                raise ValueError(f"{disk_name} has unexpected load address")
            if len(payload) != 0x49DF or cas.payload != payload:
                raise ValueError(f"{disk_name} does not match {label}")
            scenario_files += 1

        native_graphics_files = 0
        cpc_tapes = laser_build.source_cdt()
        cpc_blocks = {
            scenario_id: cpc_graphics.read_cpc_scenario(cpc_tapes, flag)
            for scenario_id, (_block, flag) in laser_build.TAP_SCENARIOS.items()
            if flag is not None
        }
        donors = {
            scenario_id: (scenarios[scenario_id][0], cpc)
            for scenario_id, cpc in cpc_blocks.items()
        }
        for scenario_id, (scenario, _label) in scenarios.items():
            block_name = f"G{scenario_id:02X}"
            cpc = cpc_blocks.get(scenario_id)
            if (cpc is None) != (block_name not in EXPECTED_SCENARIO_PALETTES):
                raise ValueError(f"{block_name}.CAS has unexpected CPC source")
            derived = None
            if cpc is None:
                cpc, units, _frames, donor, _count = cpc_graphics.derive_cpc_scenario(
                    scenario, donors)
                donor_cpc = cpc_blocks[donor]
                start = 0x953F - 0x6369
                derived = (f"G{donor:02X}", {
                    donor_cpc[start + number * 64:start + number * 64 + 64]
                    for number in range(1, 171)
                })
            cas = read_tvc_cas(build_dir / f"{block_name.lower()}.cas")
            if cas.file_type != 0 or cas.auto_run:
                raise ValueError(f"{block_name}.CAS has unexpected TVC metadata")
            if cas.load_address != 0x19EF:
                raise ValueError(f"{block_name}.CAS has unexpected load address")
            if len(cas.payload) != LARGE_LOW_SIZE + LARGE_HIGH_SIZE:
                raise ValueError(f"{block_name}.CAS has an invalid native size")
            source = check_native_graphics(
                block_name, scenario, cpc, cas.payload, derived)
            print(f"verified {block_name}.CAS against {source} graphics")
            native_graphics_files += 1

        result = run_tool(
            "rtvc-dsk",
            ["dir", disk],
            cwd=PORT_ROOT,
            capture_output=True,
        )
        entries = parse_directory(result.stdout)
        sizes = expected_sizes(
            scenarios, check_intro(build_dir / "intro" / "intro.cas"))
        if entries != sizes:
            raise ValueError(
                f"unexpected DSK directory\nexpected: {sizes}\n"
                f"found: {entries}"
            )
        if next(iter(entries)) != laser_build.INTRO_DISK_NAME:
            raise ValueError("INTRO.CAS is not first, so LOAD\"*\" would not pick it")

        print(f"verified {len(EXPECTED_PATCHED_CAS)} patched CAS hashes")
        print(f"verified {scenario_files} scenario CAS payloads against the TAP and snapshots")
        print(f"verified {native_graphics_files} native graphics CAS payloads")
        print(f"verified {len(entries)} DSK directory entries")
        print("Laser Squad clean build smoke checks passed")


if __name__ == "__main__":
    verify()
