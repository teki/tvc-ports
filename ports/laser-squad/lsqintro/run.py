#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Run intro.cas on headless rtvc and save screenshots."""

from __future__ import annotations

import json
import socket
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools"))

from rtvc import find_runtime_root, find_tool

EXE = find_tool("rtvc")
RTVC = find_runtime_root(EXE)
BOOT = RTVC / "snapshots" / "boot12dos.rtvcsnap.zip"
CAS = ROOT / "dist" / "intro.cas"
SYM = ROOT / "build" / "intro.sym"
PORT = 8781
SHOTS = ROOT / "build" / "shots"


def symbols() -> dict[str, int]:
    out = {}
    for line in SYM.read_text(encoding="utf-8").splitlines():
        name, value = line.split()
        out[name] = int(value[1:], 16)
    return out


def connect() -> socket.socket:
    last = None
    for _ in range(50):
        try:
            sock = socket.create_connection(("127.0.0.1", PORT), timeout=2)
            sock.settimeout(10)
            return sock
        except OSError as exc:
            last = exc
            time.sleep(0.1)
    raise SystemExit(f"debugger did not accept a connection: {last}")


def command(sock: socket.socket, payload: dict) -> dict:
    sock.sendall((json.dumps(payload) + "\n").encode())
    buf = b""
    while b"\n" not in buf:
        chunk = sock.recv(1 << 20)
        if not chunk:
            raise SystemExit("debugger closed the connection")
        buf += chunk
    line, _, rest = buf.partition(b"\n")
    if rest.strip():
        raise SystemExit(f"unexpected extra debugger data: {rest[:80]!r}")
    reply = json.loads(line)
    if reply.get("status") == "error":
        raise SystemExit(reply)
    return reply


def read_png(path: Path) -> tuple[int, int, list[bytearray]]:
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise SystemExit(f"{path} is not a png")
    pos = 8
    width = height = 0
    idat = b""
    while pos + 8 <= len(data):
        length = struct.unpack_from(">I", data, pos)[0]
        kind = data[pos + 4 : pos + 8]
        chunk = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            width, height = struct.unpack_from(">II", chunk)
        elif kind == b"IDAT":
            idat += chunk
        elif kind == b"IEND":
            break
    raw = zlib.decompress(idat)
    rows: list[bytearray] = []
    stride = width * 4
    index = 0
    prev = bytearray(stride)
    for _y in range(height):
        filt = raw[index]
        index += 1
        row = bytearray(raw[index : index + stride])
        index += stride
        if filt == 1:
            for x in range(stride):
                left = row[x - 4] if x >= 4 else 0
                row[x] = (row[x] + left) & 255
        elif filt == 2:
            for x in range(stride):
                row[x] = (row[x] + prev[x]) & 255
        elif filt == 3:
            for x in range(stride):
                left = row[x - 4] if x >= 4 else 0
                row[x] = (row[x] + ((left + prev[x]) // 2)) & 255
        elif filt == 4:
            for x in range(stride):
                left = row[x - 4] if x >= 4 else 0
                up = prev[x]
                up_left = prev[x - 4] if x >= 4 else 0
                estimate = left + up - up_left
                choices = (
                    (abs(estimate - left), left),
                    (abs(estimate - up), up),
                    (abs(estimate - up_left), up_left),
                )
                row[x] = (row[x] + min(choices)[1]) & 255
        elif filt != 0:
            raise SystemExit(f"unsupported png filter {filt}")
        prev = row
        rows.append(row)
    return width, height, rows


def summarize(path: Path) -> list[tuple[int, int, tuple[int, int, int]]]:
    width, height, rows = read_png(path)
    mid = width // 2
    bands: list[tuple[int, int, tuple[int, int, int]]] = []
    for y in range(height):
        pixel = (rows[y][mid * 4], rows[y][mid * 4 + 1], rows[y][mid * 4 + 2])
        if bands and bands[-1][2] == pixel:
            start, _end, color = bands[-1]
            bands[-1] = (start, y, color)
        else:
            bands.append((y, y, pixel))
    print(f"{path.name} {width}x{height} center bands:")
    for start, end, color in bands:
        if end - start < 2:
            continue
        print(f"  y {start:3}-{end:3}  rgb{color}")
    return bands


def main() -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    sym = symbols()
    try:
        probe = socket.create_connection(("127.0.0.1", PORT), timeout=0.5)
        probe.close()
    except OSError:
        probe = None
    if probe is not None:
        raise SystemExit(f"port {PORT} is already in use; inject starts with rtvc")
    proc = subprocess.Popen(
        [str(EXE), "--headless", "--port", str(PORT), "--inject", str(CAS), str(BOOT)],
        cwd=RTVC,
    )
    print(f"rtvc pid {proc.pid}")
    sock = connect()
    try:
        print(command(sock, {"cmd": "pause"}))
        listed = command(sock, {"cmd": "breakpoint_list"})
        for addr in listed.get("breakpoints", []):
            print(command(sock, {"cmd": "breakpoint_remove", "addr": addr}))
        status = command(sock, {"cmd": "status"})
        print("loaded", {key: status[key] for key in ("pc", "sp", "running")})
        print(command(sock, {"cmd": "continue"}))
        time.sleep(2.0)
        print(command(sock, {"cmd": "pause"}))
        shot1 = SHOTS / "intro-a.png"
        print(command(sock, {"cmd": "save_screenshot", "path": str(shot1)}))
        frames = command(sock, {"cmd": "read_memory", "addr": sym["frames"], "len": 2})
        count = frames["data"][0] + frames["data"][1] * 256
        status = command(sock, {"cmd": "status"})
        print(f"frames {count} pc ${status['pc']:04X}")
        print(command(sock, {"cmd": "continue"}))
        time.sleep(1.0)
        print(command(sock, {"cmd": "pause"}))
        shot2 = SHOTS / "intro-b.png"
        print(command(sock, {"cmd": "save_screenshot", "path": str(shot2)}))
        frames = command(sock, {"cmd": "read_memory", "addr": sym["frames"], "len": 2})
        count2 = frames["data"][0] + frames["data"][1] * 256
        print(f"frames {count2} delta {count2 - count}")
        summarize(shot1)
        summarize(shot2)
    finally:
        sock.close()
        proc.terminate()
        proc.wait(timeout=10)


if __name__ == "__main__":
    main()
