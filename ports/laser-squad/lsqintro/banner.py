#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10"]
# ///
"""Draw banner.tvc: a space marine firing a laser at a combat robot on a strange world.

The banner is 90 lines of 128 16-color pixels. A TVC 16-color pixel shows
about 2.5 times as wide as it is tall, so the scene is drawn on a canvas of
10 x 4 units a pixel, which keeps shapes in proportion, and each pixel takes
the color most of its block has. Every color is one of the 16 TVC colors.

    ./banner.py            writes banner.tvc and build/banner-preview.png
"""

from __future__ import annotations

import collections
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
WIDTH, HEIGHT = 128, 90
SX, SY = 10, 4  # canvas units a pixel
CW, CH = WIDTH * SX, HEIGHT * SY


def tvc(i: int, g: int, r: int, b: int) -> tuple[int, int, int]:
    level = 255 if i else 127
    return (r * level, g * level, b * level)


# The 16-color palette, by name: dim (I=0) and bright (I=1) of each hue.
C = {
    "black": (0, 0, 0),
    "navy": tvc(0, 0, 0, 1),
    "maroon": tvc(0, 0, 1, 0),
    "purple": tvc(0, 0, 1, 1),
    "darkgreen": tvc(0, 1, 0, 0),
    "teal": tvc(0, 1, 0, 1),
    "olive": tvc(0, 1, 1, 0),
    "grey": tvc(0, 1, 1, 1),
    "blue": tvc(1, 0, 0, 1),
    "red": tvc(1, 0, 1, 0),
    "magenta": tvc(1, 0, 1, 1),
    "green": tvc(1, 1, 0, 0),
    "cyan": tvc(1, 1, 0, 1),
    "yellow": tvc(1, 1, 1, 0),
    "white": tvc(1, 1, 1, 1),
}
IGRB = {rgb: (i, g, r, b) for i in (0, 1) for g in (0, 1) for r in (0, 1) for b in (0, 1)
        for rgb in [tvc(i, g, r, b)] if rgb != (0, 0, 0) or (i, g, r, b) == (0, 0, 0, 0)}


def px(x: float, y: float) -> tuple[float, float]:
    """Pixel coordinates to canvas units."""
    return (x * SX, y * SY)


def box(x0: float, y0: float, x1: float, y1: float) -> list[float]:
    return [x0 * SX, y0 * SY, x1 * SX, y1 * SY]


def poly(draw: ImageDraw.ImageDraw, points, color: str) -> None:
    draw.polygon([px(x, y) for x, y in points], fill=C[color])


def ellipse(draw: ImageDraw.ImageDraw, cx: float, cy: float, rx: float, ry: float, color: str) -> None:
    """An ellipse in pixels; rx = ry / 2.5 looks round on screen."""
    draw.ellipse(box(cx - rx, cy - ry, cx + rx, cy + ry), fill=C[color])


def round_r(r: float) -> float:
    """Horizontal pixel radius that looks as wide as r lines are tall."""
    return r * SY / SX


def sky(draw: ImageDraw.ImageDraw, rng: random.Random) -> None:
    # Black space over a navy glow at the horizon, its edge broken up by
    # scattered navy pixels.
    draw.rectangle(box(0, 0, WIDTH, HEIGHT), fill=C["black"])
    draw.rectangle(box(0, 48, WIDTH, HEIGHT), fill=C["navy"])
    for y in range(40, 48):
        for x in range(WIDTH):
            if rng.random() < (y - 39) / 10:
                draw.rectangle(box(x, y, x + 1, y + 1), fill=C["navy"])
    for _ in range(80):
        x, y = rng.randrange(WIDTH), rng.randrange(52)
        color = rng.choice(["white", "grey", "grey", "grey", "cyan", "yellow"])
        draw.rectangle(box(x, y, x + 1, y + 1), fill=C[color])


