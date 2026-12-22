"""Reference model of the player, straight from the cartridge's Lua.

Only what decides the player's position: "player", "player_spawn", obj.move,
and the tile and spike tests. Rooms with platforms, springs, or balloons are
not modelled.
"""

from __future__ import annotations

from math import floor

from emulator import DASH, DOWN, JUMP, LEFT, RIGHT, UP

HALF = 0.70710678118


def appr(value, target, amount):
    return max(value - amount, target) if value > target else min(value + amount, target)


def sign(value):
    return (value > 0) - (value < 0)


class Model:
    def __init__(self, cart, room):
        self.tiles, self.flags = cart.room(room), cart.flags
        wall = self.tiles.find(64)
        self.wall = (wall % 16 * 8, wall // 16 * 8) if wall >= 0 else None
        spawn = self.tiles.index(1)
        self.x, self.target = spawn % 16 * 8, spawn // 16 * 8
        self.y, self.vx, self.vy, self.rx, self.ry = 128, 0, -4, 0, 0
        self.state, self.delay, self.spawning = 0, 0, True
        self.freeze, self.dead, self.has_left = 0, False, False
        self.flip = False
        self.start_playing()

    def start_playing(self):
        self.p_jump = self.p_dash = False
        self.grace = self.jbuffer = self.dash_time = 0
        self.dash_effect = 0
        self.djump = 1
        self.rx = self.ry = 0

    def tiles_under(self, ox, oy):
        x, y = self.x + 1 + ox, self.y + 3 + oy
        for i in range(max(0, x // 8), min(15, (x + 5) // 8) + 1):
            for j in range(max(0, y // 8), min(15, (y + 4) // 8) + 1):
                yield self.tiles[j * 16 + i]

    def solid(self, ox, oy):
        if any(self.flags[t] & 1 for t in self.tiles_under(ox, oy)):
            return True
        if self.wall:
            x, y = self.x + 1 + ox, self.y + 3 + oy
            wx, wy = self.wall
            return wx + 16 > x and wy + 16 > y and wx < x + 6 and wy < y + 5
        return False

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
        if self.freeze:
            self.freeze -= 1
            if self.freeze:
                return
        elif not self.dead:
            self.move()
            self.spawn() if self.spawning else self.play(keys)
            if self.freeze:
                return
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
        else:
            self.delay -= 1
            if self.delay < 0:
                self.spawning = False
                self.start_playing()

    def play(self, keys):
        inp = 1 if keys & RIGHT else -1 if keys & LEFT else 0
        if self.spikes() or self.y > 128:
            self.dead = True
            return
        on_ground = self.solid(0, 1)
        jump = bool(keys & JUMP) and not self.p_jump
        self.p_jump = bool(keys & JUMP)
        self.jbuffer = 4 if jump else max(0, self.jbuffer - 1)
        dash = bool(keys & DASH) and not self.p_dash
        self.p_dash = bool(keys & DASH)
        if on_ground:
            self.grace, self.djump = 6, 1
        elif self.grace > 0:
            self.grace -= 1
        self.dash_effect -= 1
        if self.dash_time > 0:
            self.dash_time -= 1
            self.vx = appr(self.vx, self.dtx, self.dax)
            self.vy = appr(self.vy, self.dty, self.day)
        else:
            accel = 0.6 if on_ground else 0.4
            if abs(self.vx) > 1:
                self.vx = appr(self.vx, sign(self.vx), 0.15)
            else:
                self.vx = appr(self.vx, inp, accel)
            if self.vx:
                self.flip = self.vx < 0
            maxfall, gravity = 2, 0.21
            if abs(self.vy) <= 0.15:
                gravity *= 0.5
            if inp and self.solid(inp, 0):
                maxfall = 0.4
            if not on_ground:
                self.vy = appr(self.vy, maxfall, gravity)
            if self.jbuffer > 0:
                if self.grace > 0:
                    self.jbuffer = self.grace = 0
                    self.vy = -2
                else:
                    wall = -1 if self.solid(-3, 0) else 1 if self.solid(3, 0) else 0
                    if wall:
                        self.jbuffer = 0
                        self.vy = -2
                        self.vx = -wall * 2
            if self.djump > 0 and dash:
                self.djump -= 1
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
