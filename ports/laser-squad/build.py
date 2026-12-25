#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Build the Laser Squad TVC disk image from tracked sources."""

import argparse
import importlib.util
import pathlib
import re
import sys


PORT_ROOT = pathlib.Path(__file__).resolve().parent
REPO_ROOT = PORT_ROOT.parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

from media import read_tap_block_data, read_z80_memory, write_tvc_cas
from graphics import (
    LARGE_HIGH_SIZE,
    LARGE_LOW_SIZE,
    extract_main_font,
)
from cpc_graphics import (
    build_native_graphics,
    cpc_loading_screen,
    derive_cpc_scenario,
    read_cpc_scenario,
)
from rtvc import (
    parse_rtvc_toml,
    read_single_segment,
    run_tool,
    write_single_segment,
)
from prepare import fan_snapshots, prepare as prepare_sources, source_cdt


SRC_DIR = PORT_ROOT / "src"
INTRO_DIR = PORT_ROOT / "lsqintro"
INTRO_DISK_NAME = "INTRO.CAS"  # first on the disk, so LOAD"*" picks it
SOURCES_DIR = PORT_ROOT / "sources"
WORK_DIR = PORT_ROOT / "build"
OUT_DIR = PORT_ROOT / "dist"
DISK = OUT_DIR / "lasersqd_tvc.dsk"
LOADER_CAS = WORK_DIR / "lasersqd_loader.cas"
FIRST_BLOCK_CAS = WORK_DIR / "lasersqd_ls_7530_tvc.cas"
SECOND_BLOCK_CAS = WORK_DIR / "lasersqd_lscode_5e28_tvc.cas"
LOADER_BOOTSTRAP_TOML = WORK_DIR / "lasersqd_loader_bootstrap.toml"
TVC_SUPPORT_TOML = WORK_DIR / "lasersqd_tvc_support.toml"
TVC_HIDDEN_VIDEO_TOML = WORK_DIR / "lasersqd_tvc_hidden_video.toml"

FIRST_BLOCK_ADDR = 0x7530
LOADING_SCREEN_ADDR = 0x7F00   # TVC_LOADING_SCREEN in lasersqd_ls_7530_tvc.asm
SECOND_BLOCK_ADDR = 0x5E28
FIRST_BLOCK_DISK_NAME = "LS1.CAS"
SECOND_BLOCK_DISK_NAME = "LS2.CAS"
EXPANSION_MENU_SIZE = 0xC000 - 0xB621  # TVC_LOAD_PAYLOAD reads B621H-BFFFH
SCENARIO_PAYLOAD_SIZE = 0x49DF
SCENARIO_PAYLOAD_ADDR = 0xB621
# Scenario block ID: (LASERSQD.TAP block, CPC tape block flag or None).
# IDs 64H-66H are the base scenarios; 68H and up are the expansions the
# EXP.CAS menu offers, the first four of them the official Expansion Kits.
# Scenarios without CPC media borrow the CPC tiles of the scenario that shares
# the most glyphs (cpc_graphics.derive_cpc_scenario).
# The disk files are L<ID>.CAS and G<ID>.CAS with the ID in hex.
TAP_SCENARIOS = {
    0x64: (6, 0x64),
    0x65: (7, 0x65),
    0x66: (8, 0x66),
    0x68: (9, 0x68),     # The Cyber Hordes
    0x69: (10, 0x69),    # Paradise Valley
    0x6A: (11, None),    # The Stardrive; no CPC Kit 2 dump
    0x6B: (12, None),    # Laser Platoon
}


def scenario_payloads():
    """Return {block ID: (49DFH payload, CPC scenario block or None)}."""
    source_tap = SOURCES_DIR / "LASERSQD.TAP"
    cpc_tapes = source_cdt()
    scenarios = {}
    for scenario_id, (block_index, flag) in TAP_SCENARIOS.items():
        cpc = read_cpc_scenario(cpc_tapes, flag) if flag is not None else None
        payload = fix_computer_loop(scenario_id, read_tap_block_data(source_tap, block_index))
        if scenario_id == 0x69:
            payload = fix_step_pointer(payload)
        if scenario_id in STACKED_UNIT_SCENARIOS:
            payload = fix_stacked_units(scenario_id, payload)
        scenarios[scenario_id] = (fix_first_waypoint(scenario_id, payload), cpc)
    for scenario_id, _title, snapshot in fan_snapshots():
        memory = read_z80_memory(snapshot)
        payload = fix_fan_spawns(scenario_id, memory[SCENARIO_PAYLOAD_ADDR:])
        payload = fix_computer_loop(scenario_id, payload)
        payload = fix_stacked_units(scenario_id, payload)
        scenarios[scenario_id] = (fix_first_waypoint(scenario_id, payload), None)
    return scenarios