def planet(draw: ImageDraw.ImageDraw) -> None:
    # A banded, ringed gas giant high in the middle of the sky.
    cx, cy, r = 66, 15, 14
    rx = round_r(r)
    draw.ellipse(box(cx - rx - 10, cy - 2, cx + rx + 10, cy + 5), outline=C["olive"], width=6)
    for i, color in enumerate(["maroon", "red", "yellow", "red", "olive", "red", "maroon"]):
        top = cy - r + i * (2 * r) / 7
        clip = Image.new("1", (CW, CH), 0)
        ImageDraw.Draw(clip).ellipse(box(cx - rx, cy - r, cx + rx, cy + r), fill=1)
        band = Image.new("1", (CW, CH), 0)
        ImageDraw.Draw(band).rectangle(box(0, top, WIDTH, top + 2 * r / 7 + 0.5), fill=1)
        draw.bitmap((0, 0), Image.composite(band, Image.new("1", (CW, CH), 0), clip), fill=C[color])
    # Shadowed limb on the left.
    shade = Image.new("1", (CW, CH), 0)
    sd = ImageDraw.Draw(shade)
    sd.ellipse(box(cx - rx, cy - r, cx + rx, cy + r), fill=1)
    sd.ellipse(box(cx - rx + 1.6, cy - r - 2, cx + rx + 4, cy + r + 2), fill=0)
    draw.bitmap((0, 0), shade, fill=C["maroon"])
    # The front of the ring, across the planet.
    draw.arc(box(cx - rx - 10, cy - 2, cx + rx + 10, cy + 5), 0, 180, fill=C["yellow"], width=6)
    # A small moon.
    ellipse(draw, 112, 10, round_r(5), 5, "grey")
    ellipse(draw, 111.4, 9, round_r(4), 4, "white")
    draw.rectangle(box(111, 10, 112, 11), fill=C["grey"])


def ground(draw: ImageDraw.ImageDraw, rng: random.Random) -> None:
    # Far mesas in silhouette, then rocky red ground with craters.
    poly(draw, [(0, 60), (6, 59), (10, 52), (22, 51), (26, 58), (46, 59), (52, 49), (64, 48),
                (68, 57), (90, 58), (95, 53), (106, 52), (110, 59), (128, 58), (128, 90), (0, 90)], "purple")
    for x0, x1, y in ((10, 22, 51), (52, 64, 48), (95, 106, 52)):
        draw.rectangle(box(x0, y, x1, y + 1), fill=C["magenta"])
    poly(draw, [(0, 68), (18, 65), (40, 67), (66, 64), (92, 66), (128, 63), (128, 90), (0, 90)], "maroon")
    poly(draw, [(0, 68), (18, 65), (40, 67), (66, 64), (92, 66), (128, 63), (128, 64.5),
                (92, 67.5), (66, 65.5), (40, 68.5), (18, 66.5), (0, 69.5)], "red")
    for cx, cy, r in ((46, 81, 4), (78, 86, 3), (114, 79, 3.5), (30, 72, 2)):
        ellipse(draw, cx, cy, round_r(r) * 2.6, r, "red")
        ellipse(draw, cx, cy + 0.8, round_r(r) * 2.3, r * 0.7, "black")
    for _ in range(60):
        x, y = rng.randrange(WIDTH), rng.randrange(70, HEIGHT)
        draw.rectangle(box(x, y, x + 1, y + 1), fill=C[rng.choice(["red", "purple", "olive", "black"])])


