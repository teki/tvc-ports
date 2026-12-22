#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Check the built game in the emulator. Run build.py first.

path:    the player's position against tests/model.py, update by update
picture: the screen against the composed picture, and the background against
         tiles plus clouds
speed:   logic steps a second, cycles per picture, and late pictures
"""

from __future__ import annotations

from pathlib import Path
import random
import sys

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]

from emulator import DASH, DOWN, FRAME_CYCLES, JUMP, LEFT, RIGHT, UP, Game
from model import Model
from prepare import acquire_cart

NCLOUD = 17
CPU_HZ = 3_125_000


def name(original_speed):
    return "original speed" if original_speed else "slower"


def random_keys(seed, updates):
    """Hold random key combinations for a few updates each."""
    rng, keys = random.Random(seed), []
    while len(keys) < updates:
        held = rng.choice([0, LEFT, RIGHT, RIGHT]) | rng.choice([0, 0, UP, DOWN])
        held |= rng.choice([0, JUMP, JUMP]) | rng.choice([0, 0, DASH])
        keys += [held] * rng.randint(2, 9)
    return keys[:updates]


def go_to_second_room(game):
    game.write("NEXTRM", 1)
    game.stop_at("DONE", frames=400)
    game.stop_at("FRAME")


def signed(data):
    return int.from_bytes(data, "little", signed=True)


def check_path(seed, original_speed=True):
    """Compare every picture with the model.

    The game has 8 fraction bits, the original 16. When a remainder is next to
    the rounding point, the two can move in different steps. Only there may the
    position differ; the model then continues from the game's state.
    """
    with Game(original_speed) as game:
        model, count, rounded = Model(acquire_cart(), 0), 0, 0
        for _ in range(game.word("STEPS")):  # already spawning
            model.update(0)
        for keys in [0] * 45 + random_keys(seed, 250):
            before = game.word("STEPS")
            game.update(keys)
            for _ in range(game.word("STEPS") - before):
                model.update(keys)
                count += 1
            state = game.read("PST")[0]
            if model.has_left or model.dead and state == 2:
                break
            data = game.read("PX", 8)
            x, y = data[0] - 32, data[1] - 32
            rx, ry = data[2] - 128, data[3] - 128
            if (x, y) == (model.x, model.y) and not model.dead and state != 2:
                continue
            near = all(
                mine == theirs or max(abs(r), abs(other * 256)) >= 128 - 24
                for mine, theirs, r, other in (
                    (x, model.x, rx, model.rx), (y, model.y, ry, model.ry)
                )
            )
            if not near or max(abs(x - model.x), abs(y - model.y)) > 2:
                raise SystemExit(
                    f"path {seed}: step {count}: game {(x, y)}, model {(model.x, model.y)}"
                )
            rounded += 1
            if model.dead or state == 2:  # the other one must die at once too
                for _ in range(3):
                    if model.dead:
                        game.update(keys)
                    else:
                        model.update(keys)
                if not model.dead or game.read("PST")[0] != 2:
                    raise SystemExit(f"path {seed}: death differs at step {count}")
                break
            model.x, model.y, model.rx, model.ry = x, y, rx / 256, ry / 256
            model.vx, model.vy = signed(data[4:6]) / 256, signed(data[6:8]) / 256
        if rounded > 4:
            raise SystemExit(f"path {seed}: {rounded} rounding differences")
    return f"path {seed}, {name(original_speed)}: {count} steps match, {rounded} rounded differently"


def check_picture(room):
    with Game() as game:
        if room:
            go_to_second_room(game)
        tiles = None
        checked = 0
        for step, keys in enumerate([0] * 40 + random_keys(room + 7, 160)):
            game.write("TESTKEY", keys)
            game.stop_at("BLITTED")
            if step % 8 == 0:
                shadow = game.read(0xE000, 0x2000)
                screen = game.read(0x8000, 0x4000)
                doubled = b"".join(shadow[i : i + 64] * 2 for i in range(0, 0x2000, 64))
                bad = [i for i in range(0x4000) if screen[i] != doubled[i]]
                if bad:
                    raise SystemExit(
                        f"picture {room}: update {step}: {len(bad)} wrong screen bytes, "
                        f"first at line {bad[0] // 64}, byte {bad[0] % 64}"
                    )
                background, cover = game.read(0xC000, 0x2000), game.read(0x7000, 0x1000)
                expected = bytearray(0x1000)
                count = game.read("NCLOUDS")[0]
                clouds = game.read("CLOUDS", 9 * NCLOUD)
                for c in range(count):
                    _, _, _, _, _, top, height, left, right = clouds[c * 9 : c * 9 + 9]
                    for y in range(top, min(128, top + height), 2):
                        for x in range(left, right):
                            expected[y // 2 * 64 + x] += 1
                if bytes(expected) != cover:
                    raise SystemExit(f"picture {room}: update {step}: wrong cloud coverage")
                # Without clouds, the background must never change.
                clean = bytes(
                    b & ~(0x02 if b & 0xAA == 0x02 else 0) & ~(0x01 if b & 0x55 == 0x01 else 0)
                    for b in background
                )
                for i, b in enumerate(clean):
                    full = cover[i // 128 * 64 + i % 64] > 0
                    empty = (0 if b & 0xAA else 2) | (0 if b & 0x55 else 1)
                    if background[i] != (b | empty if full else b):
                        raise SystemExit(f"picture {room}: update {step}: cloud missing at {i}")
                broken = game.read("FWGONE")[0]
                if tiles is None or broken != tiles[0]:
                    tiles = (broken, clean)
                elif clean != tiles[1]:
                    raise SystemExit(f"picture {room}: update {step}: tiles damaged")
                checked += 1
            room_now = game.read("ROOM")[0]
            game.stop_at("FRAME")
            if room_now != game.read("ROOM")[0]:
                tiles = None
    return f"picture {room}: {checked} pictures correct"


def check_speed(room, original_speed=True):
    with Game(original_speed) as game:
        if room:
            go_to_second_room(game)
        game.skip(40)
        slips = game.word("SLIPS")
        times, elapsed, steps = [], 0, 0
        for keys in random_keys(room + 20, 250):
            before = game.read("ROOM")[0], game.word("STEPS")
            blit, logic, wait = game.update(keys)
            if game.read("ROOM")[0] == before[0]:  # not a room load
                times.append(blit + logic)
                elapsed += blit + logic + wait
                steps += game.word("STEPS") - before[1]
        slips = game.word("SLIPS") - slips
    rate = steps * CPU_HZ / elapsed
    if original_speed and not 29.5 < rate < 30.5:
        raise SystemExit(f"speed {room}: {rate:.1f} steps a second instead of 30")
    return (
        f"speed {room}, {name(original_speed)}: {rate:.1f} steps/s, mean "
        f"{sum(times) // len(times)}, max {max(times)} of {2 * FRAME_CYCLES} "
        f"T-states; {slips} of {len(times)} pictures late"
    )


CHECKS = {
    **{f"path{seed}": (check_path, seed) for seed in range(6)},
    **{f"path{seed}-slow": (check_path, seed, False) for seed in range(3)},
    "picture0": (check_picture, 0), "picture1": (check_picture, 1),
    "speed0": (check_speed, 0), "speed1": (check_speed, 1),
    "speed0-slow": (check_speed, 0, False), "speed1-slow": (check_speed, 1, False),
}

if __name__ == "__main__":
    names = sys.argv[1:] or list(CHECKS)
    if len(names) == 1:
        function, *arguments = CHECKS[names[0]]
        print(function(*arguments))
    else:
        # One emulator per check, a few at a time.
        from concurrent.futures import ThreadPoolExecutor
        import subprocess

        def run(name):
            return subprocess.run(
                [sys.executable, __file__, name], capture_output=True, text=True
            )

        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(run, names))
        for result in results:
            print((result.stdout + result.stderr).strip())
        sys.exit(any(result.returncode for result in results))
