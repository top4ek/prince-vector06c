# Animation and pose specification

**Scope:** actor pose sequences, frame selection, visible timing, offsets, transition availability, recovery, and animation inventory across the port. Movement support/collision consequences are specified in `physics.md`; command dispatch in `controls.md`; item, gate, exit, spike, and panel animation effects in `environment.md`; layer drawing and masks in `rendering.md`; combat exchange poses in `combat.md`; and later-only campaign poses are explicitly deferred here for M3.

**Requirement IDs:** `ANIM-01` through `ANIM-13`. Requirement IDs are stable and must not be reused for different behaviour. Acceptance rows `A01`–`A08`, `A17`–`A19`, and `A22` in `../acceptance/level-1.md` cover this specification together with the other domain requirements named there.

**Source priority.** Pose numbers, frame assignments, horizontal/vertical offsets, checks, repeats, and sequence ordering come from the supplied Apple II source in `apple2/01 POP Source/Source/` (`FRAMEDEF.S`, `SEQTABLE.S`, `SEQDATA.S`, `FRAMEADV.S`, and handlers in `CTRL.S`/`CTRLSUBS.S`). Visual artwork follows the port's editable Vector-06C adaptation. When appearance and behaviour conflict, preserve the physical action, sequence, and visible phase first.

This specification carries forward and replaces the animation requirements in the legacy Level 1 fidelity specification (`D4` and the pose/timing parts of `D2`, `D3`, `D5`, `D9`): stories 12–30 and applicable parts of 47–68.

## Pose and sequence model

### ANIM-01 Reference sequences and visible phases

- A pose is identified by its reference frame definition and sequence entry, not only by an asset filename. Preserve the original order of poses, offsets, holds, repeats, story transitions, and return to the default stance for every applicable action.
- Reproduce the visible phases of an action, including intermediate and recovery poses. A pose table existing, a state value changing, or a frame count being correct does not prove the required visible pose appeared on the matching frame.
- A technically redundant intermediate phase may be omitted only with explicit owner approval supported by measured side-by-side frames and timing; never drop or merge an action, physical state, transition, landing, hit reaction, or next-action availability window for speed.
- Compare action duration against the reference in reference/game-frame units, not against an old instantaneous switch. The comment in the source about roughly 11 game frames per second is an approximate reference, not a measurement or a reason to hold a static pose for a full second.

### ANIM-02 Frame definition, offsets, and per-pose contact data

- Preserve the reference meaning of each pose record's image, sword image, X offset, Y offset, and check/flag fields. A pose number within a documented range does not by itself prove a sword image or other attachment exists; use the actual assignment for that pose.
- Horizontal and vertical offsets place the visible body relative to the logical anchor and story/room transition. They also determine the support offset, collision width, leading boundary, hand zone, and narrowed-silhouette flag used by `physics.md`. Update the corresponding contact data whenever a pose's artwork, canvas, or offset changes; never leave a visible pose driven by stale collision data.
- Story transitions embedded inside a pose sequence (for example a descent/climb sequence that changes story partway through) must occur at the reference pose/phase, not before the sequence starts and not only after it ends.
- Where offsets or pose bounds are constant, prepare them at build time or in a shared table; do not re-derive them differently in separate room or action code. The original's logical units and current Vector pixel projection are converted through the shared geometry rules of `rendering.md` and `physics.md`.
- All rooms and levels use the same pose records and transition rules. A room-specific pose override, clipping hack, or exception for a screenshot is not allowed.

### ANIM-03 Run, start, stop, and turns

- From standing, the direction command enters the original run-in sequence and then the running cycle and its repeat; a start at the last supported point is allowed, and the first visible movement uses the reference offsets (including any start poses with zero displacement).
- Releasing the run direction follows the original braking/return-to-stance sequence, not a sudden snap to stance and not the wall-bump sequence.
- A short opposite direction from standing enters the reference standing turn sequence and returns to the opposite stance on the same support. A fresh reversal away from a blocked wall uses the original turn path without requiring a neutral frame first.
- A landing while the direction remains held resumes the running cycle in the correct phase without replaying the initial standing start. Releasing the direction after landing uses the normal braking path.
- Direction input in the air is handled in the permitted phase. An opposite key must not flip the visible pose before the landing/recovery phase that accepts it; when accepted, the resulting pose and facing change consistently with `physics.md`.
- Running across a room seam preserves pose cycle phase and direction; the new room does not restart the run-in or select a pose from another phase.

