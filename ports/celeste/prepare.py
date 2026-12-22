#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Download and verify the Celeste cartridge and extract its Lua for reference."""

from __future__ import annotations

from pathlib import Path
import sys
import tomllib

PORT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PORT_ROOT.parents[1] / "tools"))

from cart import Cart
from media import ensure_download


def config():
    with (PORT_ROOT / "port.toml").open("rb") as source:
        return tomllib.load(source)


def acquire_cart() -> Cart:
    source = config()["source_cart"]
    return Cart(
        ensure_download(
            url=source["url"], path=PORT_ROOT / source["path"], sha256=source["sha256"]
        )
    )


if __name__ == "__main__":
    lua = PORT_ROOT / "build" / "celeste.lua"
    lua.parent.mkdir(exist_ok=True)
    lua.write_text(acquire_cart().lua(), encoding="utf-8")
    print(f"cartridge verified; original program in {lua.relative_to(PORT_ROOT)}")
