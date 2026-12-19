# M0-AUD13 — Room blackout on the playable disk

[#40](https://github.com/top4ek/prince-vector06c/issues/40) · [PERF-04](../acceptance/performance.md#perf-04--room-transition-pause-budget)

**Keep the current loader.** The 21→5 jump still has 49 fully black retraces. Background RLE alone costs 19.0 retraces, more than all nine sector reads including seek (14.2). The two palette writes together cost only 4,680 cycles. Profile RLE first if pauses become a priority; do not move reads into play. This is a current-image breakdown, not a causal explanation of the historical 43→49 change or evidence of a speedup.

## Visible and input boundaries

Frame 0 is the staged source before pressing the arrow. The last source and first destination are nonuniform borderless captures on either side of one uninterrupted solid black interval. The first destination also has the first post-reveal `world_input` call. All four crossings retain three lives. This measures when the game processes input again, not when a jump can be cancelled or a new pose appears.

| Route | Start x | Destination sectors (art + overlay) | Last source | Black inclusive | Count | IRQ keyboard scan resumes | First visible / input | Cycles from palette return to input |
|---|---:|---:|---:|---|---:|---:|---:|---:|
| 21→5 | 235 | 5+4 | 25 | 26–74 | 49 | 73 | 75 | 11204 |
| 5→21 | 46 | 5+0 | 30 | 31–73 | 43 | 71 | 74 | 12988 |
| 22→16 | 235 | 5+1 | 21 | 22–65 | 44 | 63 | 66 | 9696 |
| 16→22 | 21 | 4+0 | 19 | 20–57 | 38 | 55 | 58 | 9176 |

Room 5 has the largest transfer; 16 has the largest art stream (5,053 bytes); 22 has the smallest transfer. See the [sector ledger](M0-AUD05-disk.md). The IRQ scans once on the first black retrace before staging disables interrupts, then stops until the listed resumption. No `world_input` runs during black. A press and release wholly between scans cannot be relied on.

## Non-overlapping cycle accounting

Stock 59,904 cycles/retrace. Columns run from `show_walk_room` to the return from the second `set_palette`. Partial boundary retraces explain why totals divided by 59,904 differ from whole black frame counts.

| Route | Wait + black palette | Erase/setup | FDD staging | RLE | Mask incl. clear | Workspace | Room setup + objects + HUD | Actor preparation/commit and pacing | Reveal incl. wait | Total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 21→5 | 32056 | 34104 | 851092 | 1136572 | 228576 | 296272 | 176224 | 204300 | 8144 | 2967340 |
| 5→21 | 19516 | 20664 | 472916 | 1092060 | 292076 | 296272 | 11428 | 331552 | 58892 | 2595376 |
| 22→16 | 48080 | 19288 | 567580 | 1139868 | 280868 | 296272 | 59276 | 261136 | 11476 | 2683844 |
| 16→22 | 50748 | 19000 | 378412 | 1048396 | 209396 | 296272 | 10228 | 307084 | 7552 | 2327088 |

Within room setup, `world_draw_objects` (call through return, 2BA7→2BAA hex) costs 166088, 96, 49100 and 96 cycles respectively. Both palette routines take 2340 cycles each; wait time varies with raster phase. FDD includes mapping, seek, sector loops and return, not just controller transfer.

## Reproduction

Use `7186053`, v6asm `2026.12.06-4f1f333`, v6emul `1.1.0.r0.g5db448a`, default one EDD and stock clock. Run `mkdir -p build && touch build/shift.inc && python -m tools.build` (inactive include on clean builds), then `sha256sum prince.fdd /usr/share/v6emul/boot/boots.bin`. Expected hashes in order:

```
8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d
cb5a7173f4a6abbd34721eba42b13914e653720daa89f370201716983ca97d6c
```

Use [profile_world](../../tools/profile_world.py) under `xvfb-run -a` with these changes to the measurement procedure only:

1. For each row launch `boot` with a fresh temporary disk copy. Stop, run 140 frames, restart and run 400 as in `start`. Call `tests.room_entry.restart_at` with the source record, row 0, listed x, direction 4 right or 1 left. This stages a real disk load, not a continuous playthrough. No writes after staging. In particular use x=46 on the supported approach in room 5, not x=21 over the drop.
2. Add observer points 0342 (keyboard IN), 2C60 (`world_input`), 0191 (`set_palette`), 2BA7 and 2BAA (hex). Keep both `palette_end` events. Use the same observer ring and per-frame capture for frames 0–110. Press the facing arrow at 0, Up at 5, release Up at 9 and the arrow at 25, after sampling each indicated frame. Mirror only the horizontal key. Verify final `walk_room` against the destination label and inspect adjacent nonblank captures.
3. Subtract successive `GetCC()` values at `show_walk_room`, first `palette_end`, `world_stage_room`, `draw_background`, `world_load_mask`, `clear_workspace`, `world_room_drawn`, `room_drawn`, `reveal_walk_room`, second `palette_end`. Retain the scan and game input events separately. Count solid frames from pixels, not from the room pointer or the duration of a stopped PC.
