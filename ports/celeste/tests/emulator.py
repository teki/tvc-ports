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
sys.path[:0] = [str(PORT_ROOT), str(REPO_ROOT / "tools")]

from rtvc import parse_rtvc_toml
from sound import USED

MACHINE = "64k,tvc12"
FRAME_CYCLES = 62_800
LEFT, RIGHT, UP, DOWN, JUMP, DASH = (1 << bit for bit in range(6))


class Game:
    def __init__(self, original_speed=True, start=True, machine=MACHINE, cas=PORT_ROOT / "dist" / "celeste.cas"):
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
        self.held = None
        self.stop_at("TFRAME", frames=1500)  # boot, load, and show the start screen
        if not start:
            return
        self.start()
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

    def start(self):
        """Leave the start screen."""
        self.write("TESTKEY", JUMP)
        self.stop_at("FRAME", frames=300)
        self.write("TESTKEY", 0)

    def go_to_room(self, room):
        self.write("NEXTRM", room + 1)
        self.stop_at("DONE", frames=400)
        for _ in range(10):  # a frozen game loads the room when it goes on
            if not self.read("NEXTRM")[0]:
                break
            self.stop_at("DONE", frames=400)
        self.stop_at("FRAME")
        if self.read("ROOM")[0] != room:
            raise RuntimeError(f"room {room} was not loaded")

    def place_player(self, x, y, vx=0):
        """Move the player to unbiased x, y with a speed in pixels. The hair has
        to come along: stretched across the room, it is too wide to draw."""
        x, y = x + 32, y + 32
        self.write("PX", x, y, 128, 128, 0, vx, 0, 0)
        self.write("HAIR", *(0, x, 0, y) * 5)
        self.write("LASTX", 0, x, 0, y)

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

    def hold(self, keys):
        if keys != self.held:
            self.write("TESTKEY", keys)

    def write(self, label, *values):
        if label == "TESTKEY":
            self.held = values[0]
        self.command("write_memory", addr=self.symbols[label], data=list(values))

    def state(self) -> "State":
        """All variables and objects with one command: each takes 10 ms."""
        start = self.symbols["VARS"]
        data = self.read(start, self.symbols["OBJS"] + 256 - start)
        return State(self.symbols, data[:0xD0], data[-256:])

    def blocks(self):
        return self.state().blocks()

    def step(self, keys) -> "State":
        """Make one picture; faster than update(), which also measures."""
        self.hold(keys)
        self.stop_at("FRAME")
        return self.state()

    def update(self, keys=0) -> tuple[int, int, int]:
        """Make one picture; return the cycles for the blit, logic, and wait."""
        self.hold(keys)
        stops = ("BLITTED", "DONE", "FRAME")
        return tuple(self.stop_at(*stops)[1] for _ in stops)

    def screenshot(self, path):
        self.command("save_screenshot", path=str(Path(path).resolve()))


class State:
    def __init__(self, symbols, variables, objects):
        self.symbols, self.variables, self.objects = symbols, variables, objects

    def read(self, label, size=1) -> bytes:
        start = self.symbols[label] - self.symbols["VARS"]
        if not 0 <= start <= len(self.variables) - size:
            raise ValueError(f"{label} is not a variable")
        return self.variables[start : start + size]

    def word(self, label) -> int:
        return int.from_bytes(self.read(label, 2), "little")

    def items(self) -> dict:
        """The fields that Model.items() has too."""
        def one(label):
            return self.read(label)[0]

        items = {
            "fruit": min(one("FST"), 2), "key": one("KST") > 0, "has key": one("HASKEY"),
            "chest": one("CST") > 0, "chest time": one("CHT"), "big chest": one("BST"),
            "pause": one("PAUSE"), "orb": one("ORBON"), "max djump": one("MAXDJ"),
            "message": one("MIDX"), "flag": one("FSHOW"), "freeze": one("FREEZE"),
            "sound": USED[one("SFXNO") - 1],
        }
        if items["fruit"]:
            items["fruit x"], items["fruit y"] = one("FX") - 32, one("FY") - 32
        if items["orb"]:
            items["orb y"] = self.read("ORBY", 2)[1] - 32
        return items

    def blocks(self):
        """(type, state, time, hide_in, hide_for, shown, phase) of each entry."""
        data = self.objects
        return [
            (*data[i : i + 1], *data[i + 3 : i + 8], int.from_bytes(data[i + 13 : i + 15], "little"))
            for i in range(0, 16 * self.read("NOBJ")[0], 16)
        ]
