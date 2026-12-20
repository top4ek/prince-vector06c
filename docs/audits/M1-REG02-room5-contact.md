# REG02 — room 21 → 5 contact (PHYS-11)

**Running off the right edge loses support on the first destination floor check, not in room 21.** The expected row-0 continuation behind a post fails. The running jump used by `enter_room_5` skips that check and does not disprove the defect. Track the geometry correction in [#95](https://github.com/top4ek/prince-vector06c/issues/95); this does not accept the gate cycle in [#23](https://github.com/top4ek/prince-vector06c/issues/23).

## Replay

Base `12b1071`, selected WORLD disk SHA-256 `8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d`; v6asm `2026.12.06-4f1f333`, v6emul `1.1.0.r0.g5db448a`, `boots.bin` SHA-256 `cb5a7173f4a6abbd34721eba42b13914e653720daa89f370201716983ca97d6c`.

```sh
python -m tools.build --combat-entry  # generate shift.inc for a clean build directory
python -m tools.build
sha256sum prince.fdd
xvfb-run -a python -m tools.trace_room5
```

Emulator only, staged start, not a continuous playthrough. Each disk boot runs 140 retraces, RAM restart, 400 retraces, then the real room reset at 21, row 0, anchor 235 facing right, 70 retraces. Frame 0 is before RIGHT down. Release RIGHT on the pointer change (run 37, jump 25); only the jump adds UP down at 5, up at 9. No further writes to gameplay state. Frame and live 8 KiB coverage hashes below are SHA-256 prefixes.

## Boundary samples

| Run frame | Observation | Visible frame |
|---|---|---|
| 31–36 | Last source contact: row 0, run, anchor 254, foot 246, coverage `feed34fdebf3` | `e571a9b3794d` |
| 37 | Pointer 5, anchor 19, probe cleared to 0; still source coverage and art | `81a4e11bf5d9` |
| 38–86 | Black. At 83 the loaded coverage is `5e3b7893f824`, row 0, anchor 19, foot 11, state 2 → 4 (fall), depth 0 | No visible destination yet |
| 87 | First visible room 5, left post in front of the Prince, anchor 12, last probe 11 | `cf23d56f6bbe` |
| 106 / 128 | Row and depth become 1 / 2, foot 4, still falling, life 3 | Next changes at 111 `643656aea354` / 129 `e0984a15ebfe` |

**Why:** both edge cells are kind 3. At landing scanline 68 the source right post continues a platform, but the destination left post hides the floor. In both rasters the blue fragment at X=10–13 is only four pixels wide. `tools/level1.py::room_support_spans` discards pieces shorter than five and extends a trailing post but not a leading one. The resulting inclusive row-0 collision masks are 21: `[34,247]`; 5: `[34,185] ∪ [211,247]`. The right-facing probe subtracts 8 from the anchor. `src/world_motion.inc::world_floor_room` compares that foot against these spans, not the foreground coverage bitmap or the painted neighbour strip. Thus 246 passes and 11 misses, well before the actual gap at column 7. The pointer change alone is not contact.

**Control:** jump black frames 26–74; first revealed frame 75 `132467417d9f` has the same destination coverage, still jumping. At 107 (`6310cd51526f`) foot 102 is inside the first span, row 0, running; idle at 148 with all three lives. Both blackouts last 49 retraces. Through frame 150 the longest intervals between nonblank image changes outside loading are 9 retraces (run 102→111) and 6 (jump 19→25). These are whole-screen changes, not isolated actor cadence or a timing gate. No executable, bank allocation or disk I/O path changed.
