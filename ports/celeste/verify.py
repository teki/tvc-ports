#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Clean-build Celeste and check it in a headless emulator."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile

PORT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PORT_ROOT.parents[1] / "tools"))

from build import build
from media import read_tvc_cas
from rtvc import parse_rtvc_toml

LIMIT = 0x8000  # the packed data must end below page 2; the assembler checks the rest

if __name__ == "__main__":
    output = build(PORT_ROOT / "build", PORT_ROOT / "dist")
    with tempfile.TemporaryDirectory() as temporary:
        clean = build(Path(temporary) / "build", Path(temporary) / "dist")
        if clean.read_bytes() != output.read_bytes():
            raise SystemExit("a clean build differs from dist/celeste.cas")
    read_tvc_cas(output)
    end = parse_rtvc_toml(PORT_ROOT / "build" / "celeste.toml")["next_addr"]
    if end > LIMIT:
        raise SystemExit(f"program ends at {end:04X}H, above {LIMIT:04X}H")
    print(f"build: {output.stat().st_size} bytes, program ends at {end:04X}H", flush=True)
    sys.exit(subprocess.run([sys.executable, PORT_ROOT / "tests" / "check_game.py"]).returncode)