# Fan scenario fixes, with the user's approval (notes.md, "Fan scenarios that
# freeze at high levels"). These units have a one-square start area on a wall,
# where A2EEH retries forever placing them, or on floor walled in on all sides,
# where the computer retries forever moving them; the original Spectrum
# freezes too. Scenario ID: [(unit, row, old column, new column)]; the new
# square is floor in the same row that connects to the rest of the building.
FAN_SPAWN_FIXES = {
    0x6C: [
        (0x97, 26, 36, 35),  # Dead City, 1-player levels 3 and 4: on a wall
        (0x98, 22, 46, 51),  # Dead City, 1-player level 4: walled in
    ],
    0x6F: [(0x98, 22, 46, 47)],  # The Assassins 2, 1-player level 4
}


def fix_fan_spawns(scenario_id, payload):
    """Return the fan payload with FAN_SPAWN_FIXES applied, checking each."""
    payload = bytearray(payload)
    for unit, row, old_column, new_column in FAN_SPAWN_FIXES.get(scenario_id, ()):
        area = 0xD39F + (unit - 0x8C) * 0x28 + 0x1D - SCENARIO_PAYLOAD_ADDR
        if tuple(payload[area:area + 4]) != (row, 1, old_column, 1):
            raise ValueError(f"{scenario_id:02X}H unit {unit:02X}H area changed")
        payload[area + 2] = new_column
    return bytes(payload)


# Fix for an endless loop in every scenario's computer-player code, with the
# user's approval (notes.md, "Computer unit loops at 0 APs"). After turning
# towards a unit that it still cannot see, the code jumps back to pick a target
# without testing 5D37H, "this unit is finished":
#     XOR A / LD (5D62H),A / LD A,(5D59H) / OR A / JP Z,retry
#     CALL look / LD A,(5D37H) / OR A / JR NZ,next_unit / JP retry
# JR Z,+4 / NOP in place of JP Z,retry skips the CALL and makes that test.
COMPUTER_LOOP_CODE = re.compile(
    rb"\xAF\x32\x62\x5D\x3A\x59\x5D\xB7(?P<jump>\xCA(?P<retry>..))"
    rb"\xCD..\x3A\x37\x5D\xB7\x20.\xC3(?P=retry)",
    re.DOTALL,
)
COMPUTER_LOOP_FIX = bytes((0x28, 0x04, 0x00))


def fix_computer_loop(scenario_id, payload):
    """Return the payload with COMPUTER_LOOP_FIX applied at its one site."""
    sites = list(COMPUTER_LOOP_CODE.finditer(payload))
    if len(sites) != 1:
        raise ValueError(f"{scenario_id:02X}H has {len(sites)} computer-loop sites")
    start, end = sites[0].span("jump")
    return payload[:start] + COMPUTER_LOOP_FIX + payload[end:]


# Paradise Valley's step-list pointer, with the user's approval (notes.md,
# "Computer unit loops at 0 APs"). It is 0000H until a computer unit wanders,
# and a unit that charges first stores its steps there: ROM on the Spectrum,
# but the memory-map byte at 0003H on the TVC. Start it at 5C0AH, as BD03H does.
STEP_POINTER_ADDR = 0xBCE1
STEP_POINTER_CODE = bytes.fromhex("22e1bccdbc6bc9")  # LD (BCE1H),HL ... RET
STEP_LIST_ADDR = 0x5C0A


def fix_step_pointer(payload):
    """Return the Paradise Valley payload with its step pointer initialised."""
    offset = STEP_POINTER_ADDR - SCENARIO_PAYLOAD_ADDR
    if payload[offset - len(STEP_POINTER_CODE):offset + 2] != STEP_POINTER_CODE + bytes(2):
        raise ValueError("69H step pointer or the code before it changed")
    return payload[:offset] + STEP_LIST_ADDR.to_bytes(2, "little") + payload[offset + 2:]


