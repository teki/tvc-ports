# Celeste validation

`uv run verify.py` needs about a minute with a release build of `rtvc`
(`RTVC_BIN_DIR=../../../rtvc/target/release`). It compares two clean builds
and then runs `tests/check_game.py`, which starts one headless emulator
(plain 64K, TVC 1.2) per check, sixteen at a time:

- `path0`-`path5` at the original speed, `path0-slow`-`path2-slow` at the
  slower one: random input in the first room. Compares the player's position
  in every picture with `tests/model.py`, a separate translation of the Lua,
  until the player dies or leaves. A difference is only accepted next to a
  rounding point; the model then continues from the game's state.
- `paths0`-`paths8`: two short random paths in each other room, except the
  three with moving platforms (700, 1100, and 1800 m), against the same model.
- `objects0`-`objects8`: puts the player on every spring (16), balloon (34),
  and falling floor (45) and compares player, states, and timers with the model
  during random input. Each object has to react.
- `items0`-`items3`: takes every fruit and key, opens every chest and the big
  chest, takes the orb, and lets every flying fruit escape, all against the
  model. After the orb, random input with two dashes.
- `texts`: the memorial's message, its removal, the result at the flag, the dark
  sides, and four room titles, compared with the picture.
- `sound0`-`sound3`: the data that starts, and for every effect the port writes and the
  time of each entry. The model also predicts which effect plays at each step.
- `wall`: dashes into the first room's wall and checks the picture behind it.
- `rooms0`-`rooms5`: loads every room and compares its tiles, attributes, and
  background picture with the cartridge. Reports the time while standing.
- `skip`: B and N through the keyboard, including the wrap at both ends
  and the number of dashes.
- `keys`: I, J, K, L, C, and X through the keyboard, alone and together, and
  the false presses of a matrix without diodes.
- `title`: the start screen's picture, starting, Esc, and a new game's result.
- `picture0`, `picture4`, `picture6`, `picture7`, `picture20`, `picture21`: every
  eighth update, the screen must equal the
  composed picture, the coverage counts must match the clouds, and the
  background must be the unchanged tiles plus clouds.
- `speed0`, `speed3`, `speed6`, `speed14`, `speed20`, and the first and third
  with `-slow`: reports logic steps a second,
  T-states, and late pictures. The original speed must be 29.5-30.5 steps a
  second. The other numbers have no limit; compare with the table in [notes.md](notes.md#measurements).

One check runs with, for example, `uv run tests/check_game.py path3`.

The model covers spawning, running, jumping, wall jumps, dashes, spikes, and
the unbroken fake wall, ice, and all objects except moving platforms and the
breaking wall. The rays, the flag's animation, and the "1000" after a fruit were
only looked at in screenshots. Nobody has listened to the sound yet.

## Manual and one-off checks

2026-12-22, rtvc:

- Cursor keys, C, and X read from the keyboard matrix move, jump, and dash, on
  `64k,tvc12` and `64kplus,tvc12,ex0:vtdos12`.
- Screenshots of the start screen and of 200, 1200, 2200, and 3100 m.
- T toggles the speed and flashes the border red, then green.
- Screenshots of both rooms with clouds, snow, hair, platforms, and shake.

2026-12-26, rtvc:

- `uv run verify.py` passed with I, J, K, and L added.

Not checked: the keyboard's false presses on a real machine (only simulated by
holding the fourth key), a real TVC and television (256 lines, the moved sync position,
shake), joystick, riding platforms, and a complete play-through.