### ANIM-04 Crouch, crawl, stand, and fall recovery

- Crouch entry passes through the original entry poses 107, 108, and stable 109 (in the reference numbering), with their original relative offsets. Holding Down remains on the stable crouch and does not loop or restart the entry animation.
- Releasing Down exits through poses 110–119 and returns to the standing stance with the reference sequence, visible weight transfer, and offsets.
- A forward direction from the stable crouch uses the original short low-pose movement sequence and returns to the stable crouch if support remains. It is a distinct crawl/step sequence, not the ordinary run cycle clipped to crouch height.
- A fall that ends in recovery must settle through the reference recovery sequence into the stable crouch pose (`109`), not stop on the first crouch-entry pose (`107`) or leave a transient pose visible while input is released. Input eligibility returns as specified by the original recovery path.
- Crouch/stand near a wall or an edge uses the pose offsets and contact bounds of `physics.md`; a transition must not visually pass through the obstacle, slide the support point, or teleport the body.

### ANIM-05 Edge foot probe, repeated step, and back descent

- The careful edge approach uses the original walking/stepping poses up to the supported edge. The first fresh command at the edge plays the original visible foot-probe/test sequence and returns to a stable pose; holding the command does not repeat the probe.
- A fresh separate command after the probe plays the deliberate step-off sequence with the normal support check and fall. It must be visibly different from the probe and from an ordinary run leaving the edge.
- Back-facing descent over an accessible ledge must use the original descent pose sequence and embedded story transition, not an inverted or reversed copy of the climb-up sequence. The hand reaches the edge before the body settles into the hang; the story changes at the reference phase of the sequence.
- The descent, ordinary crouch, face-forward step-off, and ordinary run off the edge are visibly distinct sequences. The mirror orientation uses mirrored offsets/poses correctly rather than flipping the room or changing the sequence.
- Losing the supported edge during the descent or grab moves directly to the correct fall/release pose at the actual height; it must not finish an unrelated climb-up or remain standing in mid-air.

### ANIM-06 Hang, release, pull-up, and fall transitions

- A successful grab enters the hang pose with hands at the actual reachable edge. Holding Shift keeps the reference hang/settle sequence without repeatedly restarting the grab. Too-late or unreachable grabs play no grab-success pose.
- Releasing Shift (or a fresh Down while hanging) transitions from the hang to the falling pose at the reached height, without snapping to the floor below or replaying the entry grab.
- Up with clear space plays the original pull-up/climb sequence and ends in the appropriate standing/crouch pose on the destination support. Obstruction or insufficient clearance prevents the climb through a solid floor/ceiling. `Up` held through a valid grab does not cancel the transition.
- The hang and pull-up sequences at a room seam preserve the reached hand/body offset; the pose set does not jump to the far side of the seam. Pressing the exit plate with the grab occurs before the pull-up finishes as specified in `environment.md`.
- A grab followed by a fall and a landing follows the reference fall/landing pose categories in ANIM-07; poses from climbing a solid wall or an unopen gate must not appear as if the obstruction were passable.

### ANIM-07 Jump, fall, landing classes, and wall reactions

- Use the distinct reference pose sequences for a standing jump, a running jump, the rising/falling portions, jump-fall, and the safe/injured/fatal landing classes. One-story, two-story, and fatal falls must produce visibly different applicable landing/aftermath poses, not a single stop pose.
- A wall collision while grounded uses the original soft- or strong-bump sequence according to the phase before contact. The strong ground reaction is defined for the reference phases including 24–25, 40–42, and 102–106, not for every running pose. Repeated contact must not restart an arbitrary reaction every frame.
- In the air, a wall collision uses the original airborne reaction/bounce sequence while continuing the fall pose sequence afterwards; it must not snap into a grounded bump stance, hang, or fighting pose.
- A normal stop on free support (release direction) is visibly distinct from a wall bump. A careful step into a wall uses the reference collision reaction, not a silent halt inside the wall.
- Falling onto an active spike trap ends in the reference impaled/death pose with the body's actual contact pose; falling after a fatal-height landing uses the corresponding death sequence. Environmental pose consequences are specified in `environment.md` and `combat.md`; their timing and pose identity remain in this model.

