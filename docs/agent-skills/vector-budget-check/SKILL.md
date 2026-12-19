---
name: vector-budget-check
description: Compare the port's recoverable ROM margin, EDD and FDD occupancy, or visible pose cadence after changing a build or rendering path.
---

# Vector budget check

1. **Comparable images.** Run `python -m tools.build` in isolated worktrees with identical tools and inputs except the intended change. Record revisions, build flags, emulator version and `sha256sum prince.fdd`. Use the selected build's executable limit, not a historical constant or physical ROM size.
2. **Placement.** For [RAM and EDD](../../specifications/memory.md) compare listing ranges, simultaneously live buffers, stack reserve versus observed depth, bank ownership and measured usable margin. Unverified windows do not count. For [FDD](../../specifications/storage.md) report occupied sectors, padding, transfer destination and time until usable. A smaller file is not proof of more resident space.
3. **Timing.** Follow the [measurement contract](../../acceptance/performance.md) on identical real-key replays. Include the longest visible interval and its scene, input latency, changed-path cycles and separate room blackout. The [probe profiler](../../../tools/profile_scene.py) measures isolated paths; confirm improvements on the playable disk with the [reproduction workflow](../vector-emulator-repro/SKILL.md).
4. **Verdict.** Publish commands, before/after deltas and unmeasured paths. Reject overflow, new missed updates and unapproved regressions. Do not trade a missing action for a better average or treat a probe as owner acceptance.
