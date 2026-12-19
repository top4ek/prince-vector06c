# M0-RES07 — Keep Level 1 room loads and preload unchanged

[#49](https://github.com/top4ek/prince-vector06c/issues/49) · [STOR-07](../specifications/storage.md#stor-07--compression-evaluated-before-extra-disks)

**Reject a second LZU5 layer on room entry.** Level 1 fits without it. It makes both measured transitions slower and cannot close the projected campaign deficit. Keep one disk and one EDD. Do not install a decoder, change reservations or schedule reads during play.

## What the smaller transfers buy

[Host round trips](M0-AUD10-packed-groups.md) passed for all 71 streams. Counting separately addressable streams, rounded individually to 1,024-byte sectors:

| Group | Original → packed bytes | Data sectors | Decision |
|---|---:|---:|---|
| Room art and coverage | 103,391 → 83,595 | 113 → 94 | Keep existing RLE and coverage |
| Overlays | 21,925 → 6,720 | 32 → 19 | Keep direct loads into the shared 4 KiB slot |
| Four preload banks | 131,072 → 49,768 | 128 → 50 | Keep raw; no measured cold-boot benefit |
| Source levels / themes | 34,560 / 27,133 → 9,894 / 8,002 | 15 / 10 packed | Planning samples only, not converted rooms |

Each independent output fits a 32 KiB bank. Joint room archives would cost only 62 sectors but lose independent access: art exceeds a bank and overlays exceed their slot. A joint preload saves only two more sectors and expands to four banks. If boot storage becomes decisive, benchmark independent banks through first accepted input, including decoder installation, before reconsidering. Neither preload nor source samples have target timings here.

The [disk ledger](M0-AUD05-disk.md) leaves 380 sectors unassigned (cylinders 42–79). The 32 + 78 fewer data sectors free **zero cylinders** under current reservations. Even granting all 110 sectors to a hypothetical dense layout, ignoring the host model's one index sector and decoder storage, the [light packed release forecast](M0-AUD12-capacity.md) still lacks 468 − 110 = **358 sectors**. That forecast already packs later rooms; do not subtract their savings twice.

## Cost at the room boundary

[Matched Vector runs](M0-AUD11-unpacking.md), first entry and repeat, stock timing. Read includes staging. Decode sums both LZU5 calls; the packed path also pays 76 return cycles. Total includes drawing through the first post-reveal input poll, not proof that the jump can be cancelled.

| Route | Sectors | Read cycles | Added decode cycles | Total cycles to poll | Black retraces |
|---|---:|---:|---:|---:|---:|
| 21→5 | 9 → 6 | 851,092 → 567,400 | 9,745,400 | 2,912,384 → 12,377,216 | 49 → 207 |
| 22→16 | 6 → 6 | 567,580 → 567,400 | 8,635,808 | 2,626,172 → 11,252,348 | 44 → 188 |

All eight output pairs matched and first visible pixels agreed per route. Even with free installation, blackouts grew by 158 and 144 retraces. The probe borrowed the old coverage mask: 280 writable code bytes, 25 adapter bytes, 51 page-aligned probability bytes and 6,144 input bytes, plus 12 stack bytes. Decoded destinations remain live at 5F00h and E3:EF00h. No resident space, cache or additional EDD capacity is credited.

## Reproduction and reconsideration

On `d43547b`, run `mkdir -p build && touch build/shift.inc && python -m tools.build > build/world.log` then `python -m tools.resource_bounds build/world.log`. Match the disk SHA-256 in the host audit before comparing its stream extraction and the linked target replays.

Reproduce the optimistic release bound in sectors: `380 − 17 − 13 × (4 + ceil(113 / 2)) − 38 = −468`. Even dense raw misses by 676; high packed misses by 1,423. With current reservations the light case allows `(380 − 17 − 38) / 13 − 4 = 21` room sectors per later stage on average, versus 57 projected. Measure shared tiles and room differences on converted stages against that target. Reopen layout selection only with a full one-disk ledger including indexes and saves, verified workspace and no worse cold or repeat pauses. These scenarios do not establish a need for a second disk.
