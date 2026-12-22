"""Convert PICO-8 sound effects to tones for the TVC's one square wave.

A converted sound is a list of three-byte entries: TV frames, divisor bits
0-7, and volume (high half) with divisor bits 8-11. 0 ends it. Waveforms
only differ in volume; noise becomes a new random tone in every frame.
"""

from __future__ import annotations

import random

# Those the game plays, except music. psfx() and sfx() in the cartridge.
USED = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 13, 14, 15, 16, 23, 35, 37, 38, 51, 54, 55)
BUFFER = 112  # SNDBUF
FRAME = 62_800 / 3_125_000
TICK = 183 / 22_050  # unit of the speed of a sound
NOISE, SLIDE, VIBRATO, FADE_OUT = 6, 1, 2, 5
LOUDNESS = (0.8, 0.8, 0.9, 0.9, 0.9, 0.7, 0.7, 0.8)  # square waves sound louder


def notes(cart, number) -> tuple[int, list[tuple[int, int, int, int]]]:
    """Return the speed and (pitch, waveform, volume, effect) up to the end."""
    data = cart.rom[0x3200 + number * 68 :][:68]
    values = [data[i] | data[i + 1] << 8 for i in range(0, 64, 2)]
    result = [(v & 63, v >> 6 & 7, v >> 9 & 7, v >> 12 & 7) for v in values]
    while result and not result[-1][2]:
        result.pop()
    return data[65], result


def tone(pitch: float, volume: int) -> tuple[int, int]:
    divisor = 4096 - round(195_312.5 / (440 * 2 ** ((pitch - 33) / 12)))
    return divisor & 255, volume << 4 | divisor >> 8


def convert(cart, number) -> bytes:
    speed, sound = notes(cart, number)
    rng, frames = random.Random(number), []
    length = speed * TICK
    for frame in range(int(len(sound) * length / FRAME) + 1):
        index, part = divmod(frame * FRAME / length, 1)
        if index >= len(sound):
            break
        pitch, waveform, volume, effect = sound[int(index)]
        if not volume:
            frames.append((255, 15))  # a stopped divisor, silent
            continue
        if waveform == NOISE:
            pitch = min(63, max(0, pitch + rng.uniform(-9, 9)))
        elif effect == SLIDE and index:
            before = sound[int(index) - 1]
            if before[2]:  # short notes: one step half way
                part = part if length > 3 * FRAME else 0.5
                pitch = before[0] + (pitch - before[0]) * part
        elif effect == VIBRATO:
            pitch += 0.25 if frame // 3 % 2 else 0
        if effect == FADE_OUT:
            volume *= 1 - part
        frames.append(tone(pitch, max(1, round(volume * 15 / 7 * LOUDNESS[waveform]))))
    entries = []
    for value in frames:
        if entries and entries[-1][1] == value and entries[-1][0] < 255:
            entries[-1][0] += 1
        else:
            entries.append([1, value])
    # Only 38 is longer, and the first room's sound follows before its end.
    if 3 * len(entries) >= BUFFER and number != 38:
        raise ValueError(f"sound {number} is too long")
    entries = entries[: (BUFFER - 1) // 3]
    return b"".join(bytes((n, *value)) for n, value in entries) + b"\0"
