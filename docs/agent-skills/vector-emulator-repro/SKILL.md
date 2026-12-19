---
name: vector-emulator-repro
description: Reproduce and verify a Prince of Persia gameplay or visual regression through the Vector-06C boot disk and real emulator input.
---

# Vector emulator reproduction

1. **Scenario.** Record the baseline commit, disk SHA-256, boot ROM, room, key sequence with durations, and expected visible behavior. For Level 1, select the [acceptance criterion](../../acceptance/level-1.md); for later stages, select the [stage and event](../../acceptance/full-game.md). Start from the closest scenario in `tests/`.
2. **Cold boot.** Follow the [boot procedure](../../../README.md#build-and-run). Use `xvfb-run -a python -m tests.test_world_start` for the cold-start scenario. Keep `build/prototype.lst` paired with the tested image. The [startup driver](../../../tests/test_world_start.py) shows IPC framing, RAM restart and real key edges. A direct ROM probe cannot prove a disk boot.
3. **Staged cases.** For an isolated entry use the [room loader](../../../tests/room_entry.py) and verify the actual background, mask and overlay. Set only initial state; drive the scenario with key events. Label staged evidence separately from continuous play. For a seam, compare the last source and first destination contact independently of the loading pause.
4. **Before the fix.** Capture frames before, during and after the event. Separate anchor, physical contact and visible edge. Record the first divergent retrace or the exact conditions under which no divergence was observed.
5. **After the fix.** Replay the same schedule on the rebuilt disk. Check adjacent input windows and applicable mirrored and negative cases. Inspect the visible frames. Report command, hashes, result and coverage gaps. For timing changes include the [budget verdict](../vector-budget-check/SKILL.md).
