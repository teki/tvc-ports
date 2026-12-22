"""Run the built CAS in a headless rtvc and control it by game update."""

from __future__ import annotations

import json
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time

PORT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PORT_ROOT.parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

from rtvc import parse_rtvc_toml

MACHINE = "64k,tvc12"
FRAME_CYCLES = 62_800
LEFT, RIGHT, UP, DOWN, JUMP, DASH = (1 << bit for bit in range(6))


class Game:
    def __init__(self, original_speed=True, machine=MACHINE, cas=PORT_ROOT / "dist" / "celeste.cas"):
        self.symbols = parse_rtvc_toml(PORT_ROOT / "build" / "celeste.toml")["symbols"]
        self.log = tempfile.NamedTemporaryFile(suffix=".log")
        self.process = subprocess.Popen(
            [str(REPO_ROOT / "tools" / "rtvc"), "-H", "-p", "8190", "--fast-boot",
             "-m", machine, "-i", str(cas)],
            stdout=self.log, stderr=subprocess.STDOUT,
        )
        for _ in range(100):
            time.sleep(0.1)
            found = re.search(r"listening on 127\.0\.0\.1:(\d+)", Path(self.log.name).read_text())
            if found:
                break
        else:
            raise RuntimeError("rtvc did not start")
        connection = socket.create_connection(("127.0.0.1", int(found[1])))
        connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.stream = connection.makefile("rw")
        self.command("pause")
        self.breakpoints = set()
        self.stop_at("FRAME", frames=1500)  # boot, load, and draw the first room
        if not original_speed:
            self.press_speed_key()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.process.terminate()
        self.process.wait()

    def command(self, name, **arguments):
        self.stream.write(json.dumps({"cmd": name, **arguments}) + "\n")
        self.stream.flush()
        while True:
            reply = json.loads(self.stream.readline())
            if "event" not in reply:
                break
        if reply.get("status") == "error" or "error" in reply:
            raise RuntimeError(f"{name}: {reply}")
        return reply

    def stop_at(self, *labels, frames=200) -> tuple[str, int]:
        """Run to the first of the labels; return it and the cycles taken."""
        wanted = {self.symbols[label]: label for label in labels}
        for address in wanted.keys() - self.breakpoints:
            self.command("breakpoint_add", addr=address)
        for address in self.breakpoints - wanted.keys():
            self.command("breakpoint_remove", addr=address)
        self.breakpoints = set(wanted)
        reply = self.command("run_frames", count=frames)
        if reply["breakpoint"] not in wanted:
            raise RuntimeError(f"{labels} not reached: {self.command('status')}")
        return wanted[reply["breakpoint"]], reply["elapsed_cycles"]

    def skip(self, updates):
        """Run about this many updates without stopping."""
        for address in self.breakpoints:
            self.command("breakpoint_remove", addr=address)
        self.breakpoints = set()
        self.command("run_frames", count=2 * updates)
        self.stop_at("FRAME")

    def press_speed_key(self):
        """Toggle the speed through the keyboard matrix (T)."""
        before = self.read("SPD30")[0]
        self.command("key_press", key=ord("T"), duration=6)
        self.skip(8)
        if self.read("SPD30")[0] == before:
            raise RuntimeError("the speed key had no effect")

    def word(self, label) -> int:
        return int.from_bytes(self.read(label, 2), "little")

    def read(self, label, size=1) -> bytes:
        address = self.symbols[label] if isinstance(label, str) else label
        return bytes(self.command("read_memory", addr=address, len=size)["data"])

    def write(self, label, *values):
        self.command("write_memory", addr=self.symbols[label], data=list(values))

    def update(self, keys=0) -> tuple[int, int, int]:
        """Make one picture; return the cycles for the blit, logic, and wait."""
        self.write("TESTKEY", keys)
        stops = ("BLITTED", "DONE", "FRAME")
        return tuple(self.stop_at(*stops)[1] for _ in stops)

    def screenshot(self, path):
        self.command("save_screenshot", path=str(Path(path).resolve()))
