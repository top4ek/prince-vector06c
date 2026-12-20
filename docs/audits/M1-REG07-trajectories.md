# REG07 — Three departures from room 1's upper left edge

[PHYS-07](../specifications/physics.md#phys-07-jumps-falls-landings-and-fall-severity), [#64](https://github.com/top4ek/prince-vector06c/issues/64). Expect a separate command after the foot probe, a jump directly from idle, and a jump from a moving run. All three must travel different horizontal distances and survive one story with three lives. The specification does not prescribe pixel endpoints.

Each replay boots the default disk into room 1. Only the initial row, band, facing and anchor are staged; no room pointer or scenery is replaced. This is not a continuous playthrough. Staging leaves a stationary copy of the original sprite below; follow the moving actor and use state for contact, not the sprite outline.

## Observations

Retraces start at zero after staging. Intervals are key-down inclusive, release exclusive. `x = (placement_dx + 159) mod 256` is the placement anchor, not a physical toe. Each entry below is `retrace:x`. Departure is the last supported sample before fall or jump; contact is the first idle sample on row 1. The last column is displacement from **85**, excluding run-up.

| Replay | Real keys | Departure (row 0) | First airborne | First fall | Contact | After | Left travel |
|---|---|---|---|---|---|---|---:|
| step | Shift+Left [0,110), [120,132) | 173:85 | 174:71 | 174:71 | 196:63 | 201:63 | 22 |
| stand | Left+Up [0,20) | 0:85 | 1:85 | 83:18 | 105:18 | 110:18 | 67 |
| run | Left [0,34), Up [20,25) | 23:85 | 24:85 | 55:27 | 78:27 | 83:27 | 58 |

Step returns to idle with the probe latched at 51:85 and starts the second step at 124:85 without entering jump. Run starts at 0:99, reaches 19:85 in run state **before** Up, then jumps. All three settle in room 1 with three lives. The running jump reaches 51:20 then moves back to 55:27 at the left wall. Its landing is therefore nearer than the standing jump's; this verifies distinct paths, not unobstructed maximum range or wall correctness (see [#82](https://github.com/top4ek/prince-vector06c/issues/82)).

Worst successive changed-frame interval during motion: **5 retraces** (e.g. run 46–51). Step's 55–128 gap is the stationary probe hold, release and next startup, not flight. No room transition or new storage is involved.

## Reproduction

Base `ab37214`, v6emul `1.1.0.r0.g5db448a`, default disk SHA-256 `8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d`, boots.bin `cb5a7173f4a6abbd34721eba42b13914e653720daa89f370201716983ca97d6c`. Use the [reference checkout](../../README.md#build-and-run) and [replay report format](../replay.md).

```sh
mkdir -p build && touch build/shift.inc
python -m tools.build > build/world.log
python -m tools.resource_bounds build/world.log
for i in step stand run; do
  xvfb-run -a python -m tools.replay --scenario tests/scenarios/reg07_$i.json \
    --output build/$i.out --artifacts build/$i || exit 1
done
```