# Fix for computer units that stop on top of each other, with the user's
# approval (notes.md, "Computer units stacked on one square"). A unit may walk
# through its own side, and every way out of a move but one calls 9A16H to push
# it back off an occupied square. The exit taken when no direction is left is a
# plain RET. Make it a JR to that check, as the Expansion Kits do. The extra
# byte comes from CP 1 becoming DEC A; A is reloaded before its next use:
#     CP 1 / JR Z,found / POP BC / DJNZ next / RET
#     found: LD HL,(5D3EH) / LD A,(HL) / CALL 67F7H / LD A,(IY+8) / CP 1 / JR NZ
STACKED_UNIT_SCENARIOS = (0x64, 0x65, 0x66, 0x6C, 0x6D, 0x6E, 0x6F, 0x70, 0x71)
STACKED_UNIT_CODE = re.compile(
    rb"\xFE\x01\x28(?P<jump>\x04)\xC1\x10\xC3"
    rb"(?P<exit>\xC9(?P<found>\x2A\x3E\x5D\x7E\xCD\xF7\x67\xFD\x7E\x08)\xFE\x01)\x20",
    re.DOTALL,
)
STACKED_UNIT_CHECK = bytes.fromhex("cd169ac24270c9")  # CALL 9A16H / JP NZ,7042H / RET


def fix_stacked_units(scenario_id, payload):
    """Return the payload with its unchecked move exit sent to the 9A16H check."""
    sites = list(STACKED_UNIT_CODE.finditer(payload))
    if len(sites) != 1 or payload.count(STACKED_UNIT_CHECK) != 1:
        raise ValueError(f"{scenario_id:02X}H does not have one stacked-unit site")
    site = sites[0]
    start, end = site.span("exit")
    distance = payload.index(STACKED_UNIT_CHECK) - (start + 2)
    if not 0 < distance < 0x80:
        raise ValueError(f"{scenario_id:02X}H stacked-unit check is out of JR range")
    payload = bytearray(payload)
    payload[site.start("jump")] += 1
    payload[start:end] = bytes((0x18, distance)) + site["found"] + b"\x3D"
    return bytes(payload)


# Fix for an endless route search in every scenario, with the user's approval
# (notes.md, "Route search from waypoint 0"). The nearest-waypoint lookup leaves
# its result variable alone when a unit sees no waypoint. It starts as 0, which
# is no waypoint, and the search from there never ends. Start it as 1; later
# lookups already fall back on an old waypoint. The lookup ends with:
#     INC A / SUB B / LD (result),A / POP HL / INC HL / INC HL / DJNZ next
#     LD A,(result) / RET
WAYPOINT_LOOKUP_CODE = re.compile(
    rb"\x3C\x90\x32(?P<result>..)\xE1\x23\x23\x10.\x3A(?P=result)\xC9", re.DOTALL
)


def fix_first_waypoint(scenario_id, payload):
    """Return the payload with its waypoint lookup result starting as 1."""
    sites = list(WAYPOINT_LOOKUP_CODE.finditer(payload))
    if len(sites) != 1:
        raise ValueError(f"{scenario_id:02X}H has {len(sites)} waypoint lookups")
    offset = int.from_bytes(sites[0]["result"], "little") - SCENARIO_PAYLOAD_ADDR
    if payload[offset] != 0:
        raise ValueError(f"{scenario_id:02X}H waypoint result does not start as 0")
    return payload[:offset] + b"\x01" + payload[offset + 1:]


def assemble(source, output, *options):
    """Assemble src/<source>, finding build/ outputs for INCBIN and IMPORT."""
    run(
        "rtvc-asm",
        [*options, "-I", str(WORK_DIR), str(SRC_DIR / source), "-o", str(output)],
    )


def build_expansion_menu():
    """Assemble EXP.CAS, padded to the B621H-BFFFH read that loads it."""
    menu_toml = WORK_DIR / "lasersqd_expansion_menu.toml"
    assemble("lasersqd_expansion_menu.asm", menu_toml)
    menu = read_single_segment(menu_toml)
    cas_path = WORK_DIR / "exp.cas"
    write_tvc_cas(cas_path, menu + bytes(EXPANSION_MENU_SIZE - len(menu)))
    return cas_path


def run(name, args):
    run_tool(name, args, cwd=PORT_ROOT)


