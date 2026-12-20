# M1-RES11 — Room pause: keep the counted workspace clear

[#86](https://github.com/top4ek/prince-vector06c/issues/86) · [PERF-04](../acceptance/performance.md#perf-04--room-transition-pause-budget)

Reject both workspace changes. Each saved one black retrace but delayed the first visible response and missed one more pose deadline. Neither is in the playable image. This rules out these two changes, not all possible loader improvements.

[The stage audit](M0-AUD13-blackout.md) measured a fixed 296,272 cycles for workspace setup on four routes. Unlike a codec or staging change, clearing the same aligned 32 pages faster needs no new storage, disk reads, bank changes or format changes. The same routine also runs at initialization. The fixed-time replay starts in a different animation phase after the change: comparing the blackout alone would miss the regression.

## Matched 21 → 5 jump

Stock v6emul 1.1.0.r0.g5db448a, one EDD, same boot ROM, 59,904 cycles/retrace. Use `tools.profile_world`'s `seam` setup (real room 21 load, row 0, x=235, facing right), Right down at 0, Up down at 5, Up up at 9, Right up at 25. No writes during play. Stage values are cycles, from `show_walk_room` through palette return.

| Metric | 0093b79 | Single byte | Pair |
|---|---:|---:|---:|
| Blackout setup | 66160 | 66416 | 66160 |
| FDD | 851092 | 851092 | 851092 |
| Background decode | 1136572 | 1136572 | 1136572 |
| Coverage | 228576 | 228576 | 228576 |
| Workspace | 296272 | 230356 | 181204 |
| Object patches | 176224 | 176224 | 176224 |
| First pose and pacing | 204300 | 215736 | 259464 |
| Reveal | 8144 | 8416 | 8144 |
| Total | 2967340 | 2913388 | 2907436 |
| Solid black frames | 26–74 (49) | 43–90 (48) | 30–77 (48) |
| First visible destination | 75 | 91 | 78 |
| Input latency (retraces) | 7 | 11 | 10 |
| Missed deadlines | 3 | 4 | 4 |
| ROM bytes | 13183 | 13180 | 13182 |

For the pair, minimum margin fell from −74,972 to −108,768 cycles. A separate observer-free capture compared borderless pixels and 8000h–FFFFh at each retrace. The source already differed in both at sample 0. First revealed destination pixels matched (SHA-256 `132467417d9fd9aadf647937c0bae525a77dfcd1dca3ff030e3c5530f723c584` at 75 vs 78); the sequences are not interchangeable.

## Reproduction

Build `0093b79` and each experiment separately with `python -m tools.build`. In the WALK_PROBE branch of `clear_workspace`, retain HL and D initialization and the outer `inr h; dcr d; jnz clear_wide_page; ret`. Replace the page loop through its inner branch with `xra a` before `clear_wide_page`, then one or two `mov m,a; inr l` pairs followed by `jnz clear_wide_page`. L wrapping to zero ends the page. Run `xvfb-run -a python -m tools.profile_world` on each disk. Compare `seam.pauses[0]`, `blank`, `input_latency` and `missed`. On a committed build with its matching disk, run `xvfb-run -a python -m tools.budget_gate --baseline 0093b79`. The pair failed the gate; the single-byte profile already failed the latency and missed-deadline criteria.

Disk SHA-256, in table order:

```
c69fc995915271298f0e6fc14dc3f610fd386e114b9f73f06b6902b45c73d33e
9d832eaf92815a64cc0b1c6f191855bb0f688177915363f59705b69fc65537d3
159205473e547e83fed405fcabbd82b7c6488acf021053ea315590a438e791ef
```