### ANIM-08 Transitions, interruptions, and availability

- Every action transition accepts or rejects interruptions only at the phases defined by the original handler. Test a fresh command, held command, release, and reversal around each transition; do not allow an input that was ineligible during an action to fire later from an unrelated state.
- Do not add intermediate poses merely to hide a collision/geometry mismatch; if an intermediate pose is prescribed by the reference, preserve its offsets and timing. Never remove a pose because its offset or support boundary is inconvenient for the current projection.
- Repeated inputs of an already active hold (Down in crouch, Shift in hang, direction in run) must not restart the owning sequence; a fresh command where the original accepts one must start the corresponding sequence once.
- Reversals, turns, and interrupts must preserve the current support and facing rules. The visible phase changes in the same retrace as the accepted state transition where the original does, with no missing intermediate frame and no teleport between distant poses.

### ANIM-09 Remaining Level 1 applicable actions

- All remaining actions reachable on the Level 1 map use their reference pose sequences: climbing the exit staircase, drinking the potion, drawing/sheathing/displaying the sword, guard combat poses, taking damage, and death/impale/crush outcomes. Their gameplay triggers, item/effect rules, and combat exchanges are specified in `environment.md`, `combat.md`, and `rendering.md`; this specification owns the reference pose identity, ordering, offsets, and visible phase availability.
- The sword display sequence includes the reference repeated pose 229 and subsequent poses 230–236/237 as assigned by the source, followed by the return-to-stance sequence; whether a separate blade is actually visible on each pose is determined by its frame definition, not by the numeric range alone. Effect flashes and timing are in `environment.md`.
- The open exit/stair traversal uses the reference climbing sequence and ends in the level-completion presentation without loading another level. The ordinary jump pose remains available outside the open exit.
- The potion drinking sequence, sword pickup/put-away, and combat damage/death sequences must not leave a stale pose on the floor or in the status bar after returning to standing; cleanup belongs to the rendering/environment rules.

### ANIM-10 Cadence, timing, and visible phase integrity

- Compare baseline and candidate animations on the same emulator, scene, input sequence, and phase. Measure visible pose intervals in retraces, input-to-first-visible-action latency, worst preparation/write time, missed updates, and minimum slack before the next visible pose deadline. The cadence and resource rules in `rendering.md` (`REN-13`, `REN-14`) own the shared measurement and budget envelope.
- An intentional held pose or an original delay between repeated phases is not a missed update. Distinguish it from a dropped pose by the expected sequence and visible frame change. Do not make a sequence smoother by deleting a required perceived delay or by inventing a visible update not in the reference.
- No changed geometry, masks, overlays, or pose table may introduce missing poses, intermediate clearing flicker, jerky movement, or input delay in free or active scenes. If a candidate improves one screenshot but worsens running evenness, response, or pose deadlines in the same scenario, do not adopt it.
- Room-loading pauses are measured separately from intra-room pose intervals. Loading may occur at the room-entry boundary, not inside an active animation; report the load interval without mixing it into pose cadence.

### ANIM-11 Shared data, state, and reset

- Pose definitions, offsets, frame ordering, and repeat counts are shared data across all 24 rooms and later levels where the same action occurs. Do not branch on a room number or a test route to choose a pose.
- State persists only as the current attempt defines: an action completes, is interrupted, or is reset according to its original state machine. Exiting and returning to a room must not restart a completed sequence or replay a one-shot pose.
- Cold boot or level restart returns the actor to the initial pose and animation state and clears stale hold/fall/grab/combat animation flags. A new attempt must not inherit a held pose, pending repeat, or mid-sequence phase from the previous attempt.

### ANIM-12 Verification and evidence

- Verify on the built disk in `v6emul` after cold boot/start from RAM with real keys, retrace stepping, and screen captures of every visible phase around each state change, object separation, seam crossing, recovery, and landing. Internal memory may prepare only the initial scene and collect diagnostics; it must not force the pose or action result being checked.
- Record build/disk identity, emulator and boot ROM, room/story/position/facing, world state, input scancodes and durations, expected sequence from the reference source, observed pose frames, offsets/contact regions, worst intervals, and untested conditions for each scenario.
- Compare both facings, mirrored transitions, negative cases (too late, wrong side, blocked, held, released), and adjacent positions. For a pose sequence that cannot occur naturally on the Level 1 route, use a prepared scene with the real loaded room assets and label it prepared; do not present it as the natural route.
- Use frame sequences at the same physical contact and palette state; an isolated changed-pixel count or a single final screenshot does not prove the visible phase. Emulator verification is not physical Vector-06C verification.

