#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow"]
# ///
"""Build a Hungarian annotated how-to-play video from a Laser Squad recording.

The recording is an rtvc screen capture. The script crops it to the TVC
screen, plays parts at normal or higher speed with a caption, and freezes
on key frames with speech-bubble annotations.

    ./make_video.py RECORDING.mov OUTPUT.mp4            # full render
    ./make_video.py RECORDING.mov OUTDIR --preview      # pause stills only

Edit the TIMELINE below to change texts, timings or bubble positions.
Coordinates are in the 1440x1080 output frame.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1440, 1080
CROP = "crop=1434:1076:195:200,pad=1440:1080:3:2"
FPS = 60

FONT_DIR = Path("/System/Library/Fonts/Supplemental")
F_BOLD = str(FONT_DIR / "Arial Bold.ttf")
F_REG = str(FONT_DIR / "Arial.ttf")

YELLOW = (255, 216, 77, 255)
BLACK = (0, 0, 0, 255)
WHITE = (255, 255, 255, 255)

CAPTION_TOP = 845


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


# ---------------------------------------------------------------------------
# Timeline
#
# ("play", start, end, speed, caption)
# ("pause", t, caption, [bubbles], seconds or None)
#   bubble: dict(text=..., at=(x, y) bubble top-left, to=(x, y) arrow tip,
#                box=(x0, y0, x1, y1) highlight rectangle, w=wrap width px)
# ---------------------------------------------------------------------------

CONTROLS = "Q = fel   A = le   O = balra   P = jobbra   SPACE = tűz / választás"

TIMELINE: list[tuple] = [
    ("pause", 0.0,
     "Laser Squad – rövid útmutató|Videoton TV Computer lemezes változat",
     [dict(text="Irányítás:\nQ = fel, A = le\nO = balra, P = jobbra\nSPACE = tűz / kiválasztás\nA beépített joystick is jó,\nakkor a SPACE a tűz",
           at=(470, 380), w=520)],
     7.0),
    ("play", 0.0, 11.0, 2, "Betöltés lemezről"),
    ("pause", 11.2, "Betöltés",
     [dict(text='Írd be: LOAD "*"\nmajd nyomj ENTER-t', at=(560, 300),
           to=(420, 350), box=(110, 330, 420, 365))], None),
    ("play", 11.2, 22.0, 1, "Bevezető animáció, majd a töltőkép"),
    ("pause", 24.5, "Küldetés választása – nyomd meg a számát",
     [dict(text="1–3: a három alapküldetés", at=(1060, 380), to=(1040, 466), w=300),
      dict(text="4: mentett játék betöltése", at=(830, 560), to=(800, 586)),
      dict(text="5: kiegészítő küldetések", at=(800, 640), to=(770, 646))], None),
    ("pause", 29.5, "Kiegészítő küldetések",
     [dict(text="1–0: további küldetések, a számukkal választhatók", at=(960, 520), to=(800, 556), w=380),
      dict(text="X: vissza a főmenübe", at=(880, 20), to=(1110, 150))], None),
    ("play", 29.5, 35.5, 1, "Vissza a főmenübe"),
    ("pause", 35.5, "Most a 2-es küldetést választjuk",
     [dict(text="2: Moonbase Assault\n(Holdbázis-roham)", at=(1080, 300), to=(1100, 455),
           box=(290, 445, 1100, 485))], None),
    ("play", 35.5, 38.4, 1, ""),
    ("pause", 38.6, "Játékosok száma",
     [dict(text="1: a számítógép ellen\n2: két játékos felváltva", at=(470, 600), to=(640, 500))], 4.5),
    ("pause", 39.6, "Nehézségi szint",
     [dict(text="1 = legkönnyebb … 7 = legnehezebb", at=(420, 600), to=(640, 500), w=600)], 4.5),
    ("play", 39.6, 42.0, 1, ""),
    ("pause", 42.0, "Páncél vásárlása – minden katonának sorban",
     [dict(text="Kredit: ennyit költhetsz", at=(760, 20), to=(1200, 136)),
      dict(text="A csapat tagjai", at=(110, 740), to=(250, 690)),
      dict(text="Q / A: páncéltípus (0 = nincs)\nSPACE: jóváhagyás", at=(340, 705), to=(515, 282),
           box=(490, 235, 540, 280), w=400),
      dict(text="Páncéltípusok 1–4: védelem elöl / balra / jobbra / hátul, súly, teherbírás, ár",
           at=(800, 705), to=(900, 650), box=(595, 310, 1300, 650), w=560)], None),
    ("play", 42.0, 56.5, 3, "Páncél kiválasztása mind a 11 katonának"),
    ("pause", 57.5, "Fegyverek és lőszer vásárlása",
     [dict(text="Felső sor: O / P lapoz a tárgyak között", at=(800, 300), to=(700, 205),
           box=(110, 165, 940, 225), w=420),
      dict(text="A tárgy ára", at=(1080, 228), to=(1240, 205)),
      dict(text="Q / A: katona választása\nP: tárgy hozzáadása\nO: tárgy elvétele",
           at=(800, 420), to=(480, 450), w=420),
      dict(text="Ennyi kredited maradt", at=(760, 20), to=(1220, 120))], None),
    ("play", 57.5, 116.3, 4, "Minden katonának fegyver és tartalék lőszer"),
    ("pause", 116.3, "A vásárlás vége",
     [dict(text="Ha kész vagy: SPACE kétszer", at=(560, 300), to=(700, 196))], 4.5),
    ("play", 116.3, 121.0, 1, ""),
    ("pause", 121.5, "Felállítás – minden katonát le kell tenni a térképre",
     [dict(text="Ő következik, és ez van nála", at=(1040, 480), to=(1150, 330), w=330),
      dict(text="Fehér keret: a kurzor", at=(300, 330), to=(195, 460)),
      dict(text="Kék „D” mezők: ide állíthatod a katonákat", at=(80, 650), to=(400, 600), w=360)],
     None),
    ("play", 121.5, 156.5, 3, "Kurzor a felállítási mezőre (Q/A/O/P), majd SPACE"),
    ("pause", 158.0, "Minden kör előtt ez a menü jön",
     [dict(text="1: mentés lemezre\n2: betöltés\n3: mentés ellenőrzése\nSPACE: tovább a játékhoz",
           at=(820, 300), to=(640, 380))], None),
    ("pause", 166.0, "Kör eleji összesítő",
     [dict(text="Hányadik kör, és hány van még hátra", at=(1170, 200), to=(1130, 395), w=250),
      dict(text="Győzelmi pontok – 100 kell a győzelemhez. Holdbázis: Databank = 5, Analyser = 2 pont",
           at=(1000, 520), to=(880, 526), w=380)], None),
    ("play", 166.0, 175.3, 1, "Kurzor mód: a kurzort Q / A / O / P mozgatja"),
    ("pause", 175.5, "Kurzor mód – mi van a kurzor alatt?",
     [dict(text="Fehér keret: a kurzor", at=(60, 700), to=(470, 640), box=(460, 615, 530, 665)),
      dict(text="MAP: terep", at=(1050, 120), to=(1100, 230)),
      dict(text="UNIT: katona a kurzor alatt\nOBJECT IN USE: a kezében lévő tárgy",
           at=(640, 470), to=(1030, 560), w=360),
      dict(text="Kör és győzelmi pont", at=(1150, 720), to=(860, 812), w=240)], None),
    ("pause", 176.5, "SPACE: menü. Q / A választ, SPACE jóváhagy",
     [dict(text="SELECT: katona kiválasztása\nINFO: adatlap\nNEXTUNIT: következő katona\nSCANNER: áttekintő térkép\nEND TURN: kör vége\nCANCEL: mégse",
           at=(560, 220), to=(1020, 300), w=420)], None),
    ("pause", 179.0, "Kiválasztó mód: Q = előre, A = hátra, O / P = fordulás",
     [dict(text="AP: akciópontok – minden lépés, fordulás és lövés fogy belőle",
           at=(620, 120), to=(1030, 290), w=380),
      dict(text="Merre néz a katona", at=(860, 30), to=(1180, 240)),
      dict(text="Morál, állóképesség, sebesülés, teher, kézben lévő tárgy",
           at=(640, 420), to=(1030, 480), w=360),
      dict(text="Talaj és védelme", at=(760, 640), to=(1030, 700))], None),
    ("pause", 181.5, "Kiválasztó mód menüje",
     [dict(text="END MOVE: kész ezzel a katonával\nCHANGE: másik tárgy a kézbe\nSCANNER: áttekintő térkép\nCANCEL: vissza a mozgáshoz",
           at=(500, 220), to=(1020, 280), w=460)], None),
    ("pause", 183.5, "CHANGE: melyik tárgy legyen a kezében?",
     [dict(text="Q / A választ, SPACE jóváhagy.\nAP: ára, WT: súly, SZ: méret", at=(300, 380), to=(300, 210), w=480)],
     None),
    ("play", 183.5, 195.0, 1, "Mozgás – az AP minden lépéssel csökken"),
    ("pause", 197.0, "SCANNER – a teljes pálya",
     [dict(text="Saját katonáid és a már látott ellenségek. SPACE: vissza",
           at=(380, 640), to=(600, 560), w=520)], None),
    ("play", 197.0, 214.5, 2, "INFO: egy katona adatlapja"),
    ("pause", 216.0, "INFO – a katona adatlapja",
     [dict(text="Páncél elöl, oldalt és hátul", at=(470, 30), to=(930, 170), w=600),
      dict(text="Képességek: fegyverkészség, közelharc, ügyesség, erő, alkat, AP, morál, állóképesség",
           at=(1000, 470), to=(900, 520), w=380)], None),
    ("play", 216.0, 239.2, 2, "Fegyvercsere, majd tovább a légzsilip felé"),
    ("pause", 239.3, "Ajtó előtt új lehetőség jelenik meg",
     [dict(text="OPEN: ajtó / légzsilip kinyitása (álld elé, nézz felé)",
           at=(520, 140), to=(1030, 496), box=(1025, 478, 1175, 515), w=400)], None),
    ("play", 239.3, 408.5, 4, "A többi katona is bejut a holdbázisra"),
    ("pause", 409.0, "A kör vége",
     [dict(text="END TURN: befejezed a kört, jön az ellenfél", at=(560, 260), to=(1030, 316), w=400)],
     None),
    ("play", 409.0, 413.0, 1, ""),
    ("pause", 413.0, "Az ellenfél köre",
     [dict(text="HIDDEN MOVEMENT: rejtett mozgás – csak azt látod, amit a katonáid látnak",
           at=(320, 620), to=(500, 420), w=520)], None),
    ("play", 413.0, 477.0, 3, "2. kör – előre óvatosan"),
    ("pause", 478.0, "Ellenség a láthatáron!",
     [dict(text="1 ENEMY: egy ellenséget lát ez a katona", at=(820, 640), to=(1100, 810), w=360)],
     None),
    ("play", 478.0, 483.5, 1, "Menü → FIRE"),
    ("pause", 484.0, "Lövő mód",
     [dict(text="Csak a falak és az egységek látszanak", at=(560, 150), to=(720, 410), w=380),
      dict(text="Célkereszt: Q / A / O / P-vel a célra, majd SPACE", at=(230, 520), to=(194, 466), w=330),
      dict(text="Fegyver, AP, lőszer, és lövéstípusonként a találati esély (%) és az AP-ár",
           at=(600, 640), to=(1030, 560), w=400)], None),
    ("pause", 493.3, "Lövéstípus kiválasztása",
     [dict(text="AUTO: sorozat\nSNAP: gyors lövés\nAIM: célzott lövés (pontos, de drága)\nTHROW: dobás\nEND FIRE: kilépés",
           at=(460, 160), to=(1030, 256), w=520)], None),
    ("pause", 494.7, "Sorozatlövés",
     [dict(text="Sorozatnál egy második pontot is meg kell adni – a sorozat a két pont között megy",
           at=(560, 300), to=(1030, 230), w=420)], None),
    ("pause", 495.7, "Sorozatlövés",
     [dict(text="Hány lövés legyen? Q / A állítja, SPACE: tűz!", at=(600, 300), to=(1060, 230), w=400)],
     None),
    ("play", 495.7, 504.0, 1, "Tűz!"),
    ("play", 504.0, 541.2, 2, "Még egy sorozat, aztán a következő katona"),
    ("pause", 541.5, "Elfogyott az AP",
     [dict(text="NOT ENOUGH ACTION POINTS: ennek a katonának ebben a körben már nincs elég akciópontja",
           at=(560, 300), to=(1030, 220), w=420)], None),
    ("play", 541.5, 681.5, 4, "Tovább a bázisban, majd END TURN"),
    ("pause", 682.0, "Lehetőségi tűz (opportunity fire)",
     [dict(text="Ha egy katonának a kör végén maradt elég AP-je, az ellenfél körében is lőhet, amikor ellenséget lát",
           at=(560, 560), to=(1030, 300), w=440)], None),
    ("play", 682.0, 694.0, 2, "Az ellenfél köre folytatódik"),
    ("pause", 694.5, "3. kör",
     [dict(text="Az ellenfél 11 győzelmi pontot szerzett", at=(700, 560), to=(560, 470), w=420)], None),
    ("play", 694.5, 716.0, 3, "Anderson rakétavetővel"),
    ("pause", 717.0, "Rakétavető",
     [dict(text="Egy rakéta, nagy robbanás. N.A.: sorozatot nem tud lőni", at=(560, 560), to=(1030, 330), w=420)],
     None),
    ("play", 717.0, 726.3, 1, "AIM: célzott lövés?"),
    ("pause", 726.6, "Nincs elég AP a célzott lövéshez",
     [dict(text="Akkor gyors lövés (SNAP)", at=(560, 300), to=(1030, 220))], 4.5),
    ("play", 726.6, 747.0, 1, "SNAP – tűz!"),
    ("pause", 747.0, "Találat!",
     [dict(text="Egy Analyser megsemmisült: +2 győzelmi pont (VP)", at=(560, 700), to=(720, 812), w=520)],
     None),
    ("play", 747.0, 751.0, 1, ""),
    ("pause", 751.5, "Kurzor egy földön fekvő tárgyon",
     [dict(text="OBJECT: DEAD BODY – egy legyőzött ellenség", at=(620, 120), to=(1030, 370), w=380)],
     None),
    ("play", 751.5, 774.9, 2, "És így tovább, amíg valaki el nem éri a 100 győzelmi pontot"),
    ("pause", 774.5, "Jó játékot!",
     [dict(text="Holdbázis-roham: semmisítsd meg a Databankokat (5 pont) és az Analysereket (2 pont). 100 pont kell a győzelemhez.",
           at=(400, 300), w=560)], 7.0),
]


# ---------------------------------------------------------------------------
# Drawing
# ---------------------------------------------------------------------------


def wrap(draw: ImageDraw.ImageDraw, text: str, fnt, width: int) -> list[str]:
    lines: list[str] = []
    for para in text.split("\n"):
        words = para.split(" ")
        cur = ""
        for w in words:
            cand = (cur + " " + w).strip()
            if draw.textlength(cand, font=fnt) <= width or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


def caption_layer(caption: str, badge: str | None) -> Image.Image:
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if caption:
        title, _, sub = caption.partition("|")
        f1 = font(F_BOLD, 40)
        f2 = font(F_REG, 32)
        y = CAPTION_TOP + 20
        for line in wrap(d, title, f1, W - 120):
            tw = d.textlength(line, font=f1)
            d.text(((W - tw) / 2, y), line, font=f1, fill=YELLOW)
            y += 50
        if sub:
            for line in wrap(d, sub, f2, W - 120):
                tw = d.textlength(line, font=f2)
                d.text(((W - tw) / 2, y), line, font=f2, fill=WHITE)
                y += 42
    if badge:
        fb = font(F_BOLD, 26)
        tw = d.textlength(badge, font=fb)
        x1, y0 = W - 24, 20
        x0 = x1 - tw - 70
        d.rounded_rectangle((x0, y0, x1, y0 + 44), radius=10, fill=(40, 40, 40, 230))
        # icon
        ix = x0 + 16
        if badge == "megállítva":
            d.rectangle((ix, y0 + 11, ix + 7, y0 + 33), fill=YELLOW)
            d.rectangle((ix + 14, y0 + 11, ix + 21, y0 + 33), fill=YELLOW)
        else:
            d.polygon([(ix, y0 + 11), (ix + 13, y0 + 22), (ix, y0 + 33)], fill=YELLOW)
            d.polygon([(ix + 12, y0 + 11), (ix + 25, y0 + 22), (ix + 12, y0 + 33)], fill=YELLOW)
        d.text((ix + 38, y0 + 8), badge, font=fb, fill=WHITE)
    return img


def nearest_edge_point(rect, pt):
    x0, y0, x1, y1 = rect
    px, py = pt
    cx = min(max(px, x0), x1)
    cy = min(max(py, y0), y1)
    if x0 < px < x1 and y0 < py < y1:
        return ((x0 + x1) / 2, (y0 + y1) / 2)
    return (cx, cy)


def draw_bubbles(img: Image.Image, bubbles: list[dict]) -> None:
    d = ImageDraw.Draw(img)
    fnt = font(F_BOLD, 28)
    # highlight boxes first
    for b in bubbles:
        if "box" in b:
            x0, y0, x1, y1 = b["box"]
            d.rounded_rectangle((x0 - 4, y0 - 4, x1 + 4, y1 + 4), radius=8, outline=BLACK, width=9)
            d.rounded_rectangle((x0 - 4, y0 - 4, x1 + 4, y1 + 4), radius=8, outline=YELLOW, width=5)
    rects = []
    for b in bubbles:
        width = b.get("w", 400)
        lines = wrap(d, b["text"], fnt, width)
        tw = max(d.textlength(l, font=fnt) for l in lines)
        lh = 36
        pad = 16
        x, y = b["at"]
        rect = (x, y, x + tw + 2 * pad, y + lh * len(lines) + 2 * pad - 6)
        rects.append((b, rect, lines, pad, lh))
    # arrows under the bubbles
    for b, rect, *_ in rects:
        if "to" in b:
            start = nearest_edge_point(rect, b["to"])
            end = b["to"]
            d.line([start, end], fill=BLACK, width=11)
            d.line([start, end], fill=YELLOW, width=6)
            r = 9
            d.ellipse((end[0] - r - 2, end[1] - r - 2, end[0] + r + 2, end[1] + r + 2), fill=BLACK)
            d.ellipse((end[0] - r, end[1] - r, end[0] + r, end[1] + r), fill=YELLOW)
    for b, rect, lines, pad, lh in rects:
        d.rounded_rectangle(rect, radius=14, fill=YELLOW, outline=BLACK, width=3)
        y = rect[1] + pad - 2
        for l in lines:
            d.text((rect[0] + pad, y), l, font=fnt, fill=BLACK)
            y += lh


def pause_seconds(caption: str, bubbles: list[dict]) -> float:
    chars = len(caption) + sum(len(b["text"]) for b in bubbles)
    return max(4.0, min(14.0, 2.5 + chars * 0.055))


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def grab(rec: Path, t: float, out: Path) -> None:
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(rec),
         "-frames:v", "1", "-vf", CROP, str(out)])


ENC = ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
       "-r", str(FPS), "-an"]


def render_pause(rec: Path, item: tuple, work: Path, idx: int, preview: bool) -> Path:
    _, t, caption, bubbles, secs = item
    frame = work / f"frame{idx:03d}.png"
    grab(rec, t, frame)
    img = Image.open(frame).convert("RGBA")
    img.alpha_composite(caption_layer(caption, "megállítva"))
    draw_bubbles(img, bubbles)
    if preview:
        g = ImageDraw.Draw(img)
        for x in range(0, W, 100):
            g.line([(x, 0), (x, H)], fill=(255, 0, 0, 90))
        for y in range(0, H, 100):
            g.line([(0, y), (W, y)], fill=(255, 0, 0, 90))
    still = work / f"pause{idx:03d}.png"
    img.convert("RGB").save(still)
    if preview:
        return still
    secs = secs or pause_seconds(caption, bubbles)
    clip = work / f"clip{idx:03d}.mp4"
    run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", str(FPS), "-t", f"{secs:.2f}",
         "-i", str(still), *ENC, str(clip)])
    return clip


def render_play(rec: Path, item: tuple, work: Path, idx: int) -> Path:
    _, a, b, speed, caption = item
    badge = f"{speed}× gyorsítva" if speed != 1 else None
    layer = work / f"cap{idx:03d}.png"
    caption_layer(caption, badge).save(layer)
    clip = work / f"clip{idx:03d}.mp4"
    vf = f"[0:v]{CROP},setpts=(PTS-STARTPTS)/{speed},fps={FPS}[v];[v][1:v]overlay=0:0[o]"
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", str(rec),
         "-i", str(layer), "-filter_complex", vf, "-map", "[o]", *ENC, str(clip)])
    return clip


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("recording", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--preview", action="store_true", help="write annotated pause stills to OUTPUT dir")
    args = ap.parse_args()

    if args.preview:
        args.output.mkdir(parents=True, exist_ok=True)
        for i, item in enumerate(TIMELINE):
            if item[0] == "pause":
                render_pause(args.recording, item, args.output, i, preview=True)
        return 0

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        clips = []
        for i, item in enumerate(TIMELINE):
            print(f"[{i + 1}/{len(TIMELINE)}] {item[0]} {item[1]}", file=sys.stderr)
            if item[0] == "pause":
                clips.append(render_pause(args.recording, item, work, i, preview=False))
            else:
                clips.append(render_play(args.recording, item, work, i))
        lst = work / "list.txt"
        lst.write_text("".join(f"file '{c}'\n" for c in clips))
        run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
             "-c", "copy", "-movflags", "+faststart", str(args.output)])
    print(f"wrote {args.output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
