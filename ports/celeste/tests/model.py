"""Reference model of the player and objects, from the cartridge's Lua.

Moving platforms and breaking the fake wall are not modelled. Sines are as
coarse as the game's table; random values are taken from the game.
"""

from __future__ import annotations

from math import floor, pi, sin

from emulator import DASH, DOWN, JUMP, LEFT, RIGHT, UP

HALF = 0.70710678118


def appr(value, target, amount):
    return max(value - amount, target) if value > target else min(value + amount, target)


def sign(value):
    return (value > 0) - (value < 0)


class Block:
    """A spring (18), balloon (22), or falling floor (23)."""

    def __init__(self, tile, x, y):
        self.tile, self.x, self.y = tile, x, y
        self.state = 0 if tile == 23 else tile  # "state" of floors, else "spr"
        self.time = self.hide_in = self.hide_for = 0
        self.phase = 0  # of a balloon, in 1/65536; random, so taken from the game

    def fields(self):
        # The game keeps the timer of a hidden floor at 1 while the player is
        # in its place; here, as in the original, it runs on.
        time = max(self.time, 1) if self.tile == 23 and self.state == 2 else self.time
        return self.state, time, self.hide_in, self.hide_for


class Model:
    def __init__(self, cart, room, max_djump=1):
        self.tiles, self.flags = cart.room(room), cart.flags
        self.max_djump = max_djump
        wall = self.tiles.find(64)
        self.wall = (wall % 16 * 8, wall // 16 * 8) if wall >= 0 else None
        spawn = self.tiles.index(1)
        self.x, self.target = spawn % 16 * 8, spawn // 16 * 8
        self.y, self.vx, self.vy, self.rx, self.ry = 128, 0, -4, 0, 0
        self.state, self.delay, self.spawning = 0, 0, True
        self.freeze, self.dead, self.has_left = 0, False, False
        self.flip = False
        self.blocks = [
            Block(self.tiles[y * 16 + x], x * 8, y * 8)
            for x in range(16) for y in range(16) if self.tiles[y * 16 + x] in (18, 22, 23)
        ]
        self.load_items()
        self.start_playing()
        self.sound, self.sound_timer = 4, 0  # the last effect and "sfx_timer"

    def start_playing(self):
        self.p_jump = self.p_dash = False
        self.grace = self.jbuffer = self.dash_time = 0
        self.dash_effect = 0
        self.djump = self.max_djump
        self.rx = self.ry = 0

    def sfx(self, number, timer=None):
        self.sound = number
        if timer is not None:
            self.sound_timer = timer

    def psfx(self, number):
        if self.sound_timer <= 0:
            self.sound = number

    def tiles_under(self, ox, oy):
        x, y = self.x + 1 + ox, self.y + 3 + oy
        for i in range(max(0, x // 8), min(15, (x + 5) // 8) + 1):
            for j in range(max(0, y // 8), min(15, (y + 4) // 8) + 1):
                yield self.tiles[j * 16 + i]

    def solid(self, ox, oy):
        if any(self.flags[t] & 1 for t in self.tiles_under(ox, oy)):
            return True
        if any(b.tile == 23 and b.state != 2 and self.touches(b, ox, oy) for b in self.blocks):
            return True
        if self.wall:
            x, y = self.x + 1 + ox, self.y + 3 + oy
            wx, wy = self.wall
            return wx + 16 > x and wy + 16 > y and wx < x + 6 and wy < y + 5
        return False

    def touches(self, block, ox=0, oy=0, y=None, grow=0):
        """The player, moved by ox, oy, overlaps the block."""
        x, top = self.x + 1 + ox, self.y + 3 + oy
        y = block.y if y is None else y
        return (block.x + 8 + grow > x and y + 8 + grow > top
                and block.x - grow < x + 6 and y - grow < top + 5)

    def break_floor(self, floor_):
        if floor_.state == 0:
            floor_.state, floor_.time = 1, 15
            self.psfx(15)
            for b in self.blocks:
                if b.tile == 18 and (b.x, b.y) == (floor_.x, floor_.y - 8):
                    b.hide_in = 15

    def update_block(self, b):
        there = not self.spawning and not self.dead
        if b.tile == 23:
            if b.state == 0:
                if there and any(self.touches(b, *o) for o in ((0, 1), (1, 0), (-1, 0))):
                    self.break_floor(b)
            elif b.state == 1:
                b.time -= 1
                if b.time <= 0:
                    b.state, b.time = 2, 60
            else:
                b.time -= 1
                if b.time <= 0 and not (there and self.touches(b)):
                    b.state, b.time = 0, 0
                    self.psfx(7)
        elif b.tile == 22:
            if b.state:
                b.phase = (b.phase + 655) % 65536
                # as fine as the game's sine table; "sin" is inverted
                wave = round(-127 * sin((b.phase >> 8) * pi / 128)) / 64
                if there and self.djump < self.max_djump and self.touches(b, y=b.y + wave, grow=1):
                    self.djump, b.state, b.time = self.max_djump, 0, 60
                    self.psfx(6)
            elif b.time > 0:
                b.time -= 1
            else:
                b.state = 22
                self.psfx(7)
        else:
            if b.hide_for > 0:
                b.hide_for -= 1
                if b.hide_for <= 0:
                    b.state, b.time = 18, 0
            elif b.state == 18:
                if there and self.touches(b) and self.vy >= 0:
                    b.state, b.time = 19, 10
                    self.psfx(8)
                    self.y, self.vx, self.vy, self.djump = b.y - 4, self.vx * 0.2, -3, self.max_djump
                    for other in self.blocks:
                        if other.tile == 23 and (other.x, other.y) == (b.x, b.y + 8):
                            self.break_floor(other)
            elif b.time > 0:
                b.time -= 1
                if b.time <= 0:
                    b.state = 18
            if b.hide_in > 0:
                b.hide_in -= 1
                if b.hide_in <= 0:
                    b.hide_for, b.state = 60, 0

    def load_items(self):
        def find(tile, dx=0):
            place = self.tiles.find(tile)
            return (place % 16 * 8 + dx, place // 16 * 8) if place >= 0 else None

        self.has_dashed = self.fruit_late = False
        self.fruit, self.phase, self.fly = 0, 0, False
        for kind, tile in ((1, 28), (2, 26)):
            if find(tile):
                self.fruit, (self.fruit_x, self.fruit_y) = kind, find(tile)
                self.fruit_start = self.fruit_y
                self.phase = 0x8000 if kind == 1 else 0
        self.fruit_v = self.fruit_r = 0
        self.fly_delay = 8
        self.got = False
        self.key, self.chest = find(8), find(20, -4)
        self.has_key, self.chest_time, self.chest_x = 0, 20, 0
        self.message, self.big_chest, self.flag = find(86), find(96), find(118, 5)
        self.index = self.wipe = self.big_state = self.big_time = self.flag_shown = 0
        self.pause, self.orb = 0, None

    def items(self):
        items = {
            "fruit": self.fruit, "key": self.key is not None and not self.has_key,
            "has key": self.has_key, "chest": self.chest is not None,
            "chest time": self.chest_time if self.tiles.find(20) >= 0 else 20,
            "big chest": self.big_state, "pause": self.pause, "orb": int(self.orb is not None),
            "max djump": self.max_djump, "message": self.index, "flag": self.flag_shown,
            "freeze": self.freeze, "sound": self.sound,
        }
        if self.fruit:
            items["fruit x"], items["fruit y"] = self.fruit_x, floor(self.fruit_y)
        if self.orb:
            items["orb y"] = floor(self.orb[0] + 0.5)
        return items

    def meets(self, x, y, w=8, h=8):
        """check(player,0,0) of an object with this hitbox"""
        px, py = self.x + 1, self.y + 3
        return (not self.spawning and not self.dead
                and px + 6 > x and py + 5 > y and px < x + w and py < y + h)

    def wave(self):
        return round(-127 * sin((self.phase >> 8) * pi / 128))

    def update_fruit(self):
        if not self.fruit:
            return
        if self.fruit == 1:
            self.fruit_r += self.fruit_v
            amount = floor(self.fruit_r + 0.5)
            self.fruit_r -= amount
            self.fruit_y += amount
            if self.fly:
                self.fly_delay -= 1
                if self.fly_delay == 0:
                    self.sfx(14, 20)
                self.fruit_v = appr(self.fruit_v, -3.5, 0.25)
                if self.fruit_y < -16:
                    self.fruit = 0
                    return
            else:
                self.fly = self.has_dashed
                self.phase = (self.phase + 3277) % 65536
                self.fruit_v = self.wave() / 256
        else:
            self.phase = (self.phase + 1638) % 65536
            self.fruit_y = self.fruit_start + self.wave() * 5 / 256
        if self.meets(self.fruit_x, self.fruit_y):
            self.fruit, self.got, self.djump = 0, True, self.max_djump
            self.sfx(13, 20)

    def update_key(self):
        if not self.has_key and self.meets(*self.key):
            self.has_key = 1
            self.sfx(23, 10)

    def update_chest(self):
        if self.has_key:
            self.chest_time -= 1
            if self.chest_time <= 0:
                self.fruit, self.fruit_late, self.phase = 2, True, 0
                self.fruit_x = self.chest_x
                self.fruit_y = self.fruit_start = self.chest[1] - 4
                self.chest = None
                self.sfx(16, 20)

    def show_special(self):
        """What the original does while it draws."""
        if self.message:
            x, y = self.message
            if self.wipe:
                self.wipe -= 1  # the game takes eight steps to remove the text
            elif self.meets(x + 4, y):
                if self.index < 136:
                    self.index += 1
                    if self.index % 2 == 0:
                        self.sfx(35)
            elif self.index:
                self.index, self.wipe = 0, 7
        elif self.flag and not self.flag_shown and self.meets(*self.flag):
            self.sfx(55, 30)
            self.flag_shown = 1
        elif self.big_chest:
            x, y = self.big_chest
            if self.big_state == 0:
                if self.meets(x, y + 8, 16) and self.solid(0, 1):
                    self.big_state, self.big_time, self.pause = 1, 60, 1
                    self.sfx(37)
                    self.vx = self.vy = 0
            elif self.big_state == 1:
                self.big_time -= 1
                if self.big_time < 0:
                    self.big_state, self.pause, self.orb = 2, 0, [y + 4, -4]
            elif self.orb:
                self.orb[1] = appr(self.orb[1], 0, 0.5)
                if self.orb[1] == 0 and self.meets(x + 4, floor(self.orb[0] + 0.5)):
                    self.freeze, self.max_djump, self.djump, self.orb = 10, 2, 2, None
                    self.sfx(51)

    def ice(self, ox, oy):
        return any(self.flags[t] & 16 for t in self.tiles_under(ox, oy))

    def spikes(self):
        x, y = self.x + 1, self.y + 3
        for tile in self.tiles_under(0, 0):
            if (tile == 17 and (y + 4) % 8 >= 6 and self.vy >= 0
                    or tile == 27 and y % 8 <= 2 and self.vy <= 0
                    or tile == 43 and x % 8 <= 2 and self.vx <= 0
                    or tile == 59 and (x + 5) % 8 >= 6 and self.vx >= 0):
                return True
        return False

    def move(self):
        self.rx += self.vx
        amount = floor(self.rx + 0.5)
        self.rx -= amount
        if self.spawning:
            self.x += amount
        else:
            for _ in range(abs(amount) + 1):
                if self.solid(sign(amount), 0):
                    self.vx = self.rx = 0
                    break
                self.x += sign(amount)
        self.ry += self.vy
        amount = floor(self.ry + 0.5)
        self.ry -= amount
        if self.spawning:
            self.y += amount
        else:
            for _ in range(abs(amount) + 1):
                if self.solid(0, sign(amount)):
                    self.vy = self.ry = 0
                    break
                self.y += sign(amount)

    def update(self, keys):
        self.sound_timer = max(0, self.sound_timer - 1)
        if self.freeze:
            self.freeze -= 1
            if self.freeze:
                return
        elif not self.dead:
            if not self.fruit_late:
                self.update_fruit()
            for item in sorted([(self.key, "key"), (self.chest, "chest")], key=lambda i: i[0] or (0, 0)):
                if item[0]:
                    self.update_key() if item[1] == "key" else self.update_chest()
            if self.orb:
                self.orb[0] += self.orb[1]
            for block in self.blocks:
                self.update_block(block)
            if not self.pause:
                self.move()
                self.spawn() if self.spawning else self.play(keys)
            if self.fruit_late:
                self.update_fruit()
            if self.freeze:
                return
        if not self.dead:
            self.show_special()
        if not self.spawning and not self.dead and not -1 <= self.x <= 121:
            self.x = max(-1, min(121, self.x))
            self.vx = 0

    def spawn(self):
        if self.state == 0:
            if self.y < self.target + 16:
                self.state, self.delay = 1, 3
        elif self.state == 1:
            self.vy += 0.5
            if self.vy > 0 and self.delay > 0:
                self.vy = 0
                self.delay -= 1
            if self.vy > 0 and self.y > self.target:
                self.y, self.vx, self.vy = self.target, 0, 0
                self.state, self.delay = 2, 5
                self.sfx(5)
        else:
            self.delay -= 1
            if self.delay < 0:
                self.spawning = False
                self.start_playing()

    def play(self, keys):
        inp = 1 if keys & RIGHT else -1 if keys & LEFT else 0
        if self.spikes() or self.y > 128:
            self.dead = True
            self.sfx(0, 12)
            return
        on_ground = self.solid(0, 1)
        jump = bool(keys & JUMP) and not self.p_jump
        self.p_jump = bool(keys & JUMP)
        self.jbuffer = 4 if jump else max(0, self.jbuffer - 1)
        dash = bool(keys & DASH) and not self.p_dash
        self.p_dash = bool(keys & DASH)
        if on_ground:
            if self.djump < self.max_djump:
                self.psfx(54)
            self.grace, self.djump = 6, self.max_djump
        elif self.grace > 0:
            self.grace -= 1
        self.dash_effect -= 1
        if self.dash_time > 0:
            self.dash_time -= 1
            self.vx = appr(self.vx, self.dtx, self.dax)
            self.vy = appr(self.vy, self.dty, self.day)
        else:
            accel = 0.4 if not on_ground else 0.05 if self.ice(0, 1) else 0.6
            if abs(self.vx) > 1:
                self.vx = appr(self.vx, sign(self.vx), 0.15)
            else:
                self.vx = appr(self.vx, inp, accel)
            if self.vx:
                self.flip = self.vx < 0
            maxfall, gravity = 2, 0.21
            if abs(self.vy) <= 0.15:
                gravity *= 0.5
            if inp and self.solid(inp, 0) and not self.ice(inp, 0):
                maxfall = 0.4
            if not on_ground:
                self.vy = appr(self.vy, maxfall, gravity)
            if self.jbuffer > 0:
                if self.grace > 0:
                    self.jbuffer = self.grace = 0
                    self.vy = -2
                    self.psfx(1)
                else:
                    wall = -1 if self.solid(-3, 0) else 1 if self.solid(3, 0) else 0
                    if wall:
                        self.psfx(2)
                        self.jbuffer = 0
                        self.vy = -2
                        self.vx = -wall * 2
            if dash:
                self.psfx(3 if self.djump > 0 else 9)
            if self.djump > 0 and dash:
                self.djump -= 1
                self.has_dashed = True
                self.dash_time, self.dash_effect = 4, 10
                v = -1 if keys & UP else 1 if keys & DOWN else 0
                full, half = 5, 5 * HALF
                if inp:
                    self.vx, self.vy = (inp * half, v * half) if v else (inp * full, 0)
                elif v:
                    self.vx, self.vy = 0, v * full
                else:
                    self.vx, self.vy = -1 if self.flip else 1, 0
                self.freeze = 2
                self.dtx, self.dty = 2 * sign(self.vx), 2 * sign(self.vy)
                self.dax = self.day = 1.5
                if self.vy < 0:
                    self.dty *= 0.75
                if self.vy:
                    self.dax *= HALF
                if self.vx:
                    self.day *= HALF
        if self.y < -4:
            self.has_left = True
