"""Pack data for UNPACK in src/room.asm (LZ77 with an optimal parse).

Bits are taken from a byte at a time, high bit first, mixed with whole bytes:

    0 byte                                   one literal
    1 gamma(offset / 256 + 1) byte gamma(length - 1)   copy from offset back
    1 gamma(64)                              end

gamma(n) is the bits of n below the first one, each after a 0, and then a 1.
The stream starts with a literal without its 0 bit.
"""

from __future__ import annotations

END = 64


def _gamma_size(n: int) -> int:
    return 2 * n.bit_length() - 1


def _matches(data: bytes, longest=1024):
    """For each position: (length, offset) pairs, each the nearest so far."""
    previous, found = {}, []
    for i in range(len(data)):
        best, pairs = 1, []
        places = previous.setdefault(data[i : i + 2], [])
        limit = min(longest, len(data) - i)
        for j in reversed(places):
            if best >= limit:
                break
            if data[j : j + best + 1] != data[i : i + best + 1]:
                continue
            n = best + 1
            while n < limit and data[j + n] == data[i + n]:
                n += 1
            best = n
            pairs.append((n, i - j))
        if limit > 1:
            places.append(i)
        found.append(pairs)
    return found


def pack(data: bytes) -> bytes:
    if len(data) >= (END - 1) * 256:
        raise ValueError("too much data for the offset format")
    size, matches = len(data), _matches(data)
    cost, choice = [0] * (size + 1), [None] * size
    for i in range(size - 1, 0, -1):
        cost[i], done = 9 + cost[i + 1], 1
        for length, offset in matches[i]:
            head = 9 + _gamma_size(offset // 256 + 1)
            for n in range(done + 1, length + 1):
                total = head + _gamma_size(n - 1) + cost[i + n]
                if total < cost[i]:
                    cost[i], choice[i] = total, (n, offset)
            done = length

    out, place, free = bytearray(data[:1]), 0, 0

    def bit(value):
        nonlocal place, free
        if not free:
            place, free = len(out), 8
            out.append(0)
        free -= 1
        out[place] |= value << free

    def gamma(n):
        for i in range(n.bit_length() - 2, -1, -1):
            bit(0)
            bit(n >> i & 1)
        bit(1)

    i = 1
    while i < size:
        if choice[i] is None:
            bit(0)
            out.append(data[i])
            i += 1
        else:
            n, offset = choice[i]
            bit(1)
            gamma(offset // 256 + 1)
            out.append(offset % 256)
            gamma(n - 1)
            i += n
    bit(1)
    gamma(END)
    return bytes(out)
