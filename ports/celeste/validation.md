# Celeste validation

`uv run verify.py` needs about 40 seconds with a release build of `rtvc`
(`RTVC_BIN_DIR=../../../rtvc/target/release`). It compares two clean builds
and then runs `tests/check_game.py`, which starts one headless emulator
(plain 64K, TVC 1.2) per check, eight at a time:

- `path0`-`path5` at the original speed, `path0-slow`-`path2-slow` at the
  slower one: random input in the first room. Compares the player's position
  in every picture with `tests/model.py`, a separate translation of the Lua,
  until the player dies or leaves. A difference is only accepted next to a
  rounding point; the model then continues from the game's state.
- `picture0`, `picture1`: every eighth update, the screen must equal the
  composed picture, the coverage counts must match the clouds, and the
  background must be the unchanged tiles plus clouds.
- `speed0`, `speed1`, and both with `-slow`: reports logic steps a second,
  T-states, and late pictures. The original speed must be 29.5-30.5 steps a
  second. The other numbers have no limit; compare with the table in [notes.md](notes.md#measurements).

One check runs with, for example, `uv run tests/check_game.py path3`.

The model covers spawning, running, jumping, wall jumps, dashes, spikes, and
the unbroken fake wall. It does not cover moving platforms, the fruit, or the
breaking wall.

## Manual and one-off checks

2026-12-22, rtvc:

- Cursor keys, C, and X read from the keyboard matrix move, jump, and dash, on
  `64k,tvc12` and `64kplus,tvc12,ex0:vtdos12`.
- T toggles the speed and flashes the border red, then green.
- Screenshots of both rooms with clouds, snow, hair, platforms, and shake.

Not checked: a real TVC and television (256 lines, the moved sync position,
shake), joystick, riding platforms, taking the fruit, and breaking the wall.
