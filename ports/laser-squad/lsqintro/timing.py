#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Check the intro's interrupt timing on headless rtvc.

Reports, for each cursor interrupt, when its mode write lands after the
request and how long before the request the last timer tick finished; the
samples written per frame and the T-states between them; when the main loop
finishes its frame; and which screen rows show 16-color-only colors in
several screenshots. Run build.py first.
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
CURSOR_EVENTS = 12
SAMPLE_FRAMES = 6
HANDLERS = ("CUR4", "CUR2", "CUR16")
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


def cursor_timing(dbg: Debugger, sym: dict[str, int]) -> dict[str, dict[str, list[int]]]:
    """Trace from the last tick before a cursor interrupt to the tick after it.

    The request's edge lies within the instruction after which the CPU took
    the interrupt; "edge" below is the start of that instruction, so the
    mode write's delay is an upper bound and the tick margin a lower one.
    """
    handlers = {sym[name]: name for name in HANDLERS}
    found: dict[str, dict[str, list[int]]] = collections.defaultdict(lambda: collections.defaultdict(list))
    for _ in range(CURSOR_EVENTS):
        dbg.run_to(sym["TICK_LAST"])
        dbg(cmd="instruction_trace_start", capacity=400)
        dbg.run_to(sym["TICK"])
        dbg(cmd="instruction_trace_stop")
        entries = dbg(cmd="instruction_trace_list", limit=400)["entries"]
        entry = next(i for i, e in enumerate(entries) if e["pc"] in handlers)
        name = handlers[entries[entry]["pc"]]
        taken = max(i for i in range(entry) if entries[i]["interrupt_accepted"])
        edge = entries[taken]["clock"]
        last_ret = max(i for i in range(taken + 1) if entries[i]["instruction"].startswith("RET"))
        tick_end = entries[last_ret]["clock"] + entries[last_ret]["elapsed_cycles"]
        write = next(e for e in entries[entry:] if e["instruction"].startswith("OUT (06H)"))
        found[name]["mode write"].append(write["clock"] + write["elapsed_cycles"] - edge)
        found[name]["tick margin"].append(edge - tick_end)
        found[name]["edge mod frame"].append(edge % FRAME)
    return found


def sample_timing(dbg: Debugger, sym: dict[str, int]) -> tuple[list[int], list[int], collections.Counter, list[int]]:
    """Frame periods, samples a frame, T between samples, and main loop end."""
    out_addr = sym["SAMPLE_MODE"] + 2  # OUT (06H),A after OR IYL
    for addr in (out_addr, sym["CUR16"], sym["MAIN"]):
        dbg(cmd="breakpoint_add", addr=addr)
    dbg(cmd="continue")
    hits = []
    while sum(1 for pc, _ in hits if pc == sym["CUR16"]) <= SAMPLE_FRAMES:
        dbg.wait_event()
        status = dbg(cmd="status")
        hits.append((status["pc"], status["cycles"]))
        dbg(cmd="continue")
    dbg(cmd="pause")
    for addr in (out_addr, sym["CUR16"], sym["MAIN"]):
        dbg(cmd="breakpoint_remove", addr=addr)
    dbg.events.clear()
    frames = [i for i, (pc, _) in enumerate(hits) if pc == sym["CUR16"]]
    periods, counts, mains = [], [], []
    gaps: collections.Counter = collections.Counter()
    for a, b in zip(frames, frames[1:]):
        segment = hits[a:b]
        outs = [cycles for pc, cycles in segment if pc == out_addr]
        periods.append(hits[b][1] - hits[a][1])
        counts.append(len(outs))
        gaps.update(y - x for x, y in zip(outs, outs[1:]))
        mains += [cycles - hits[a][1] for pc, cycles in segment if pc == sym["MAIN"]][:1]
    return periods, counts, gaps, mains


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

            print("Cursor interrupts (T after the request's instruction began):")
            for name, values in cursor_timing(dbg, sym).items():
                write, margin, edge = values["mode write"], values["tick margin"], values["edge mod frame"]
                print(
                    f"  {name:5} x{len(write)}: mode write {min(write)}..{max(write)} T after,"
                    f" last tick done {min(margin)}..{max(margin)} T before,"
                    f" request at {min(edge)}..{max(edge)} mod {FRAME}"
                )

            periods, counts, gaps, mains = sample_timing(dbg, sym)
            print("frame periods at CUR16:", dict(collections.Counter(periods)))
            print("samples a frame:", dict(collections.Counter(counts)))
            print(f"T between samples: {min(gaps)}..{max(gaps)}")
            print(f"main loop done {min(mains)}..{max(mains)} T after CUR16")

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
