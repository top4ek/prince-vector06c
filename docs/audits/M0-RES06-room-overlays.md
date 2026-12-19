# M0-RES06 — Room overlay lifetime (#51)

**Keep the current slot; credit no new RAM.** Disk staging is confined to
startup and redraw pauses. Execution is not: with Right held, the CPU fetched
at E3:EF00 on retraces 426, 430, 435 and 439 without reading a sector.
[MEM-06](../specifications/memory.md#mem-06--overlay-and-fdd-access-policy)
therefore passes the disk-access check but **not** a literal pause-only rule
for entering overlay code. Movement, combat decisions, `world_input` and the
keyboard IRQ remain resident. The exception is the generated object draw list,
not the state machines. Do not extend that exception to new overlays.

## Timeline on the playable disk

Addresses and port 10 values are hex. IRQ state follows DI/EI in the listing;
sector coordinates are decimal. [FDD](../../src/fdd.inc) uses D = 2 × cylinder
+ side, E = 1…5. Each read transfers 1,024 bytes. Times below are emulated
cycles, not host time.

| Boundary | Mapping and interrupts | Disk and state |
|---|---|---|
| Boot ROM → [0100 stub → 0048](../../src/boot.asm) | Stub DI, SP=8000, 00; relocated loader stays DI | Boot sector C0 from firmware; traced calls 004E/005D read 13 sectors C1 side 0 sector 1 through C2 side 0 sector 3 to RAM 0100. Firmware read inferred from boot layout, not counted as a loader call. |
| `game_start` → `load_phase_cache` 0FAE→0FDE | DI, 00 → E0 → E1 → E2 → E3 → 00 | 128 reads from C4 through C16 side 1 sector 3, 32 per window at 8000–FFFF. Includes the initially empty slot. 12,098,256 cycles to the preload RET. |
| Cold reset → `world_stage_room` 31E2 → 0130 | DI, 00 for art, E3 for extra sectors, 00 before return | Room 1 C18 side 0 sectors 1–5 → 5F00, side 1 sector 1 → EF00. 567,556 cycles including seek and restore. |
| 0130 → 0133 → `world_room_drawn` → 013F | DI until EI/HLT at 0186 | RLE 1,124,224 cycles. Decode coverage from scratch + record offset at +9 after clearing the 8 KiB mask. Invalidate shown frames, draw objects and HUD. No reads. |
| Play → room change | IRQ enabled; `show_walk_room` 02DF waits for retrace, blacks palette and erases pose; 31E2 DI | No exit writeback. Seek destination directly. Read art then optional overlay as above. 02F2 draws background, 02F5 loads coverage, clear workspace, rebuild patches, 0303 RET. Pacing/reveal uses EI/HLT (0308 for reveal). |
| Ctrl+Down → 0377 → `restart_walk` 0250 | IRQ latches edge, EI/RET; motion and world reset in RAM; same blackout/DI path | No boot or phase preload. C18 repeats exactly 5+1 reads. 31E2→02F2 567,556 cycles; 02DF→0303 2,315,592; edge→first `world_input` 2,528,084. Room pointer 0DBA and mapping 00/device 0 again at frame 1099. |

[Room I/O](../../src/world_room_io.inc) uses record bytes +6/+7/+8 for
art sectors, cylinder and extra sectors. On the [same disk across seams](M0-AUD13-blackout.md),
21→5 read C22 (5+4, 851,092 cycles), 5→21 read C38 (5+0, 472,916).
These were independently staged approaches, not a continuous round trip.
Room 21 leaves old bytes in E3 but `world_draw_objects` returns before bank
selection (96 cycles including caller). Revisiting a populated room overwrites
only its rounded prefix; a shorter list ends in its own RET. The shown-frame
cache is invalidated even on same-room restart. No stale tail is a free bank.

## What runs at EF00

[Builder](../../tools/build.py#L1319-L1338): nine instruction bytes per object
plus one RET for a nonempty list, followed by patch data. The [24-room ledger](M0-AUD05-disk.md)
accounts for 113 art and 32 overlay sectors. Peak room 5: 4,967 art bytes +
3,591 overlay bytes (87.7% of E3:EF00–FEFF), independently rounded to 5+4
of ten sectors. All 4,096 slot bytes transfer; 505 are padding, not headroom.
Room 1 uses 929 bytes in one sector.

[Resident wrapper](../../src/world_patches.inc#L33-L68), first cold draw:

| PC interval | Cycles | Meaning |
|---|---:|---|
| 3023→EF00 | 44 | E3 select and CALL, no RAM copy |
| EF00→302A | 41,100 | List including resident patch callbacks and list RET; restart identical, next unchanged pass only 736 |
| 302A→302D | 16 | XOR and OUT 00, before wrapper RET (another 12) |

Callbacks expose VRAM with 00, reselect E3 for streams, use E2 for overlap
lookup when needed and restore E3 before resuming the list. The wrapper does
not mask IRQs itself; the first draw runs DI, normal updates can be interrupted.
See [IRQ checks](M0-AUD08-edd-irq.md) and [direct versus copy](M0-AUD09-edd-execution.md):
copying is unnecessary here and would not remove patch data switches. A future
interlude or ending could reuse the slot only at a pause with room reload before
resumption; neither is measured capacity.

## Reproduction

Base `dea9609`, stock v6emul `1.1.0.r0.g5db448a`, one EDD, 59,904 cycles per
retrace. Use the build, disk and boot hashes in [AUD13](M0-AUD13-blackout.md#reproduction).
Use a temporary disk copy and [profile_world](../../tools/profile_world.py)'s
read-only Lua ring. Stop, run 140 frames, restart, install before frame 0.
Record sequence, GetCC, PC and D/E at 0048, 004E, 005D, 0FAE, 106B, 0FDE,
31E2, 0130, 0133, 013F, 02DF, 02F2, 02F5, 0303, 0304, 3023, EF00, 302A,
302D, 0377 and 2C60. Repeat with A at OUT sites 0FB8, 0FD1, 0FDC, 3214,
321D, 3025 and 302B. Drain after each frame; reject sequence gaps. Hold Right
[400,950), Ctrl and Down [970,974), stop after frame 1099. No memory writes.
The shorter Right [400,560), restart [580,584) run also returned to room 1.
No 106B events between the initial six room reads and restart.
