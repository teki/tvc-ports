#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Convert the cartridge data and assemble the Celeste CAS."""

from __future__ import annotations

from pathlib import Path
import sys

PORT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PORT_ROOT.parents[1] / "tools"))

from gfx import Converter, blit_loops
from prepare import acquire_cart, config
from rtvc import run_tool


def build(build_dir: Path, dist_dir: Path) -> Path:
    settings = config()
    build_dir.mkdir(parents=True, exist_ok=True)
    dist_dir.mkdir(parents=True, exist_ok=True)
    converter = Converter(
        acquire_cart(), settings["graphics"]["palette"], range(settings["game"]["rooms"])
    )
    (build_dir / "data.inc").write_text(converter.convert(), encoding="ascii")
    (build_dir / "blit.inc").write_text(blit_loops(), encoding="ascii")
    source = PORT_ROOT / "src" / "celeste.asm"
    output = dist_dir / "celeste.cas"
    # The TOML output carries the symbols used by the tests.
    run_tool("rtvc-asm", ["-I", build_dir, source, "-o", build_dir / "celeste.toml"])
    run_tool("rtvc-asm", ["-I", build_dir, "--format", "cas", source, "-o", output])
    return output


if __name__ == "__main__":
    path = build(PORT_ROOT / "build", PORT_ROOT / "dist")
    print(f"built {path.relative_to(PORT_ROOT)} ({path.stat().st_size} bytes)")
