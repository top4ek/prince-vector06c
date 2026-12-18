---
name: vector-budget-check
description: Compare the port's recoverable ROM margin, EDD and FDD occupancy, or visible pose cadence after changing a build or rendering path.
---

# Vector budget check

1. **Baseline.** Build comparable revisions in separate worktrees with the same tools. Record the image size, SHA-256, and executable limit enforced by `tools.build`. That limit follows the current RAM layout, not the hardware ROM capacity.
2. **Memory.** Report bytes and addresses before and after for changed data. Use the listing to check the executable, workspace, and stack; count EDD and FDD usage separately. Count only EDD windows whose availability and independence have been verified.
3. **Cadence.** Replay the same initial state, keys, and durations on both builds. Record visible pose intervals and the worst interval; measure cycles for the affected path when needed. Measure room-loading pauses separately. A total time or average frame rate does not replace the observed intervals.
4. **Verdict.** Publish commands and deltas. Distinguish evidence from the running game from isolated benchmarks. Treat a build that exceeds its memory budget or introduces missed pose updates as not ready to merge.