def marine(draw: ImageDraw.ImageDraw) -> None:
    """A space marine in a white suit, facing right, firing a rifle."""
    x = 10  # left edge of the figure, in pixels
    # Backpack.
    draw.rectangle(box(x + 2, 42, x + 5, 57), fill=C["grey"])
    draw.rectangle(box(x + 2, 44, x + 3, 55), fill=C["teal"])
    draw.rectangle(box(x + 3, 39, x + 4, 42), fill=C["grey"])  # antenna
    draw.rectangle(box(x + 3, 37, x + 4, 39), fill=C["red"])
    # Legs, apart, with boots.
    poly(draw, [(x + 6, 60), (x + 9, 60), (x + 7.5, 75), (x + 4.5, 75)], "grey")
    poly(draw, [(x + 9, 60), (x + 12, 60), (x + 14.5, 75), (x + 11.5, 75)], "white")
    draw.rectangle(box(x + 9, 66, x + 13, 68), fill=C["grey"])  # knee pad
    for bx in (x + 3, x + 11):
        draw.rectangle(box(bx, 75, bx + 6, 80), fill=C["blue"])
        draw.rectangle(box(bx, 75, bx + 6, 76), fill=C["cyan"])
    # Torso: shaded on the left, a belt with a buckle.
    draw.rectangle(box(x + 5, 41, x + 12, 60), fill=C["white"])
    draw.rectangle(box(x + 5, 41, x + 6.5, 60), fill=C["grey"])
    draw.rectangle(box(x + 5, 57, x + 12, 59), fill=C["blue"])
    draw.rectangle(box(x + 8, 57, x + 9, 59), fill=C["yellow"])
    draw.rectangle(box(x + 9, 50, x + 11, 53), fill=C["red"])  # badge
    # Helmet: a round bowl with the visor facing right.
    ellipse(draw, x + 9, 33, round_r(8), 8, "grey")
    ellipse(draw, x + 9.3, 32.6, round_r(7), 7, "white")
    poly(draw, [(x + 9.5, 29), (x + 11.6, 29.5), (x + 12.4, 33), (x + 11.6, 37), (x + 9.5, 37.5)], "cyan")
    draw.rectangle(box(x + 10.5, 30, x + 11.5, 32), fill=C["white"])
    draw.rectangle(box(x + 9.5, 35, x + 12, 37), fill=C["teal"])
    draw.rectangle(box(x + 7, 40, x + 11, 42), fill=C["blue"])  # collar
    # Rear arm to the grip.
    poly(draw, [(x + 7, 42), (x + 10, 42), (x + 17, 49), (x + 15, 52)], "grey")
    # The rifle, butt at the shoulder.
    draw.rectangle(box(x + 7, 44, x + 28, 48.5), fill=C["grey"])
    draw.rectangle(box(x + 7, 44, x + 28, 45), fill=C["white"])
    draw.rectangle(box(x + 28, 45, x + 33, 47.5), fill=C["white"])  # barrel
    draw.rectangle(box(x + 15, 48, x + 17, 53), fill=C["grey"])  # grip
    draw.rectangle(box(x + 19, 41.5, x + 24, 44), fill=C["blue"])  # sight
    draw.rectangle(box(x + 20, 46, x + 22, 47), fill=C["red"])
    draw.rectangle(box(x + 15, 51, x + 17, 53), fill=C["blue"])  # glove
    # Front arm under the fore-end.
    poly(draw, [(x + 10, 43), (x + 13, 43), (x + 24, 48), (x + 22, 51)], "white")
    draw.rectangle(box(x + 22, 47.5, x + 25, 50.5), fill=C["blue"])  # glove


def laser(draw: ImageDraw.ImageDraw) -> None:
    x0, x1, y = 44, 96, 46.25
    draw.rectangle(box(x0, y - 1.5, x1, y + 1.5), fill=C["red"])
    draw.rectangle(box(x0, y - 0.5, x1, y + 0.5), fill=C["yellow"])
    # Muzzle flash.
    poly(draw, [(45, 40), (47, 45), (52, 46.25), (47, 47.5), (45, 53), (43, 47.5), (41, 46.25), (43, 45)], "yellow")
    ellipse(draw, 45, 46.25, round_r(2.5), 2.5, "white")


