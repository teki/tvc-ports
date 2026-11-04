#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Check the intro's raster timing on headless rtvc.

Reports the CPU T-states between consecutive OUT (06H) lines, the frame
period measured at FRAME_SYNCED, how far the frame wait lets the sync point
move, and which screen rows show 16-color-only colors in several screenshots.
Run build.py first.
"""

from __future__ import annotations

import collections
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools"))

from rtvc import find_runtime_root, find_tool
from run import read_png

EXE = find_tool("rtvc")
RTVC = find_runtime_root(EXE)
BOOT = RTVC / "snapshots" / "boot12dos.rtvcsnap.zip"
CAS = ROOT / "dist" / "intro.cas"
SYM = ROOT / "build" / "intro.sym"
SHOTS = ROOT / "build" / "shots"
PORT = 8782
FRAME = 62800
FRAMES = 300
LINE_STEPS = 150
SECTIONS = ("BANNER_MUSIC2", "LOWER_MUSIC1", "SCROLL_MUSIC", "BLANK_MUSIC2", "BLANK_MUSIC_RESTORE")
LINE_SUFFIXES = ("MUSIC", "MUSIC1", "MUSIC2", "WORK", "WORK_PAT", "WORK_STAR", "WORK_RESTORE", "MUSIC_RESTORE")
# Labelled OUT (06H) lines and the screen lines they start. Line 220 and the
# text rows' lines 92 + 16 * row start about 14 T late, after a loop exit;
# FRAME_WAIT (line 240) should start 1 T late, 62,708 T after FRAME_SYNCED.
LINE_STARTS = {
    "BANNER_MUSIC1": [0],
    "LOWER_MUSIC1": [90],
    "ROW_MUSIC": [92 + 16 * row for row in range(8)],
    "TAIL_MUSIC": [220],
    "TEXT_MUSIC": [232],
    "BLANK_MUSIC1": [240],
}
# Palette entries 0-3 as rendered; any other color comes from 16-color mode.
FOUR_COLOR = {(0, 0, 0), (255, 255, 255), (0, 0, 127), (0, 0, 255)}


class Debugger:
    def __init__(self, port: int):
        last = None
        for _ in range(100):
            try:
                self.sock = socket.create_connection(("127.0.0.1", port), timeout=2)
                break
            except OSError as exc:
                last = exc
                time.sleep(0.1)
        else:
            raise SystemExit(f"debugger did not accept a connection: {last}")
        self.sock.settimeout(20)
        self.reader = self.sock.makefile("rb")
        self.events: list[dict] = []

    def _read(self) -> dict:
        line = self.reader.readline()
        if not line:
            raise SystemExit("debugger closed the connection")
        return json.loads(line)

    def __call__(self, **payload) -> dict:
        self.sock.sendall((json.dumps(payload) + "\n").encode())
        while True:
            reply = self._read()
            if "event" in reply:
                self.events.append(reply)
                continue
            if reply.get("status") == "error":
                raise SystemExit(reply)
            return reply

    def wait_event(self) -> dict:
        while not self.events:
            reply = self._read()
            if "event" in reply:
                self.events.append(reply)
        return self.events.pop(0)

    def run_to(self, addr: int) -> None:
        self(cmd="breakpoint_add", addr=addr)
        self(cmd="continue")
        self.wait_event()
        self(cmd="breakpoint_remove", addr=addr)

    def close(self) -> None:
        self.sock.close()


def symbols() -> dict[str, int]:
    out = {}
    for line in SYM.read_text(encoding="utf-8").splitlines():
        name, value = line.split()
        out[name.upper()] = int(value[1:], 16)
    return out


def line_intervals(dbg: Debugger, sym: dict[str, int]) -> collections.Counter:
    names = {addr: name for name, addr in sym.items()}
    starts = {addr for name, addr in sym.items() if name.endswith(LINE_SUFFIXES)}
    found: collections.Counter = collections.Counter()
    for section in SECTIONS:
        dbg.run_to(sym[section])
        last = None
        for _ in range(LINE_STEPS):
            status = dbg(cmd="status")
            if status["pc"] in starts:
                if last is not None:
                    found[(names[last[0]], names[status["pc"]], status["cycles"] - last[1])] += 1
                last = (status["pc"], status["cycles"])
            dbg(cmd="step")
    return found


def line_starts(dbg: Debugger, sym: dict[str, int], frames: int = 4) -> collections.Counter:
    """Count how far each LINE_STARTS line starts from line 0 plus 200 T a line."""
    targets = {sym[name]: (name, lines) for name, lines in LINE_STARTS.items()}
    for addr in targets:
        dbg(cmd="breakpoint_add", addr=addr)
    dbg(cmd="continue")
    found: collections.Counter = collections.Counter()
    base = None
    seen: collections.Counter = collections.Counter()
    done = 0
    while done < frames:
        dbg.wait_event()
        status = dbg(cmd="status")
        name, lines = targets[status["pc"]]
        if name == "BANNER_MUSIC1":
            base = status["cycles"]
            seen.clear()
        elif base is not None:
            line = lines[seen[name]]
            seen[name] += 1
            found[(line, name, status["cycles"] - base - 200 * line)] += 1
            if name == "BLANK_MUSIC1":
                done += 1
        dbg(cmd="continue")
    dbg(cmd="pause")
    for addr in targets:
        dbg(cmd="breakpoint_remove", addr=addr)
    dbg.events.clear()
    return found


def frame_periods(dbg: Debugger, addr: int) -> list[int]:
    dbg(cmd="breakpoint_add", addr=addr)
    dbg(cmd="continue")
    hits = []
    for _ in range(FRAMES):
        dbg.wait_event()
        hits.append(dbg(cmd="status")["cycles"])
        dbg(cmd="continue")
    dbg(cmd="pause")
    dbg(cmd="breakpoint_remove", addr=addr)
    return hits


def sixteen_color_rows(path: Path) -> tuple[int, int, int]:
    width, _height, rows = read_png(path)
    ys = [
        y
        for y, row in enumerate(rows)
        if any(tuple(row[x * 4 : x * 4 + 3]) not in FOUR_COLOR for x in range(width))
    ]
    return (ys[0], ys[-1], len(ys)) if ys else (0, 0, 0)


def main() -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    sym = symbols()
    proc = subprocess.Popen(
        [str(EXE), "--headless", "--port", str(PORT), "--inject", str(CAS), str(BOOT)],
        cwd=RTVC,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        dbg = Debugger(PORT)
        try:
            dbg(cmd="continue")
            time.sleep(1.5)
            dbg(cmd="pause")

            print("T-states from one OUT (06H) line to the next:")
            for (start, end, cycles), count in sorted(line_intervals(dbg, sym).items()):
                print(f"  {start:20} -> {end:20} {cycles:4}  x{count}")

            print("Line starts against line 0 + 200 T a line:")
            for (line, name, late), count in sorted(line_starts(dbg, sym).items()):
                print(f"  line {line:3} {name:20} {late:+4} T  x{count}")

            hits = frame_periods(dbg, sym["FRAME_SYNCED"])
            periods = collections.Counter(b - a for a, b in zip(hits, hits[1:]))
            print(f"frame periods over {FRAMES} frames:", dict(sorted(periods.items())))
            drift = [hit - hits[0] - FRAME * index for index, hit in enumerate(hits)]
            print(f"FRAME_SYNCED against a {FRAME}-T grid: {min(drift)}..{max(drift)} T")

            bands: collections.Counter = collections.Counter()
            dbg(cmd="continue")
            for index in range(10):
                time.sleep(0.4)
                dbg(cmd="pause")
                shot = SHOTS / f"timing-{index}.png"
                dbg(cmd="save_screenshot", path=str(shot))
                dbg(cmd="continue")
                bands[sixteen_color_rows(shot)] += 1
            print("16-color screenshot rows (first, last, count):", dict(bands))
        finally:
            dbg.close()
    finally:
        proc.terminate()
        proc.wait(timeout=10)


if __name__ == "__main__":
    main()
