#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Check the built game in the emulator. Run build.py first.

path:    the player's position against tests/model.py, update by update
objects: every spring, balloon, and falling floor against the model
items:   every fruit, key, chest, and the orb against the model
texts:   the memorial's message, the flag's result, and room titles
sound:   the effects' data, timing, and port writes
wall:    the first room's fake wall
rooms:   every room's tiles, attributes, and picture against the cartridge
skip:    the N and B keys
keys:    I, J, K, L, C, and X, and false presses in the matrix
title:   the start screen, starting, and Esc
picture: the screen against the composed picture, and the background against
         tiles plus clouds
speed:   logic steps a second, cycles per picture, and late pictures
"""

from __future__ import annotations

from pathlib import Path
from math import floor
import random
import sys

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]

import sound
from emulator import DASH, DOWN, FRAME_CYCLES, JUMP, LEFT, RIGHT, UP, Game
from model import Model
from gfx import BIG_CHEST, EXTRA_BITS, MESSAGE, pixel_pair
from prepare import acquire_cart, config
from title import FONT, title_pixels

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


def signed(data):
    return int.from_bytes(data, "little", signed=True)


def load_model(game, room):
    game.write("TESTKEY", 0)
    max_djump = 2 if room > 21 else 1  # the orb is in room 21
    game.write("MAXDJ", max_djump)
    game.write("GOTFR", *[0] * 32)
    game.go_to_room(room)
    model = Model(acquire_cart(), room, max_djump)
    for block, (_, *_, phase) in zip(model.blocks, game.blocks()):
        block.phase = phase
    steps = game.word("STEPS")
    game.skip(20)
    while model.spawning:  # stop at once: some players arrive on a falling floor
        now = game.word("STEPS")
        for _ in range(now - steps):
            model.update(0)
        steps = now
        if model.spawning:
            game.stop_at("BLITTED")
            game.stop_at("FRAME")
    return model


def place(game, model, x, y, vx=0, djump=1):
    model.x, model.y, model.vx, model.vy, model.djump = x, y, vx, 0, djump
    model.rx = model.ry = 0
    game.place_player(x, y, vx)
    game.write("DJUMP", djump)


def follow_path(game, model, keys_list, where, events=None):
    """Compare every picture with the model.

    The game has 8 fraction bits, the original 16. When a remainder is next to
    the rounding point, the two can move in different steps. Only there may they
    differ; the model then continues from the game's state.
    """
    count = rounded = 0
    was_near = False
    now = game.state()
    for keys in keys_list:
        before, states = now, [b.state for b in model.blocks]
        now = game.step(keys)
        model.chest_x = now.read("CX")[0] - 32  # random
        for _ in range(now.word("STEPS") - before.word("STEPS")):
            model.update(keys)
            count += 1
        if events is not None:
            for block, old in zip(model.blocks, states):
                if block.state != old:
                    events.add((block.tile, block.x, block.y, block.state))
        state = now.read("PST")[0]
        if model.has_left or model.dead and state == 2:
            break
        if model.wall and now.read("FWGONE")[0]:
            break  # not modelled
        data = now.read("PX", 8)
        x, y = data[0] - 32, data[1] - 32
        rx, ry = data[2] - 128, data[3] - 128
        near = [
            max(abs(r), abs(other * 256)) >= 128 - 24
            for r, other in ((rx, model.rx), (ry, model.ry))
        ]
        # Against a wall only the speed shows that a step came earlier.
        slower = max(
            abs(signed(data[4:6]) - model.vx * 256), abs(signed(data[6:8]) - model.vy * 256)
        ) > 8
        blocks = now.blocks()
        differ = [
            i for i, (mine, theirs) in enumerate(zip(blocks, model.blocks))
            if mine[1:5] != theirs.fields()
        ]
        items, others = now.items(), model.items()
        wrong = {k: (items.get(k), others.get(k)) for k in {*items, *others}
                 if items.get(k) != others.get(k)}
        if now.read("DJUMP")[0] != model.djump:
            wrong["djump"] = now.read("DJUMP")[0], model.djump
        for tile, block_state, *_, shown, _ in blocks:
            right = {18: (block_state,), 22: range(20) if block_state else (255,),
                     23: ((23,), (23, 24, 25), (0,))[min(block_state, 2)]}[tile]
            if shown not in right:
                raise SystemExit(f"{where}: step {count}: object {tile} is drawn as {shown}")
        allowed = was_near or (near[0] or x == model.x) and (near[1] or y == model.y)
        was_near = any(near)
        if ((x, y) == (model.x, model.y) and not slower and not differ and not wrong
                and not model.dead and state != 2):
            continue
        if not allowed or max(abs(x - model.x), abs(y - model.y)) > 2:
            raise SystemExit(
                f"{where}: step {count}: game {(x, y)}, model {(model.x, model.y)}, "
                f"objects {[(blocks[i], model.blocks[i].fields()) for i in differ]}, items {wrong}"
            )
        rounded += 1
        if wrong.keys() - {"djump", "freeze", "sound"}:
            raise SystemExit(f"{where}: step {count}: items differ: {wrong}")
        if model.dead or state == 2:  # the other one must die at once too
            for _ in range(3):
                if model.dead:
                    game.update(keys)
                else:
                    model.update(keys)
            if not model.dead or game.read("PST")[0] != 2:
                raise SystemExit(f"{where}: death differs at step {count}")
            break
        model.x, model.y, model.rx, model.ry = x, y, rx / 256, ry / 256
        model.vx, model.vy = signed(data[4:6]) / 256, signed(data[6:8]) / 256
        model.djump = game.read("DJUMP")[0]
        model.sound = items["sound"]
        model.sound_timer = now.read("SFXT")[0]
        for mine, theirs in zip(blocks, model.blocks):
            theirs.state, theirs.time, theirs.hide_in, theirs.hide_for = mine[1:5]
    return count, rounded


def check_objects(part, parts):
    """Drop the player on every spring, balloon, and floor, then move about."""
    count = rounded = 0
    events, blocks = set(), []
    with Game() as game:
        every = [
            (room, i, block) for room in range(31)
            for i, block in enumerate(Model(acquire_cart(), room).blocks)
        ]
        for room, i, block in every[part::parts]:
            model = load_model(game, room)
            where = f"object {block.tile} at {(block.x, block.y)} in room {room}"
            x, y = block.x, block.y - (6 if block.tile != 22 else 0)
            # A balloon only pops for a player who has dashed.
            place(game, model, x, y, 1, model.max_djump if block.tile != 22 else 0)
            seen = set()
            c, d = follow_path(game, model, [0] * 8 + random_keys(room * 16 + i, 80), where, seen)
            if not any(e[:3] == (block.tile, block.x, block.y) for e in seen):
                raise SystemExit(f"{where}: nothing happened")
            count, rounded = count + c, rounded + d
            events |= {(e[0], e[3]) for e in seen}
            blocks.append(block.tile)
    names = {18: "springs", 22: "balloons", 23: "floors"}
    counts = ", ".join(f"{blocks.count(tile)} {names[tile]}" for tile in names)
    return (f"objects, part {part + 1} of {parts}: {counts}; {count} steps match, "
            f"{rounded} rounded differently; states seen {sorted(events)}")


def check_items(rooms):
    """Take every fruit and key, open the chests, and use the orb and the flag."""
    done = []
    with Game() as game:
        for room in rooms:
            model = load_model(game, room)

            def follow(keys, where):
                follow_path(game, model, keys, f"{where} in room {room}")

            def expect(right, what):
                if not right:
                    raise SystemExit(f"room {room}: {what}")
                done.append(what)

            if model.key:
                follow([0] * 5, "before the key")
                place(game, model, *model.key)
                follow([0] * 3, "key")
                expect(model.has_key, "key taken")
                x, y = model.chest
                place(game, model, x, y)
                follow([0] * 30, "chest")
                expect(model.got, "chest opened, fruit taken")
            elif model.fruit:
                model = load_model(game, room)
                place(game, model, model.fruit_x, floor(model.fruit_y), 0, 0)
                follow([0] * 3, "fruit")
                expect(model.got, "fruit taken")
            if model.got and not game.read("GOTFR", 32)[room]:
                raise SystemExit(f"room {room}: the fruit was not counted")
            if 28 in model.tiles:
                model = load_model(game, room)
                follow([0] * 20 + [DASH] + [0] * 45, "flying fruit")
                expect(model.dead or not model.fruit and not model.got, "fruit flew away")
            if model.big_chest:
                x, y = model.big_chest
                place(game, model, x - 10, y + 8)
                follow([RIGHT] * 12 + [LEFT | JUMP] * 30 + [0] * 25, "big chest")
                expect(model.big_state == 2, "big chest opened")
                place(game, model, x + 4, y - 14)
                follow([0] * 20, "orb")
                expect(model.max_djump == 2, "orb taken")
                follow(random_keys(5, 60), "double dash")
    return f"items in rooms {list(rooms)}: " + ", ".join(
        f"{done.count(what)} x {what}" for what in dict.fromkeys(done))


def text_pixels(pixels, x, y, text, colour):
    for character in text:
        for dy, line in enumerate(FONT[character].split()):
            for dx, dot in enumerate(line):
                if dot == "#":
                    pixels[y + dy][x + dx] = colour
        x += 4


def check_title_box(game, room, name, x):
    """The title over the picture, then the picture without it."""
    game.write("SECS", 40, 61, 0)
    game.write("FRM30", 0)
    game.go_to_room(room)
    pixels = [[8] * 128 for _ in range(128)]
    text_pixels(pixels, x, 62, name, 15)
    text_pixels(pixels, 5, 5, "01:01:40", 15)
    text = bytes(pixel_pair(row[x], row[x + 1]) for row in pixels for x in range(0, 128, 2))
    places = [y * 64 + c for y in range(58, 71) for c in range(12, 53)]
    places += [y * 64 + c for y in range(4, 11) for c in range(2, 19)]
    for times in ((26, 20, 14), (0, 0, 0)):
        left = set(places)
        for wanted in times:
            while game.read("RTT")[0] > wanted:
                game.step(0)
            game.step(0)
            game.stop_at("BLITTED", "FRAME")
            verify_picture(game, f"title of room {room}")
            shadow = game.read(0xE000, 0x2000)
            expected = text if wanted else game.read(0xC000, 0x2000)
            left = {i for i in left if shadow[i] != expected[i]}  # snow hides some
            game.stop_at("BLITTED", "FRAME")
        if left:
            raise SystemExit(f"title of room {room}: {len(left)} wrong bytes at {times}")


def check_texts():
    """The memorial's message and the result at the flag."""
    cart, palette = acquire_cart(), config()["graphics"]["palette"]

    def compare(game, room, where, draw=None):
        steps = game.word("STEPS")
        clean = room_picture(cart, palette, room, [])
        pixels = [
            [((b >> 1 if x % 2 == 0 else b) & 0x55) for b in clean[y * 64 : y * 64 + 64] for x in (0, 1)]
            for y in range(128)
        ]
        pixels = [[v & 1 | v >> 1 & 2 | v >> 2 & 4 | v >> 3 & 8 for v in row] for row in pixels]
        if draw:
            draw(pixels)
        expected = bytes(pixel_pair(row[x], row[x + 1]) for row in pixels for x in range(0, 128, 2))
        game.stop_at("BLITTED")
        if verify_picture(game, where) != expected:
            raise SystemExit(f"{where}: wrong picture")
        game.stop_at("FRAME")
        for _ in range(game.word("STEPS") - steps):
            model.update(0)

    def memorial(pixels):
        x, y = 8, 96
        for character in MESSAGE:
            if character == "#":
                x, y = 8, y + 7
                continue
            for row in range(y - 2, y + 7):
                pixels[row][x - 2 : x + 8] = [15] * 10
            text_pixels(pixels, x, y, character, 8)
            x += 5

    def result(pixels):
        for row in range(2, 32):
            pixels[row][32:98] = [8] * 66
        text_pixels(pixels, 64, 9, "X12", 15)
        text_pixels(pixels, 50, 17, "02:10:07", 15)
        text_pixels(pixels, 48, 24, "DEATHS:1081", 15)

    def dark_result(pixels):
        result(pixels)
        for row in pixels:
            row[:24] = row[104:] = [8] * 24

    with Game() as game:
        model = load_model(game, 11)
        place(game, model, 60, 40)
        follow_path(game, model, [0] * 125, "message")
        if model.index != 136:
            raise SystemExit("message: not complete")
        compare(game, 11, "message", memorial)
        place(game, model, 8, 104)
        follow_path(game, model, [0] * 12, "after the message")
        compare(game, 11, "after the message")
        model = load_model(game, 30)
        game.write("DEATHS", 1081 % 256, 1081 // 256)
        game.write("SECS", 7, 130, 0)
        game.write("GOTFR", *[1] * 12)
        place(game, model, 60, 48)
        follow_path(game, model, [0] * 14, "flag")
        compare(game, 30, "flag", dark_result)
        place(game, model, 4, 104)
        follow_path(game, model, [0] * 14, "away from the flag")
        compare(game, 30, "away from the flag", result)
        for room, name, x in ((8, "900 M", 54), (11, "OLD SITE", 48), (20, "2100 M", 52), (30, "SUMMIT", 52)):
            check_title_box(game, room, name, x)
    return ("texts: the message appears and goes away, the flag shows the result, "
            "the sides go dark and light, and the room titles are right")


def check_path(seed, original_speed=True):
    with Game(original_speed) as game:
        model = Model(acquire_cart(), 0)
        for _ in range(game.word("STEPS")):  # already spawning
            model.update(0)
        keys = [0] * 45 + random_keys(seed, 250)
        count, rounded = follow_path(game, model, keys, f"path {seed}")
    if rounded > 4:
        raise SystemExit(f"path {seed}: {rounded} rounding differences")
    return f"path {seed}, {name(original_speed)}: {count} steps match, {rounded} rounded differently"


def check_paths(rooms):
    """Short paths in other rooms, for their tiles, spikes, and ice."""
    count = rounded = 0
    with Game() as game:
        for room in rooms:
            for seed in (100 + room, 200 + room):
                model = load_model(game, room)
                keys = [0] + random_keys(seed, 60)
                a, b = follow_path(game, model, keys, f"path {seed} in room {room}")
                count, rounded = count + a, rounded + b
    return f"paths in rooms {list(rooms)}: {count} steps match, {rounded} rounded differently"


def verify_picture(game, where) -> bytes:
    """Check the screen and the clouds; return the background without clouds."""
    shadow = game.read(0xE000, 0x2000)
    screen = game.read(0x8000, 0x4000)
    doubled = b"".join(shadow[i : i + 64] * 2 for i in range(0, 0x2000, 64))
    bad = [i for i in range(0x4000) if screen[i] != doubled[i]]
    if bad:
        raise SystemExit(
            f"{where}: {len(bad)} wrong screen bytes, "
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
        raise SystemExit(f"{where}: wrong cloud coverage")
    clean = bytes(
        b & ~(0x02 if b & 0xAA == 0x02 else 0) & ~(0x01 if b & 0x55 == 0x01 else 0)
        for b in background
    )
    for i, b in enumerate(clean):
        full = cover[i // 128 * 64 + i % 64] > 0
        empty = (0 if b & 0xAA else 2) | (0 if b & 0x55 else 1)
        if background[i] != (b | empty if full else b):
            raise SystemExit(f"{where}: cloud missing at {i}")
    return clean


def room_picture(cart, palette, room, blocks, broken=False, opened=False) -> bytes:
    """The background of a room, straight from the cartridge."""
    tiles = bytearray(cart.room(room))
    if 64 in tiles and not broken:
        i = tiles.index(64)
        tiles[i], tiles[i + 1], tiles[i + 16], tiles[i + 17] = 64, 65, 80, 81
    places = [
        (tiles[y * 16 + x], x, y) for x in range(16) for y in range(16)
        if tiles[y * 16 + x] in (18, 22, 23)
    ]
    pixels = [[0] * 128 for _ in range(128)]

    def put(tile, left, top):
        colours = list(palette)
        if tile in (23, 24, 25, *BIG_CHEST):
            colours[1] = 8
        for y, row in enumerate(cart.sprite(tile)):
            for x, value in enumerate(row):
                if colours[value]:
                    pixels[top + y][left + x] = colours[value]

    for place, tile in enumerate(tiles):
        if cart.flags[tile] & 0x0E or tile in (64, 65, 80, 81) and not broken:
            put(tile, place % 16 * 8, place // 16 * 8)
        elif tile in BIG_CHEST and not (opened and tile < 112):
            put(tile, place % 16 * 8, place // 16 * 8)
    for (tile, x, y), (_, _, _, _, _, shown, _) in zip(places, blocks):
        if tile != 22 and shown:
            put(shown, x * 8, y * 8)
        elif tile == 22 and shown != 255:
            top = y * 8 + shown // 4 - 2
            put(13 + shown % 4, x * 8, top + 6)
            put(22, x * 8, top)
    return bytes(pixel_pair(row[x], row[x + 1]) for row in pixels for x in range(0, 128, 2))


def check_rooms(rooms):
    """Every room: tiles, attributes, picture, and the speed while standing."""
    cart, palette = acquire_cart(), config()["graphics"]["palette"]
    lines = []
    with Game() as game:
        for room in rooms:
            game.go_to_room(room)
            tiles = cart.room(room)
            if game.read("MAPBUF", 256) != tiles:
                raise SystemExit(f"room {room}: wrong tiles")
            attributes = game.read("ATTR", 1024)
            for i, tile in enumerate(tiles):
                expected = cart.flags[tile] & 0x13 | EXTRA_BITS.get(tile, 0)
                if attributes[(i // 16 + 4) * 32 + i % 16 + 4] != expected:
                    raise SystemExit(f"room {room}: wrong attribute at {i}")
            game.skip(35)
            times = [sum(game.update()[:2]) for _ in range(20)]
            game.stop_at("BLITTED")
            if verify_picture(game, f"room {room}") != room_picture(
                cart, palette, room, game.blocks()
            ):
                raise SystemExit(f"room {room}: the background differs from the cartridge")
            game.stop_at("FRAME")
            lines.append(f"{(room + 1) * 100} m {sum(times) // len(times)}")
    return "rooms correct; mean T-states standing: " + ", ".join(lines)


def check_skip():
    with Game() as game:
        seen = []
        for key in "BBNNN":
            game.command("key_press", key=ord(key), duration=6)
            game.skip(25)
            seen.append((game.read("ROOM")[0], game.read("MAXDJ")[0]))
    if seen != [(30, 2), (29, 2), (30, 2), (0, 1), (1, 1)]:
        raise SystemExit(f"skip keys: went to rooms (with dashes) {seen}")
    return "skip keys: correct, and they wrap around"


def check_keys():
    """The emulator has no false presses, so hold the fourth key as well."""
    keys = {"J": LEFT, "L": RIGHT, "I": UP, "K": DOWN, "C": JUMP, "X": DASH}
    cases = [  # keys pressed one after the other, and what the last one gives
        *((key, bit) for key, bit in keys.items()),
        ("IJ", UP | LEFT), ("ILX", UP | RIGHT | DASH), ("KL", DOWN | RIGHT), ("LCX", RIGHT | JUMP | DASH),
        (("L", "C", "XK"), RIGHT | JUMP | DASH), (("K", "L", "XC"), DOWN | RIGHT | DASH),
    ]
    with Game() as game:
        for groups, wanted in cases:
            for left, group in zip(range(len(groups), 0, -1), groups):
                for key in group:
                    game.command("key_press", key=ord(key), duration=14 * left)
                game.skip(4)
            seen = game.read("KEYS")[0]
            game.skip(10)
            if seen != wanted or game.read("KEYS")[0]:
                raise SystemExit(f"keys {groups}: {seen:06b} instead of {wanted:06b}")
    return f"keys: {len(cases)} combinations correct"


def check_title():
    cart, palette = acquire_cart(), config()["graphics"]["palette"]
    expected = bytes(
        pixel_pair(palette[row[x]], palette[row[x + 1]])
        for row in title_pixels(cart) for x in range(0, 128, 2)
    )
    with Game(start=False) as game:
        for again in (False, True):
            if game.read(0xC000, 0x2000) != expected:
                raise SystemExit("title: wrong picture")
            game.stop_at("TFRAME")
            game.start()
            if game.read("ROOM")[0] != 0 or game.read("SPD30")[0] != 1:
                raise SystemExit("title: the game does not start in room 0")
            if again:
                if any(game.read("GOTFR", 32) + game.read("DEATHS", 2)) or game.read("MAXDJ")[0] != 1:
                    raise SystemExit("title: a new game keeps the old result")
                break
            game.go_to_room(5)
            game.write("MAXDJ", 2)
            game.write("GOTFR", 1, 1)
            game.write("DEATHS", 9, 0)
            game.command("key_press", key=27, duration=6)
            game.stop_at("TFRAME")
    return "title: picture correct, starts the game, and Esc returns to it"


def check_picture(room):
    cart, palette = acquire_cart(), config()["graphics"]["palette"]
    with Game() as game:
        if room:
            game.go_to_room(room)
        checked = 0
        for step, keys in enumerate([0] * 40 + random_keys(room + 7, 160)):
            game.hold(keys)
            game.stop_at("BLITTED", "FRAME")
            if step % 8 == 0:
                where = f"picture {room}: update {step}"
                expected = room_picture(
                    cart, palette, game.read("ROOM")[0], game.blocks(),
                    game.read("FWGONE")[0], game.read("BST")[0],
                )
                if verify_picture(game, where) != expected:
                    raise SystemExit(f"{where}: wrong background")
                checked += 1
            game.stop_at("BLITTED", "FRAME")
    return f"picture {room}: {checked} pictures correct"


def check_wall():
    """Break the wall in the first room by dashing into it."""
    cart, palette = acquire_cart(), config()["graphics"]["palette"]
    with Game() as game:
        game.skip(45)
        x, y = (v - 32 for v in game.read("FWX", 2))
        game.place_player(x + 15, y + 4)  # it can only be reached from the right
        for keys in [LEFT | DASH] * 8 + [0] * 30:
            game.update(keys)
        game.stop_at("BLITTED")
        if not game.read("FWGONE")[0]:
            raise SystemExit("wall: it did not break")
        if verify_picture(game, "wall") != room_picture(cart, palette, 0, [], True):
            raise SystemExit("wall: wrong background after it broke")
        if game.read("FST")[0] != 3 and not game.read("GOTFR")[0]:
            raise SystemExit("wall: no fruit")
    return "wall: breaks, shows the tiles and clouds behind it, and leaves the fruit"


def check_sound(part, parts):
    """The right data starts, and the interrupt sends it to the sound ports."""
    cart = acquire_cart()
    data = {number: sound.convert(cart, number) for number in sound.USED}
    started = set()
    with Game() as game:
        game.skip(20)
        last = 0
        for keys in random_keys(3 + part, 160):
            state = game.step(keys)
            index = state.read("SFXNO")[0]
            if index and index != last:
                number = sound.USED[index - 1]
                if game.read("SNDBUF", len(data[number])) != data[number]:
                    raise SystemExit(f"sound {number}: wrong data")
                started.add(number)
            last = index
        game.hold(0)  # nothing else may start a sound
        game.go_to_room(2)
        game.skip(50)
        for number, values in list(data.items())[part::parts]:
            start = game.symbols["SNDBUF"]
            game.command("write_memory", addr=start, data=list(values))
            game.write("SNDPTR", start & 255, start >> 8)
            game.write("SNDT", 1)
            game.stop_at("SNDNEXT")
            for i in range(0, len(values) - 1, 3):
                frames, low, high = values[i : i + 3]
                game.command("instruction_trace_start", capacity=40)
                game.stop_at("SNDSET")
                entries = game.command("instruction_trace_list")["entries"]
                game.command("instruction_trace_stop")
                writes = [
                    (w["port"] & 255, w["value"])
                    for entry in entries for w in entry["port_writes"]
                ]
                wanted = [(4, low), (5, 0x10 | high & 15), (6, 0x82 | high >> 4 << 2)]
                if writes != wanted:
                    raise SystemExit(f"sound {number}: {writes} instead of {wanted}")
                cycles = game.stop_at("SNDNEXT")[1]
                if not (frames - 0.1) * FRAME_CYCLES < cycles < (frames + 0.1) * FRAME_CYCLES:
                    raise SystemExit(f"sound {number}: {cycles} T-states for {frames} frames")
            game.stop_at("SILENCE")
            game.stop_at("FRAME")  # let it clear the timer
    return f"sound, part {part + 1} of {parts}: {len(sound.USED[part::parts])} effects are played as converted; started in play: {sorted(started)}"


def check_speed(room, original_speed=True):
    with Game(original_speed) as game:
        if room:
            game.go_to_room(room)
        game.skip(40)
        elapsed, steps, now = 0, 0, game.state()
        plain, titled = [], []
        for keys in random_keys(room + 20, 250):
            blit, logic, wait = game.update(keys)
            before, now = now, game.state()
            if now.read("ROOM") == before.read("ROOM"):  # not a room load
                late = now.word("SLIPS") - before.word("SLIPS")
                (titled if before.read("RTT")[0] else plain).append((blit + logic, late))
                elapsed += blit + logic + wait
                steps += now.word("STEPS") - before.word("STEPS")
    rate = steps * CPU_HZ / elapsed
    if original_speed and not 29.5 < rate < 30.5:
        raise SystemExit(f"speed {room}: {rate:.1f} steps a second instead of 30")
    def summary(pictures):
        if not pictures:
            return "none"
        cycles = [c for c, _ in pictures]
        return (f"{len(pictures)} pictures, mean {sum(cycles) // len(cycles)}, "
                f"max {max(cycles)} T-states, {sum(late for _, late in pictures)} late")

    return (f"speed {room}, {name(original_speed)}: {rate:.1f} steps/s; play: {summary(plain)}; "
            f"after an arrival: {summary(titled)}")


# Not modelled: the platforms in 6, 10, and 17.
PATH_ROOMS = [room for room in range(1, 31) if room not in (6, 10, 17)]
ITEM_ROOMS = [2, 3, 4, 6, 11, 12, 13, 14, 18, 21, 22, 24, 25, 27, 28, 29]

CHECKS = {
    **{f"path{seed}": (check_path, seed) for seed in range(6)},
    **{f"path{seed}-slow": (check_path, seed, False) for seed in range(3)},
    **{f"paths{i}": (check_paths, PATH_ROOMS[i::9]) for i in range(9)},
    **{f"rooms{i}": (check_rooms, range(31)[i::6]) for i in range(6)},
    **{f"objects{i}": (check_objects, i, 9) for i in range(9)},
    **{f"items{i}": (check_items, ITEM_ROOMS[i::4]) for i in range(4)},
    **{f"sound{i}": (check_sound, i, 4) for i in range(4)},
    "texts": (check_texts,), "wall": (check_wall,), "skip": (check_skip,), "keys": (check_keys,), "title": (check_title,),
    "picture0": (check_picture, 0), "picture6": (check_picture, 6),
    "picture4": (check_picture, 4), "picture21": (check_picture, 21),
    "picture7": (check_picture, 7), "picture20": (check_picture, 20),
    "speed0": (check_speed, 0), "speed6": (check_speed, 6),
    "speed3": (check_speed, 3), "speed14": (check_speed, 14), "speed20": (check_speed, 20),
    "speed0-slow": (check_speed, 0, False), "speed6-slow": (check_speed, 6, False),
}

if __name__ == "__main__":
    names = sys.argv[1:] or list(CHECKS)
    if len(names) == 1:
        function, *arguments = CHECKS[names[0]]
        print(function(*arguments))
    else:
        # One emulator per check. They mostly wait for debugger replies.
        from concurrent.futures import ThreadPoolExecutor
        import subprocess

        def run(name):
            return subprocess.run(
                [sys.executable, __file__, name], capture_output=True, text=True
            )

        with ThreadPoolExecutor(16) as pool:
            results = list(pool.map(run, names))
        for result in results:
            print((result.stdout + result.stderr).strip())
        sys.exit(any(result.returncode for result in results))
