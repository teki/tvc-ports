#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Build the Laser Squad TVC disk image from tracked sources."""

import argparse
import importlib.util
import pathlib
import sys


PORT_ROOT = pathlib.Path(__file__).resolve().parent
REPO_ROOT = PORT_ROOT.parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

from media import read_tap_block_data, read_tvc_cas, read_z80_memory, write_tvc_cas
from graphics import (
    FONT_NATIVE_SIZE,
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
LOADER_BOOTSTRAP_ASM = SRC_DIR / "lasersqd_loader.asm"
LOADER_BOOTSTRAP_TOML = WORK_DIR / "lasersqd_loader_bootstrap.toml"
TVC_SUPPORT_TOML = WORK_DIR / "lasersqd_tvc_support.toml"
TVC_FONT_TOML = WORK_DIR / "lasersqd_tvc_font.toml"
TVC_HIDDEN_VIDEO_TOML = WORK_DIR / "lasersqd_tvc_hidden_video.toml"

FIRST_BLOCK_ADDR = 0x7530
LOADING_SCREEN_ADDR = 0x7F00   # TVC_LOADING_SCREEN in lasersqd_ls_7530_tvc.asm
SECOND_BLOCK_ADDR = 0x5E28
FIRST_BLOCK_DISK_NAME = "LS1.CAS"
SECOND_BLOCK_DISK_NAME = "LS2.CAS"
TVC_SUPPORT_ADDR = 0x21BC
EXPANSION_MENU_ADDR = 0xB621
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
        scenarios[scenario_id] = (read_tap_block_data(source_tap, block_index), cpc)
    for scenario_id, _title, snapshot in fan_snapshots():
        memory = read_z80_memory(snapshot)
        scenarios[scenario_id] = (memory[SCENARIO_PAYLOAD_ADDR:], None)
    return scenarios


def build_expansion_menu(support_addresses):
    """Assemble EXP.CAS, padded to the B621H-BFFFH read that loads it."""
    menu_toml = WORK_DIR / "lasersqd_expansion_menu.toml"
    run(
        "rtvc-asm",
        [
            "--origin", "B621H", str(SRC_DIR / "lasersqd_expansion_menu.asm"),
            "-d", f"TVC_KEY_SCAN={support_addresses['TVC_KEY_SCAN']:04X}H",
            "-o", str(menu_toml),
        ],
    )
    segment = parse_rtvc_toml(menu_toml)["segments"]
    if len(segment) != 1 or segment[0]["addr"] != EXPANSION_MENU_ADDR:
        raise ValueError("expansion menu must be one segment at B621H")
    menu = bytes(segment[0]["bytes"])
    if len(menu) > EXPANSION_MENU_SIZE:
        raise ValueError("expansion menu exceeds B621H-BFFFH")
    cas_path = WORK_DIR / "exp.cas"
    write_tvc_cas(cas_path, menu + bytes(EXPANSION_MENU_SIZE - len(menu)))
    return cas_path


def run(name, args):
    run_tool(name, args, cwd=PORT_ROOT)


def build_first_block(first_block_toml, first_block_bin):
    original_toml = WORK_DIR / "lasersqd_ls_7530_original.toml"
    patch_toml = WORK_DIR / "lasersqd_ls_7530_tvc_patches.toml"
    run(
        "rtvc-asm",
        [
            "--origin", "7530H", str(SRC_DIR / "lasersqd_ls_7530.asm"),
            "-o", str(original_toml),
        ],
    )
    block = bytearray(read_single_segment(original_toml))
    run(
        "rtvc-asm",
        [
            "--origin", "7530H", str(SRC_DIR / "lasersqd_ls_7530_tvc.asm"),
            "-o", str(patch_toml),
        ],
    )
    patches = parse_rtvc_toml(patch_toml).get("segments", [])
    for segment in patches:
        offset = segment["addr"] - FIRST_BLOCK_ADDR
        if offset < 0:
            raise ValueError(f"first-stage patch begins below {FIRST_BLOCK_ADDR:04X}H")
        end = offset + len(segment["bytes"])
        if end > len(block):
            block.extend([0x00] * (end - len(block)))
        block[offset:end] = bytes(segment["bytes"])
    picture_offset = LOADING_SCREEN_ADDR - FIRST_BLOCK_ADDR
    if len(block) > picture_offset:
        raise ValueError(f"first-stage code overlaps the loading screen at {LOADING_SCREEN_ADDR:04X}H")
    block.extend([0x00] * (picture_offset - len(block)))
    block.extend(cpc_loading_screen(source_cdt()))
    first_block_bin.write_bytes(block)
    write_single_segment(
        first_block_toml,
        "src/lasersqd_ls_7530.asm + src/lasersqd_ls_7530_tvc.asm + CPC loading screen",
        FIRST_BLOCK_ADDR,
        block,
    )


def build_second_block(second_block_toml, second_block_bin, support_addresses):
    source_tap = SOURCES_DIR / "LASERSQD.TAP"
    patch_toml = WORK_DIR / "lasersqd_lscode_5e28_tvc_patches.toml"
    block = bytearray(read_tap_block_data(source_tap, 5))
    if len(block) != 0x57F9:
        raise ValueError(f"unexpected LSCODE size {len(block):04X}H")
    definitions = []
    for name, address in support_addresses.items():
        definitions.extend(["-d", f"{name}={address:04X}H"])
    run(
        "rtvc-asm",
        [
            "--origin", "5E28H", str(SRC_DIR / "lasersqd_lscode_5e28_tvc.asm"),
            *definitions,
            "-o", str(patch_toml),
        ],
    )
    for segment in parse_rtvc_toml(patch_toml).get("segments", []):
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
    definitions = [
        "-d", f"FIRST_BLOCK_SIZE={first_block_size:04X}H",
        "-d", f"SECOND_BLOCK_SIZE={second_block_size:04X}H",
    ]
    run(
        "rtvc-asm",
        [
            "--format",
            "cas",
            *definitions,
            str(LOADER_BOOTSTRAP_ASM),
            "-o",
            str(LOADER_CAS),
        ]
    )
    run(
        "rtvc-asm",
        [
            *definitions,
            str(LOADER_BOOTSTRAP_ASM),
            "-o",
            str(LOADER_BOOTSTRAP_TOML),
        ]
    )
    document = parse_rtvc_toml(LOADER_BOOTSTRAP_TOML)
    symbols = document["symbols"]
    hidden_code_start = symbols["TVC_HIDDEN_CODE_IMAGE"]
    hidden_end = symbols["TVC_HIDDEN_CODE_IMAGE_END"]
    if hidden_end - hidden_code_start > 0x400:
        raise ValueError("loader hidden VID0 copy engine exceeds its 1 KiB reservation")
    font_start = symbols["TVC_NATIVE_FONT"]
    font_end = symbols["TVC_NATIVE_FONT_END"]
    if font_end - font_start != FONT_NATIVE_SIZE:
        raise ValueError("loader native-font reservation has the wrong size")
    if font_end > TVC_SUPPORT_ADDR:
        raise ValueError("loader native font overlaps resident TVC support")
    if len(native_font) != FONT_NATIVE_SIZE:
        raise ValueError("converted native font has the wrong size")
    cas = read_tvc_cas(LOADER_CAS)
    offset = font_start - cas.load_address
    end = offset + len(native_font)
    if offset < 0 or end > len(cas.payload):
        raise ValueError("loader native-font reservation lies outside its payload")
    payload = bytearray(cas.payload)
    if any(payload[offset:end]):
        raise ValueError("loader native-font reservation is not empty")
    payload[offset:end] = native_font
    write_tvc_cas(
        LOADER_CAS,
        payload,
        file_type=cas.file_type,
        auto_run=cas.auto_run,
        load_address=cas.load_address,
    )
    write_single_segment(
        TVC_FONT_TOML,
        "offline-converted LSCODE printable font",
        font_start,
        native_font,
    )


def loader_support_addresses():
    document = parse_rtvc_toml(LOADER_BOOTSTRAP_TOML)
    symbols = document.get("symbols", {})
    source_base = symbols["TVC_SUPPORT_IMAGE"]
    names = (
        "TVC_MAIN_ENTRY",
        "TVC_KEY_SCAN",
        "TVC_CONTROLS_SKIP",
        "TVC_TEAM_SETUP_CLEAR",
        "TVC_PLACEMENT_SCREEN_CLEAR",
        "TVC_MOVEMENT_SCREEN_CLEAR",
        "TVC_MOVEMENT_COMPLETE",
        "TVC_FIRE_SCREEN_CLEAR",
        "TVC_FIRE_SCREEN_EXIT",
        "TVC_UNIT_INFO_SCREEN_CLEAR",
        "TVC_UNIT_INFO_SCREEN_EXIT",
        "TVC_STORE_ATTRIBUTE_AND_REDRAW",
        "TVC_GAME_KEYS",
        "TVC_MULTILOAD",
        "TVC_CLEAR_SCREEN",
        "TVC_DRAW_NORMAL",
        "TVC_DRAW_DOUBLE",
        "TVC_DRAW_LARGE",
        "TVC_DRAW_LARGE_GRID",
        "TVC_DRAW_TILE",
        "TVC_PLOT_PIXEL",
    )
    addresses = {
        name: TVC_SUPPORT_ADDR + symbols[name] - source_base
        for name in names
    }
    addresses["TVC_SAVELOAD"] = symbols["TVC_SAVELOAD"]
    addresses["TVC_DRAW_LARGE_LOOKUP_MAPPED"] = symbols[
        "TVC_DRAW_LARGE_LOOKUP_MAPPED_RUN"
    ]
    return addresses


def write_loader_support_toml():
    document = parse_rtvc_toml(LOADER_BOOTSTRAP_TOML)
    symbols = document["symbols"]
    segment = document["segments"][0]
    source_base = symbols["TVC_SUPPORT_IMAGE"]
    source_end = symbols["TVC_SUPPORT_IMAGE_END"]
    support_size = source_end - source_base
    runtime_end = TVC_SUPPORT_ADDR + support_size
    source_and_destination_overlap = (
        source_base < runtime_end and TVC_SUPPORT_ADDR < source_end
    )
    if source_and_destination_overlap and source_base != TVC_SUPPORT_ADDR:
        copy_direction = symbols["TVC_SUPPORT_COPY_DIRECTION"] - segment["addr"]
        instruction = bytes(segment["bytes"][copy_direction:copy_direction + 2])
        expected = b"\xED\xB0" if TVC_SUPPORT_ADDR < source_base else b"\xED\xB8"
        mnemonic = "forward LDIR" if expected == b"\xED\xB0" else "backward LDDR"
        if instruction != expected:
            raise ValueError(
                f"overlapping TVC support relocation must use {mnemonic}"
            )
    start = symbols["TVC_SUPPORT_IMAGE"] - segment["addr"]
    end = symbols["TVC_SUPPORT_IMAGE_END"] - segment["addr"]
    if runtime_end > symbols["TVC_LARGE_NATIVE_LOW_RUN"]:
        raise ValueError(
            f"TVC support overlaps native graphics RAM: end {runtime_end:04X}H"
        )
    write_single_segment(
        TVC_SUPPORT_TOML,
        "relocated TVC_SUPPORT_IMAGE from src/lasersqd_loader.asm",
        TVC_SUPPORT_ADDR,
        bytes(segment["bytes"][start:end]),
    )


def write_hidden_video_toml():
    document = parse_rtvc_toml(LOADER_BOOTSTRAP_TOML)
    symbols = document["symbols"]
    loader = read_tvc_cas(LOADER_CAS)
    source_start = symbols["TVC_HIDDEN_CODE_IMAGE"]
    source_end = symbols["TVC_HIDDEN_CODE_IMAGE_END"]
    offset = source_start - loader.load_address
    payload = loader.payload[offset : offset + source_end - source_start]
    write_single_segment(
        TVC_HIDDEN_VIDEO_TOML,
        "relocated hidden VID0 drawing code",
        symbols["TVC_HIDDEN_CODE_RUN"],
        payload,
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
    global TVC_FONT_TOML, TVC_HIDDEN_VIDEO_TOML

    WORK_DIR = build_dir
    OUT_DIR = out_dir
    DISK = OUT_DIR / "lasersqd_tvc.dsk"
    LOADER_CAS = WORK_DIR / "lasersqd_loader.cas"
    FIRST_BLOCK_CAS = WORK_DIR / "lasersqd_ls_7530_tvc.cas"
    SECOND_BLOCK_CAS = WORK_DIR / "lasersqd_lscode_5e28_tvc.cas"
    LOADER_BOOTSTRAP_TOML = WORK_DIR / "lasersqd_loader_bootstrap.toml"
    TVC_SUPPORT_TOML = WORK_DIR / "lasersqd_tvc_support.toml"
    TVC_FONT_TOML = WORK_DIR / "lasersqd_tvc_font.toml"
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
    write_loader_support_toml()
    write_hidden_video_toml()
    build_second_block(
        second_block_toml,
        second_block_bin,
        loader_support_addresses(),
    )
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
        derived_units = None
        if cpc is None:
            cpc, derived_units, donor, converted = derive_cpc_scenario(payload, donors)
            print(f"{graphics_name}: CPC tiles of {donor:02X}H, "
                  f"{converted} converted from the Spectrum")
        else:
            print(f"{graphics_name}: CPC tiles")
        low, high = build_native_graphics(payload, cpc, derived_units)
        if len(low) != LARGE_LOW_SIZE or len(high) != LARGE_HIGH_SIZE:
            raise ValueError(f"unexpected {graphics_name} native graphics split")
        graphics_path = WORK_DIR / graphics_name.lower()
        write_tvc_cas(graphics_path, low + high)
        scenario_cas[graphics_name] = graphics_path
    scenario_cas["EXP.CAS"] = build_expansion_menu(loader_support_addresses())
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
