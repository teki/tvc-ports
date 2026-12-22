"""Compose the start screen: the original logo, credits, and the controls."""

from __future__ import annotations

TITLE_ROOM = 31
LOGO_ROW = 6
WHITE, GREY, BLUE = 7, 6, 12  # PICO-8 colours

# (row, column or None for centred, colour, text)
TEXT = [
    (45, None, GREY, "ORIGINAL GAME BY"),
    (52, None, WHITE, "MADDY THORSON + NOEL BERRY"),
    (66, 14, BLUE, "CURSOR KEYS"), (66, 66, GREY, "MOVE AND AIM"),
    (74, 14, BLUE, "C OR FIRE"), (74, 66, GREY, "JUMP"),
    (82, 14, BLUE, "X OR ACCEL"), (82, 66, GREY, "DASH"),
    (90, 14, BLUE, "T"), (90, 66, GREY, "GAME SPEED"),
    (98, 14, BLUE, "B / N"), (98, 66, GREY, "SKIP ROOMS"),
    (106, 14, BLUE, "ESC"), (106, 66, GREY, "THIS SCREEN"),
    (119, None, WHITE, "PRESS C OR X TO START"),
]

# 3 x 5 pixels, five rows of three.
FONT = {
    "A": "### #.# ### #.# #.#", "B": "##. #.# ##. #.# ##.", "C": ".## #.. #.. #.. .##",
    "D": "##. #.# #.# #.# ##.", "E": "### #.. ##. #.. ###", "F": "### #.. ##. #.. #..",
    "G": ".## #.. #.# #.# .##", "H": "#.# #.# ### #.# #.#", "I": "### .#. .#. .#. ###",
    "J": "### .#. .#. .#. ##.", "K": "#.# #.# ##. #.# #.#", "L": "#.. #.. #.. #.. ###",
    "M": "### ### #.# #.# #.#", "N": "##. #.# #.# #.# #.#", "O": ".#. #.# #.# #.# .#.",
    "P": "### #.# ### #.. #..", "Q": ".#. #.# #.# ##. .##", "R": "##. #.# ##. #.# #.#",
    "S": ".## #.. ### ..# ##.", "T": "### .#. .#. .#. .#.", "U": "#.# #.# #.# #.# .##",
    "V": "#.# #.# #.# .#. .#.", "W": "#.# #.# ### ### #.#", "X": "#.# #.# .#. #.# #.#",
    "Y": "#.# #.# ### ..# ###", "Z": "### ..# .#. #.. ###", "+": "... .#. ### .#. ...",
    "0": "### #.# #.# #.# ###", "1": "##. .#. .#. .#. ###", "2": "### ..# ### #.. ###",
    "3": "### ..# .## ..# ###", "4": "#.# #.# ### ..# ..#", "5": "### #.. ### ..# ###",
    "6": "#.. #.. ### #.# ###", "7": "### ..# ..# ..# ..#", "8": "### #.# ### #.# ###",
    "9": "### #.# ### ..# ..#", ":": "... .#. ... .#. ...", "-": "... ... ### ... ...",
    "/": "..# ..# .#. #.. #..", " ": "... ... ... ... ...",
}


def title_pixels(cart) -> list[list[int]]:
    """Return 128 rows of 128 PICO-8 colours."""
    picture = [[0] * 128 for _ in range(128)]
    room = cart.room(TITLE_ROOM)
    top = min(i // 16 for i, tile in enumerate(room) if tile) * 8
    for i, tile in enumerate(room):
        if cart.flags[tile] & 2:
            for y, row in enumerate(cart.sprite(tile)):
                for x, value in enumerate(row):  # the original also shifts it by 4
                    picture[i // 16 * 8 - top + LOGO_ROW + y][i % 16 * 8 + x - 4] = value
    for row, column, colour, text in TEXT:
        x = (129 - 4 * len(text)) // 2 if column is None else column
        for character in text:
            for y, line in enumerate(FONT[character].split()):
                for dx, dot in enumerate(line):
                    if dot == "#":
                        picture[row + y][x + dx] = colour
            x += 4
    return picture
