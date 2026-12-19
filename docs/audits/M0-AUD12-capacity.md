# M0-AUD12 — Single-disk capacity through release

[#46](https://github.com/top4ek/prince-vector06c/issues/46) · [STOR-08](../specifications/storage.md) · [Milestones](../roadmap.md)

**Keep the current disk for Level 1. Do not extrapolate its room format to the campaign.** Even the light independent-LZU5 scenario exhausts the disk at stage 7, before cinematics or music. Evaluate shared tiles and generated room differences under STOR-07 before committing to a campaign layout. This is a scenario forecast, not proof that the campaign requires a second disk.

## Measured once on the stock image

At `3bf21f9`, verify an isolated worktree with `sha256sum prince.fdd` against `8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d`. One sector is 1,024 bytes. The [disk ledger](M0-AUD05-disk.md) reserves cylinders 0, 1–3, 4–17 and 18–41 respectively for boot, code, preload and Level 1. Transfers/reservations in sectors are 1/10, 13/30, 128/140 and 145/240. Only cylinders 42–79 are available: **380 sectors = 389,120 bytes**, not 800 − 287.

- Count the 12,673-byte resident image once (mixed code and tables, not a pure reusable engine). The [EDD ledger](M0-AUD06-edd.md) identifies 110,141 phase bytes shared across rooms and 895 Level 1 bytes (720 terrain + 175 tables). Assume phase reuse across stages, not measured campaign deduplication. Keep the four E0–E3 banks; the single 4,096-byte overlay destination, tails, upper banks and [transient staging](M0-AUD04-working-sets.md) contribute no disk or cache credit.
- Level 1 owns 103,391 art/coverage and 21,925 overlay bytes across 24 room records, 19 with overlays. These are separately stored payloads, not necessarily distinct graphics. [Independent groups](M0-AUD10-packed-groups.md) reduce them from 113 + 32 raw sectors to 94 + 19 packed (83,595 + 6,720 bytes before rounding). Neither this nor packing the preload from 128 to 50 sectors releases a reserved cylinder. Do not use joint archive sizes for random access.

## Planning assumptions, not measured limits

Charge additions only against the 380 sectors. Low and high are paired sensitivity cases, not statistical bounds. All increments below are sectors. Code allowances represent storage only; resident fit is a separate gate.

| Milestone | Low | High | Increment and rationale |
|---|---:|---:|---|
| M0 audit | 0 | 0 | No production change |
| M1 fidelity | 2 | 16 | Additional actions/patches: two small streams to half a bank |
| M2 interface | 4 | 16 | English font 1–2 (96 glyphs × 8–16 bytes), VI53 events 1–4, interface code/text 2–10 |
| M3 foundation | 11 | 32 | Shared styles and logic: 10 independent theme sample sectors + 1 control sector, up to one bank. Raw samples total 27,133 bytes before individual padding; neither sample is converted Vector art. Exclude room backgrounds here. |
| M4 campaign | variable | variable | 13 more stages; exclude demo LEVEL0 per [campaign](../specifications/campaign.md) |
| M5 story | 16 | 96 | Eight sequence budgets (opening, six interludes, ending including credits) × 2–12 for scripts and new art |
| M6 progress | 2 | 10 | Two independently writable checkpoint sectors to one dedicated cylinder; never compress or overlap them |
| M7 Russian | 4 | 16 | Extra font 1–2 as above plus translated strings and lookup 3–14 |
| M8 AY score | 16 | 96 | Half a bank to three banks of cue/player storage, not simultaneous residency |
| M9 release | 0 | 0 | No new content assumed |

For each later stage allow three sectors for one raw 2,304-byte source record and one for indexes/support (24 × 2 × 4 bytes of stream descriptors leaves 832 bytes). This replaces rather than adds a second terrain copy. Independent level samples fit one sector each; retain raw records in all cases. Model 12 or 24 fresh room equivalents per stage, with remaining rooms reusing existing streams or absent. Scale Level 1 transfers linearly and round up per stage. Actual reachability, new actors, style conversion and overlay density can change both endpoints.

| Later room policy | Room sectors low/high | First stage over budget low/high | After M4 low/high | After M9 low/high |
|---|---:|---:|---:|---:|
| Dedicated cylinders | 120 / 240 | 4 / 3 | −1249 / −2856 | −1287 / −3074 |
| Dense raw transfers | 73 / 145 | 6 / 4 | −638 / −1621 | −676 / −1839 |
| Dense independent LZU5 | 57 / 113 | 7 / 4 | −430 / −1205 | −468 / −1423 |

Margins are sectors; negative means missing space. Reproduce each column with integer arithmetic:

```text
before_M4 = 380 - M1 - M2 - M3                         # 363 / 316
stage = 4 + ceil(room_count * (240 or 145 or 113) / 24)
first_overflow = 2 + floor(before_M4 / stage)
after_M4 = before_M4 - 13 * stage
after_M9 = after_M4 - M5 - M6 - M7 - M8 - M9
```

Even the light release case leaves only floor((363 − 38) / 13) − 4 = **21 room sectors per additional stage** on average. Measure converted unique payloads against that target. Dense cases require a new allocation policy; they ignore seek costs and decoder overhead deliberately to test optimistic fit. No loader, timing or layout approval follows: require target decoder and pause evidence (#45) and the storage decision (#49). No active-action reads or additional hardware assumed.