def build_first_block(first_block_toml, first_block_bin):
    """Overlay the TVC patches on the original LS block, then add the picture."""
    original_toml = WORK_DIR / "lasersqd_ls_7530_original.toml"
    patch_toml = WORK_DIR / "lasersqd_ls_7530_tvc_patches.toml"
    assemble("lasersqd_ls_7530.asm", original_toml)
    block = bytearray(read_single_segment(original_toml))
    assemble("lasersqd_ls_7530_tvc.asm", patch_toml)
    for segment in parse_rtvc_toml(patch_toml)["segments"]:
        offset = segment["addr"] - FIRST_BLOCK_ADDR
        if offset < 0:
            raise ValueError(f"first-stage patch begins below {FIRST_BLOCK_ADDR:04X}H")
        end = offset + len(segment["bytes"])
        if end > len(block):
            block.extend(bytes(end - len(block)))
        block[offset:end] = bytes(segment["bytes"])
    # lasersqd_ls_7530_tvc.asm asserts that its code ends below the picture.
    block.extend(bytes(LOADING_SCREEN_ADDR - FIRST_BLOCK_ADDR - len(block)))
    block.extend(cpc_loading_screen(source_cdt()))
    first_block_bin.write_bytes(block)
    write_single_segment(
        first_block_toml,
        "src/lasersqd_ls_7530.asm + src/lasersqd_ls_7530_tvc.asm + CPC loading screen",
        FIRST_BLOCK_ADDR,
        block,
    )


def build_second_block(second_block_toml, second_block_bin):
    """Overlay the TVC patches on the original LSCODE block."""
    source_tap = SOURCES_DIR / "LASERSQD.TAP"
    patch_toml = WORK_DIR / "lasersqd_lscode_5e28_tvc_patches.toml"
    block = bytearray(read_tap_block_data(source_tap, 5))
    if len(block) != 0x57F9:
        raise ValueError(f"unexpected LSCODE size {len(block):04X}H")
    # The patches IMPORT the loader's symbols, so the loader is built first.
    assemble("lasersqd_lscode_5e28_tvc.asm", patch_toml)
    for segment in parse_rtvc_toml(patch_toml)["segments"]:
        offset = segment["addr"] - SECOND_BLOCK_ADDR
        end = offset + len(segment["bytes"])
        if offset < 0 or end > len(block):
            raise ValueError("second-stage patch lies outside the original LSCODE payload")
        block[offset:end] = bytes(segment["bytes"])
    second_block_bin.write_bytes(block)
    write_single_segment(
        second_block_toml,
        "sources/LASERSQD.TAP block 5 + src/lasersqd_lscode_5e28_tvc.asm",
        SECOND_BLOCK_ADDR,
        block,
    )


def build_loader_cas(first_block_size, second_block_size, native_font):
    """Assemble LOADER.CAS and its TOML, with the converted font INCBINed."""
    (WORK_DIR / "lasersqd_tvc_font.bin").write_bytes(native_font)
    definitions = [
        "-d", f"FIRST_BLOCK_SIZE={first_block_size:04X}H",
        "-d", f"SECOND_BLOCK_SIZE={second_block_size:04X}H",
    ]
    assemble("lasersqd_loader.asm", LOADER_CAS, "--format", "cas", *definitions)
    assemble("lasersqd_loader.asm", LOADER_BOOTSTRAP_TOML, *definitions)


def write_loader_run_tomls():
    """Write the support image and hidden code at their run addresses.

    These are debugger conveniences: loadasm puts them where the bootstrap
    would copy them (see notes.md). The loader's ASSERTs check their bounds.
    """
    document = parse_rtvc_toml(LOADER_BOOTSTRAP_TOML)
    symbols = document["symbols"]
    segment = document["segments"][0]
    image = bytes(segment["bytes"])
    for output, part, label in (
        (TVC_SUPPORT_TOML, "TVC_SUPPORT", "support image"),
        (TVC_HIDDEN_VIDEO_TOML, "TVC_HIDDEN_CODE", "hidden VID0 code"),
    ):
        start = symbols[f"{part}_IMAGE"] - segment["addr"]
        end = symbols[f"{part}_IMAGE_END"] - segment["addr"]
        write_single_segment(
            output,
            f"{label} from src/lasersqd_loader.asm",
            symbols[f"{part}_RUN"],
            image[start:end],
        )


def build_intro(build_dir):
    """Build lsqintro/ (its own build.py) into build_dir/intro/intro.cas."""
    spec = importlib.util.spec_from_file_location(
        "lsqintro_build", INTRO_DIR / "build.py")
    intro = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(intro)
    intro_dir = build_dir / "intro"
    return intro.build(intro_dir, intro_dir)


