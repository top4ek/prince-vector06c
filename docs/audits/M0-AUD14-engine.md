# M0-AUD14 — Retain the WORLD engine for Gate 1

[#52](https://github.com/top4ek/prince-vector06c/issues/52) · [ARCH-08](../architecture.md#arch-08--measured-evolution-and-replacement)

**Keep resident gameplay and the shared room overlay.** Start M1 from merged main with the [75dc771 WORLD disk](M0-AUD01-integration-baseline.md) as the comparison image, not the older `a46e1c6` build. The selected image recovered 2,505 resident bytes and 14,658 EDD bytes with matching destination frames. It also increased the 21→5 blackout from 44 to 49 RGB-black frames. Retention is not timing acceptance or a claim that the campaign fits.

## What would change the decision?

- **Resident pressure.** [RAM](M0-AUD02-resident-ram.md) has 2,555 contiguous bytes left at `[3281h,3C7Ch)`. If a proposed live set crosses that ceiling, stop and compare a targeted move under [#85](https://github.com/top4ek/prince-vector06c/issues/85). Preserve the entire 256-byte [stack](M0-AUD03-stack-high-water.md): four replays reached 7FE4h (28 bytes), not a proven maximum. The 228-byte margin is not storage. Reject drift, normal SP below 7F00h or an interrupt during the separate mask fill down to 3D00h.
- **Banking.** [One emulated EDD](../specifications/memory.md#m0-res05--edd-window-decision) provides 128 KiB ordinary and 128 KiB for stack transfers with interrupts disabled only. Count no extra executable banks, IRQ-safe lower windows or hardware guarantees. Keep the [4 KiB E3:EF00h slot](M0-RES06-room-overlays.md) shared: finish old calls before replacement, use only the loaded prefix, restore mapping on return. Do not trade resident hot paths for unmeasured copying or longer interrupt exclusion.
- **Disk pressure.** [Independent LZU5 groups](M0-RES07-storage-decision.md) save 110 data sectors but no reserved cylinders. Even dense reuse leaves a projected deficit of at least 358 sectors in the light scenario. At current reservations compare converted stages against 21 room sectors per later stage on average, not the projected 57. Reject a second decode layer: 21→5 and 22→16 blackouts rise from 49/44 to 207/188 retraces. For [#86](https://github.com/top4ek/prince-vector06c/issues/86), measure [background RLE](M0-AUD13-blackout.md) first (19.0 retraces versus 14.2 for staging on 21→5). Never move reads into controlled play.

## Active play and rollback

[Matched input versus idle](https://github.com/top4ek/prince-vector06c/pull/257) on the selected disk, stock v6emul `1.1.0.r0.g5db448a`, one EDD. Response is the first differing screen retrace, not the first input poll after a load.

| Replay | Response (retraces) | Late commits | Minimum margin (cycles) |
|---|---:|---:|---:|
| Cold Right | 8 | 0 | +14,456 |
| Staged 21→5 | 7 | 3 | −74,808 |
| Guard and restart | 9 | 6 | −46,368 |

These misses rule out treating the nominal 4/5-retrace schedule as achieved. Compare each scene separately under [#69](https://github.com/top4ek/prince-vector06c/issues/69); reject new misses, increased response time, lost poses or worse blackouts. Include IRQ, banking and restoration. Diagnose the late intervals before selecting a replacement; the totals do not identify a guilty routine.

No measured replacement beats this baseline across those constraints. Keep the reference disk intact, prototype one change on a separate branch and disposable copy, then replay identical inputs, cold boot, revisit, restart and affected Level 1 regressions. Compare visible frames and resource bounds before merging; discard a losing candidate or revert its isolated PR and rebuild. Reopen a rewrite only if local changes cannot meet the budgets and a separate equivalent build demonstrates a win. No new layout or gameplay change is authorized by this audit.

## Reproduction

Use `b3abd78` with the README prerequisites in a fresh worktree. Expect SHA-256 `8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d`. Use the linked audits for stack, window probes and packed variants; the default build does not exercise those alternatives.

```sh
mkdir -p build && touch build/shift.inc
python -m tools.build > build/world.log
python -m tools.resource_bounds build/world.log
sha256sum prince.fdd
xvfb-run -a python -m tools.profile_world > build/world.json
```