def robot(draw: ImageDraw.ImageDraw) -> None:
    """A two-legged combat robot on the right, facing left, hit by the beam."""
    x = 98
    # Legs: thighs, knee joints, shins and wide feet.
    for lx in (x + 6, x + 13):
        draw.rectangle(box(lx, 60, lx + 3, 67), fill=C["olive"])
        draw.rectangle(box(lx - 0.5, 66, lx + 3.5, 69), fill=C["grey"])
        draw.rectangle(box(lx + 0.5, 69, lx + 2.5, 75), fill=C["olive"])
        draw.rectangle(box(lx - 2, 75, lx + 4, 79), fill=C["grey"])
        draw.rectangle(box(lx - 2, 75, lx + 4, 76), fill=C["white"])
    draw.rectangle(box(x + 6, 58, x + 16, 61), fill=C["grey"])  # hips
    # Torso: an armoured box lit from the left, with a vent and hazard stripes.
    draw.rectangle(box(x + 4, 39, x + 18, 58), fill=C["olive"])
    draw.rectangle(box(x + 4, 39, x + 18, 40.5), fill=C["yellow"])
    draw.rectangle(box(x + 4, 39, x + 5, 58), fill=C["yellow"])
    draw.rectangle(box(x + 9, 49, x + 16, 55), fill=C["teal"])
    for vy in (50, 52, 54):
        draw.rectangle(box(x + 9, vy, x + 16, vy + 0.6), fill=C["black"])
    for k in range(4):
        poly(draw, [(x + 5 + 3 * k, 56), (x + 6.5 + 3 * k, 56), (x + 5.5 + 3 * k, 58), (x + 4 + 3 * k, 58)], "black")
    for rx_, ry_ in ((x + 7, 42), (x + 16, 42), (x + 16, 47)):
        draw.rectangle(box(rx_, ry_, rx_ + 1, ry_ + 1), fill=C["grey"])
    # Head: a dome with a red visor slit facing left and an antenna.
    draw.rectangle(box(x + 8, 31, x + 15, 39), fill=C["grey"])
    draw.rectangle(box(x + 8, 31, x + 15, 32), fill=C["white"])
    draw.rectangle(box(x + 7, 34, x + 12, 36), fill=C["red"])
    draw.rectangle(box(x + 7.5, 34.5, x + 9, 35.5), fill=C["white"])
    draw.rectangle(box(x + 13, 25, x + 14, 31), fill=C["grey"])
    draw.rectangle(box(x + 12.6, 23, x + 14.4, 25), fill=C["red"])
    # Gun arm pointing at the marine; the far arm hangs behind.
    draw.rectangle(box(x + 18, 41, x + 21, 55), fill=C["grey"])
    draw.rectangle(box(x + 0, 41, x + 4, 45), fill=C["grey"])  # shoulder
    draw.rectangle(box(x - 6, 51, x + 3, 55), fill=C["olive"])
    draw.rectangle(box(x - 2, 44, x + 1, 52), fill=C["grey"])
    draw.rectangle(box(x - 10, 52, x - 6, 54), fill=C["grey"])  # muzzle
    draw.rectangle(box(x - 6, 51, x + 3, 52), fill=C["yellow"])
    # Sparks thrown off by the hit.
    for sx, sy in ((x + 2, 34), (x + 5, 30), (x + 1, 59), (x + 4, 62), (x - 3, 37), (x + 19, 36)):
        draw.rectangle(box(sx, sy, sx + 1, sy + 1), fill=C["yellow"])
    for sx, sy in ((x + 3, 32), (x - 2, 60)):
        draw.rectangle(box(sx, sy, sx + 1, sy + 1), fill=C["white"])
    # Burst where the beam hits.
    cx, cy = 97, 46.25
    rays = []
    for k in range(16):
        a = k * math.pi / 8
        r = 13 if k % 2 == 0 else 5
        rays.append((cx + round_r(r) * math.cos(a), cy + r * math.sin(a)))
    poly(draw, rays, "red")
    rays = []
    for k in range(16):
        a = k * math.pi / 8 + 0.2
        r = 8 if k % 2 == 0 else 3
        rays.append((cx + round_r(r) * math.cos(a), cy + r * math.sin(a)))
    poly(draw, rays, "yellow")
    ellipse(draw, cx, cy, round_r(2), 2, "white")


def render() -> list[tuple[int, int, int]]:
    rng = random.Random(1987)
    canvas = Image.new("RGB", (CW, CH), C["black"])
    draw = ImageDraw.Draw(canvas)
    sky(draw, rng)
    planet(draw)
    ground(draw, rng)
    laser(draw)
    marine(draw)
    robot(draw)
    data = canvas.load()
    pixels = []
    for y in range(HEIGHT):
        for x in range(WIDTH):
            votes = collections.Counter(
                data[x * SX + dx, y * SY + dy] for dx in range(SX) for dy in range(SY)
            )
            pixels.append(votes.most_common(1)[0][0])
    return pixels


def encode(pixels: list[tuple[int, int, int]]) -> bytes:
    """Two pixels a byte: left in bits 7, 5, 3, 1 and right in 6, 4, 2, 0 (I, G, R, B)."""
    out = bytearray()
    for left, right in zip(pixels[0::2], pixels[1::2]):
        li, lg, lr, lb = IGRB[left]
        ri, rg, rr, rb = IGRB[right]
        out.append(li << 7 | ri << 6 | lg << 5 | rg << 4 | lr << 3 | rr << 2 | lb << 1 | rb)
    return bytes(out)


def main() -> None:
    pixels = render()
    data = encode(pixels)
    assert len(data) == 5760
    (ROOT / "banner.tvc").write_bytes(data)
    preview = Image.new("RGB", (WIDTH, HEIGHT))
    preview.putdata(pixels)
    (ROOT / "build").mkdir(exist_ok=True)
    preview.resize((WIDTH * 5, HEIGHT * 2), Image.NEAREST).save(ROOT / "build" / "banner-preview.png")
    print("banner.tvc written; preview in build/banner-preview.png")


if __name__ == "__main__":
    main()