def build(build_dir, out_dir):
    global WORK_DIR, OUT_DIR, DISK
    global LOADER_CAS, FIRST_BLOCK_CAS, SECOND_BLOCK_CAS
    global LOADER_BOOTSTRAP_TOML, TVC_SUPPORT_TOML
    global TVC_HIDDEN_VIDEO_TOML

    WORK_DIR = build_dir
    OUT_DIR = out_dir
    DISK = OUT_DIR / "lasersqd_tvc.dsk"
    LOADER_CAS = WORK_DIR / "lasersqd_loader.cas"
    FIRST_BLOCK_CAS = WORK_DIR / "lasersqd_ls_7530_tvc.cas"
    SECOND_BLOCK_CAS = WORK_DIR / "lasersqd_lscode_5e28_tvc.cas"
    LOADER_BOOTSTRAP_TOML = WORK_DIR / "lasersqd_loader_bootstrap.toml"
    TVC_SUPPORT_TOML = WORK_DIR / "lasersqd_tvc_support.toml"
    TVC_HIDDEN_VIDEO_TOML = WORK_DIR / "lasersqd_tvc_hidden_video.toml"

    WORK_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    prepare_sources(WORK_DIR)

    first_block_toml = WORK_DIR / "lasersqd_ls_7530_tvc.toml"
    first_block_bin = WORK_DIR / "LS1TVC.BIN"
    second_block_toml = WORK_DIR / "lasersqd_lscode_5e28_tvc.toml"
    second_block_bin = WORK_DIR / "LS2TVC.BIN"

    build_first_block(first_block_toml, first_block_bin)
    lscode = read_tap_block_data(SOURCES_DIR / "LASERSQD.TAP", 5)
    second_block_size = len(lscode)
    build_loader_cas(
        first_block_bin.stat().st_size,
        second_block_size,
        extract_main_font(lscode),
    )
    write_loader_run_tomls()
    build_second_block(second_block_toml, second_block_bin)
    write_tvc_cas(FIRST_BLOCK_CAS, first_block_bin.read_bytes())
    write_tvc_cas(SECOND_BLOCK_CAS, second_block_bin.read_bytes())
    scenario_cas = {}
    scenarios = scenario_payloads()
    donors = {
        scenario_id: (payload, cpc)
        for scenario_id, (payload, cpc) in scenarios.items() if cpc is not None
    }
    for scenario_id, (payload, cpc) in scenarios.items():
        if len(payload) != SCENARIO_PAYLOAD_SIZE:
            raise ValueError(
                f"unexpected {scenario_id:02X}H payload size {len(payload):04X}H"
            )
        payload_name = f"L{scenario_id:02X}.CAS"
        payload_path = WORK_DIR / payload_name.lower()
        write_tvc_cas(payload_path, payload)
        scenario_cas[payload_name] = payload_path

        graphics_name = f"G{scenario_id:02X}.CAS"
        derived_units = derived_frames = None
        if cpc is None:
            cpc, derived_units, derived_frames, donor, converted = derive_cpc_scenario(
                payload, donors)
            print(f"{graphics_name}: CPC tiles of {donor:02X}H, "
                  f"{converted} converted from the Spectrum")
        else:
            print(f"{graphics_name}: CPC tiles")
        low, high = build_native_graphics(payload, cpc, derived_units, derived_frames)
        if len(low) != LARGE_LOW_SIZE or len(high) != LARGE_HIGH_SIZE:
            raise ValueError(f"unexpected {graphics_name} native graphics split")
        graphics_path = WORK_DIR / graphics_name.lower()
        write_tvc_cas(graphics_path, low + high)
        scenario_cas[graphics_name] = graphics_path
    scenario_cas["EXP.CAS"] = build_expansion_menu()
    if second_block_bin.stat().st_size != second_block_size:
        raise ValueError("patched LSCODE size changed")

    intro_cas = build_intro(WORK_DIR)

    if DISK.exists():
        DISK.unlink()
    run("rtvc-dsk", ["new720", str(DISK)])
    run(
        "rtvc-dsk",
        ["put", f"{DISK}:{INTRO_DISK_NAME}", str(intro_cas)],
    )
    run(
        "rtvc-dsk",
        ["put", f"{DISK}:LOADER.CAS", str(LOADER_CAS)],
    )
    run(
        "rtvc-dsk",
        ["put", f"{DISK}:{FIRST_BLOCK_DISK_NAME}", str(FIRST_BLOCK_CAS)],
    )
    run(
        "rtvc-dsk",
        ["put", f"{DISK}:{SECOND_BLOCK_DISK_NAME}", str(SECOND_BLOCK_CAS)],
    )
    for disk_name, cas_path in scenario_cas.items():
        run(
            "rtvc-dsk",
            ["put", f"{DISK}:{disk_name}", str(cas_path)],
        )
    run("rtvc-dsk", ["dir", str(DISK)])
    return DISK


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=pathlib.Path, default=WORK_DIR)
    parser.add_argument("--dist-dir", type=pathlib.Path, default=OUT_DIR)
    arguments = parser.parse_args()
    build(arguments.build_dir.resolve(), arguments.dist_dir.resolve())
