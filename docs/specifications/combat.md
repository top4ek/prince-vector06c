# Combat — Level 1 acceptance contract

## Evidence boundary

The active room path is `src/world_objects.inc` (room slot, readiness, duel input, encounter tick). `src/prototype.asm` also contains drill-specific paths. A practice duel is useful for isolation but cannot certify the playable disk. In particular, the four-tick decision check in the inspected world path is not a guard skill specification. Compare with the pinned `apple2/01 POP Source/Source/` files `AUTO.S` (fighter parameters and strike resolution), `CTRL.S` (manual readiness), `SEQTABLE.S` and `SEQDATA.S` (visible transitions). Do not use a fixed drill distance as the oracle for every opponent.

## Boundary with other systems

The environment owns acquisition and removal of the floor item. Combat consumes possession; a pickup cannot also count as a strike. Readiness is distinct from possession. In a duel, left/right move relative to facing, Shift attacks, Ctrl parries, Down sheathes. Ctrl+Down remains the session restart, not two overlapping actions. The physical contact, not sprite bounds or drawing order, governs damage. Existing health indicators must remain coherent at M1; replacement UI is M2. Do not require sound for any M1 verdict.

Each row below is normative. The oracle records initial room and entry link, facing and support of each actor, possession, life, action/phase, relevant guard profile, timed input, eligible event, visible transition, accepted next input and terminal state. Include one negative and mirrored case per applicable boundary. For probabilistic choices compare legal conditional decisions under recorded conditions, not identical independent random runs. Do not seed state during playback. A pass in one orientation cannot waive a failing opposite orientation.

## CBT01 — Establish a world-mode combat oracle

Record both facings, unarmed and armed starts, guard profiles, contact windows, ordered response phases and interrupts against the supplied reference. Every reachable Level 1 duel action has legal inputs, expected visible events, damage and an evidence pointer; uncertain rows block acceptance.

Evidence: Compare AUTO.S, CTRL.S and SEQTABLE.S observations with one real encounter from the boot disk.

## CBT02 — Check awareness across obstacles

Cover shared floor, separate stories, solid partitions and an opening gate. Only the documented visibility and alert conditions start pursuit; no hit crosses a barrier.

Evidence: Replay the same approach on each side before and after the gate opens.

## CBT03 — Preserve traversal on encounter entry

Check running, airborne, landing and recovering approaches. A legal draw starts at the documented boundary, never displacing the actor onto unsupported ground.

Evidence: Compare draw onset, feet and held direction on a run and a landing.

## CBT04 — Keep an unarmed encounter playable

Cover arrival without the sword, evasion and a received hit. No weapon action appears without possession; exposure and damage match the unarmed reference.

Evidence: Start without pickup and compare the same approach after acquisition.

## CBT05 — Resolve attack input once per eligible press

Check strike entry, held Shift, release and a second eligible press. No pickup or walk is dispatched in ready stance and a held command cannot silently cause extra strikes.

Evidence: Replay tap, hold and repress across the ready boundary.

## CBT06 — Validate offensive reach at contact

Cover too close, first reachable, last reachable, outside and retreat during windup. Damage matches the reference at contact, once per successful strike, with neither wraparound nor double loss.

Evidence: Record distance and health before, at and after extension in both directions.

## CBT07 — Resolve player parry timing

Cover early, valid and late Ctrl inputs around a guard strike. The valid block prevents damage and follows the blocked response; outside cases match the oracle.

Evidence: Shift input by one update either side of the window and compare visible blades and health.

## CBT08 — Validate guard defense and counterplay

Cover guard block eligibility, blocked reaction and the next legal counter. No damage leaks through a successful defense; counter eligibility follows the guard profile without guaranteed success.

Evidence: Replay controlled decision samples, observing both defense and non-defense with documented initial conditions.

## CBT09 — Check guard initiative by profile

Map eligible advance, wait, attack and retreat choices to the profiles used on Level 1. Every observed choice is legal for the current distance and state; exercise each reachable alternative.

Evidence: Compare repeated seeded or recorded decision traces with the reference rules, not a single lucky duel.

## CBT10 — Keep combat footwork on shared geometry

Check advance and retreat at a wall, lip and occupied space. Foot placement, facing and blocked movement agree with support rules without clipping or unsigned wrap.

Evidence: Mirror each step and inspect the first and last moving frames.

## CBT11 — Resolve wounds at constrained positions

Check wounds for both actors on clear floor, by a wall and by a drop. The correct victim reacts once, with legal displacement and the correct recovery or fall.

Evidence: Track stance, support, life and interrupt ordering through the next controllable phase.

## CBT12 — Resolve competing attacks consistently

Check simultaneous and adjacent hit events. The reference ordering determines hit, block or interruption, independent of rendering delay; no dead actor attacks.

Evidence: Compare the same contact schedule with and without a moving background object.

## CBT13 — Return from sheathing to exploration

Check deliberate sheathing, staying near a guard, leaving and returning. The transition is visible, does not pick up an object, and permits re-entry at the documented boundary.

Evidence: Hold then release Down and walk out of and back into range.

## CBT14 — Keep guard outcomes on a return visit

Cover wounded, repositioned and defeated guards, then restart. Position and health follow encounter persistence rules; defeat survives a visit and restart restores the initial encounter.

Evidence: Exit and return via real links, compare a second guard, then restart.

## CBT15 — Finish player defeat and restart in a duel

Cover final damage, death frames, locked input and restart. No active strike or stale health survives death; restart restores initial player, guard and object state.

Evidence: Hold attack through defeat, restart with Ctrl+Down, compare cold entry.

## CBT16 — Verify both fighters and blades in the foreground

Cover crossing blades, occlusion, injury, death and vacated pixels in a real room. The same frame shows correct actor order, blade ownership, foreground and undamaged HUD with no trail.

Evidence: Inspect adjacent frame captures at overlap and departure, including mirrored placement.

## CBT17 — Close the Level 1 encounter matrix

Visit every mapped encounter with the production disk, then complete a route with sword pickup. All applicable oracle rows pass with no missing pose or budget regression; separate staged and uninterrupted evidence.

Evidence: Attach room-by-room result, input trace, disk identity, worst cadence and reviewed contact frames.
