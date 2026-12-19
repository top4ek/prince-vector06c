# Level 1 requirements crosswalk

See the [current specification](specification.md), [controls](specifications/controls.md), [physics](specifications/physics.md) and [Level 1 acceptance matrix](acceptance/level-1.md). Historical story numbers and D1–D10 refer to the prior version only.

[Immutable original](https://github.com/top4ek/prince-vector06c/blob/a46e1c6109f2d0ba0d2616a77839bddfacf0d8a08af249866e887d971215971e/docs/level1-fidelity.md). New paths below are relative to docs. Acceptance rows remain in `acceptance/level-1.md`.

| Legacy stories | Retained obligation | New domain |
|---|---|---|
| 1–8 | Visual contact, careful probe/repress, unprotected run, three trajectories, turn | physics, controls |
| 9–17 | Contextual Down, Shift hold/release, reachable and invalid grabs, seam and lost support | controls, physics, animation |
| 18–20 | Landing continuation, airborne direction and fall severity | physics, animation |
| 21–25 | Crouch, hold, crawl, rise and constrained footprint | controls, animation |
| 26–30 | Wall contact and reactions vs non-solid foreground | physics, rendering |
| 31–39 | Warning, direct trigger, support loss, falling slab and lower room | environment, rendering |
| 40–46 | Cascade, debris, contact phases, button weight and persistence | environment |
| 47–53 | Buttons, grab activation, clean release, bars, clearance and independent links | environment, rendering |
| 54–58 | Spike alignment, occlusion, fatal and repeated contact | environment, rendering |
| 59–68 | Shift, eligible approach, clean sword transfer, three flashes, drink, no repeat, duel inputs | controls, environment, combat |
| 69–70 | Whole route and reset | level-1, campaign |
| 71–72 | Control cadence and HUD/clock integrity | performance, interface |
| 73–75 | Rebuildable art, replayable evidence and GitHub results | GEN07–08, level-1 |

D1 expands to the product contract, including combat. D2–4 map to physics, controls and animation; D5 to rendering; D6–9 to environment; D10 to architecture, memory, storage and performance. A01–A23 remain a floor, not the whole gate. The former exclusions of later levels, music and cutscenes become sequencing constraints, not scope deletions. The room-pause exclusion is superseded. No extra EDD, faster CPU or map alteration to conceal a bug. The original README Down-to-pick-up describes current behavior; update it only together with the actual Shift change.
