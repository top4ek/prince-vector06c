---
name: vector-emulator-repro
description: Reproduce and verify a Prince of Persia gameplay or visual regression through the Vector-06C boot disk and real emulator input.
---

# Vector emulator reproduction

1. **Scenario.** Record the baseline commit, disk SHA-256, boot ROM, room, key sequence with durations, and expected visible behavior. For Level 1, select the [acceptance criterion](../../acceptance/level-1.md); for later stages, select the [stage and event](../../acceptance/full-game.md). Start from the closest scenario in `tests/`.
2. **Cold boot.** Boot `prince.fdd` with the boot ROM and start the game from RAM as described in the [README](../../../README.md). If staging is needed, load the destination room's actual background and foreground mask and set only the initial state. Once the scenario starts, use real keys rather than writes to the state being verified.
3. **Red run.** Observe the reported symptom. Capture frames before, during, and after the event; add a per-retrace trace when needed. Distinguish the sprite anchor, contact point, and visible edge. If the symptom does not reproduce, record what actually happened and under which conditions.
4. **Green run.** Replay the same input on the rebuilt disk. Check nearby cases, including mirrored or negative cases when the ticket calls for them. Report the command, result, SHA-256, and coverage gaps. For visual acceptance, inspect the frames instead of relying on state values alone.