### ANIM-13 Explicit later-only pose inventory (deferred to M3)

The following reference sequences, poses, and frame groups are **not** Level 1 gate obligations and must be tracked under M3 Campaign Foundation rather than treated as missing Level 1 defects. The list is explicit so later work is not forgotten; M3 confirms every entry against the pinned source and the complete Level 1 map before scheduling implementation.

| Group | Reference entries (SEQDATA.S) | Frame group / notes (FRAMEDEF.S) | Status for Level 1 |
| --- | --- | --- | --- |
| Princess | `Pstand` 94, `Palert` 98, `Pback` 99, `Plie` 103, `Pembrace` 108, `Pwaiting` 109, `Pstroke` 110, `Prise` 111, `Pcrouch` 112, `Pslump` 113 | `ALTSET2` entries 1–47 (pslump, pturn, pback, plie, embrace, prise) and required intermediate sequences | Deferred; character absent from Level 1 map |
| Vizier | `Vstand` 95, `Vapproach` 96, `Vstop` 97, `Vexit` 100, `Vraise` 102 | `ALTSET2` entries 48–85 (vwalk, vstand, vturn, vcast) | Deferred; character absent from Level 1 map |
| Mouse | `Mclimb` 101, `Mscurry` 105, `Mstop` 106, `Mleave` 107, `Mraise` 114 | Resolve exact frame IDs from the full source table during M3 inventory | Deferred; character absent from Level 1 map |
| Later-only special events | Sequence `halve` 54 and any other sequence bound only to a trap/story object not present in the Level 1 map | Resolve frame IDs (`FRAMEDEF.S` `:178` halves etc.) and object bindings during M3 | Deferred after map cross-check; do not assume a similar object in Level 1 uses it |

- M3 must cross-check this list against `SEQDATA.S`, `SEQTABLE.S`, `FRAMEDEF.S`, and the complete 24-room map. If a listed sequence or pose is reachable through an edge case of Level 1, promote it out of this table into the applicable M1 requirement and record the evidence; do not use this table to waive a Level 1 action.
- M3 must record for each deferred sequence its source entries, frame assignments and offsets, visible phases, prerequisites (entities, story state, objects, palette/planes), possible minimal staged scene using real assets, and resource cost. Implementation of later levels, story objects, or cinematics belongs to M4/M5; this inventory does not authorize them early.
- Deferred entries must not appear as required rows in Level 1 acceptance and must not be quietly omitted from later campaign planning. Conversely, no staging of a later-only sequence is accepted as proof of a Level 1 action.

## Legacy coverage summary

| Legacy area | Carried by |
| --- | --- |
| Stories 12–20: poses, transitions, air direction, fall classes | ANIM-03, ANIM-06, ANIM-07, ANIM-08 |
| Stories 21–25: crouch, hold, low movement, stand, constrained footprint | ANIM-04, ANIM-02, ANIM-08 |
| Stories 26–30: wall reactions vs foreground overlap | ANIM-03, ANIM-07, `physics.md` PHYS-04/PHYS-08, `rendering.md` |
| Stories 47–68 applicable pose/timing: gates, exit, sword, potion, combat | ANIM-06, ANIM-09, and owning `environment.md`/`combat.md` requirements |
| D4 explicit pose sequences, offsets, reaction phases, no added latency | ANIM-01–ANIM-10 |
| D9 sword display sequence and blade image assignment | ANIM-02, ANIM-09, `environment.md` ENV-18 |

## Out of scope

- Movement support/collision evaluation and physical contact outcomes (`physics.md`); key-to-command eligibility and priority (`controls.md`); object lifecycle, effects, flashes, and item state (`environment.md`); layer composition, palettes, masks, and rendering budgets (`rendering.md`); combat damage and AI (`combat.md`).
- Implementing deferred later-only sequences, new characters, story scenes, later levels, or cinematics; those are planned in M3 and later milestones.
- New artwork direction, interface redesign, sound/music, localization, saves, or player-facing extras.
- Mandatory physical-hardware verification for Gate 1; emulator evidence is authoritative and physical hardware remains an untested limitation.
