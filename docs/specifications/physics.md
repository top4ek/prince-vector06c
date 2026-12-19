# Physics and contact specification

**Scope:** player support, movement, collision, fall, jump, crouch, ledge, room-seam and contact rules across the port. It defines behaviour shared by every level; Level 1 data supplies the concrete rooms and objects. Environment-object behaviour is specified in `environment.md`, combat exchange rules in `combat.md`, rendering geometry and projection in `rendering.md`, and player input dispatch in `controls.md`.

**Requirement IDs:** `PHYS-01` through `PHYS-15`. Requirement IDs are stable and must not be reused for different behaviour. Acceptance rows `A01`–`A08`, `A10`, `A11`, and `A22`–`A23` in `../acceptance/level-1.md` cover this specification together with the other domain requirements named there.

**Source priority.** The supplied Apple II source in `apple2/01 POP Source/Source/` (notably `CTRL.S`, `CTRLSUBS.S`, `COLL.S`, `SEQTABLE.S`, `FRAMEDEF.S`, and `MOVER.S` for contact consequences) defines movement, contact eligibility, reactions, and timing. The DOS-derived artwork adapted to Vector-06C is the visual reference only. When physics and appearance conflict, preserve physics, responsiveness, and visible movement phases first; simplify decorative detail later. Fix clear original defects; record ambiguous original behaviour with competing observations for an owner decision.

This specification carries forward and replaces the movement-physics requirements in the legacy Level 1 fidelity specification (`D1`, `D2`, `D4`, and the movement parts of `D3`, `D5`, and `D10`). It does not weaken any requirement or acceptance row.

## Shared model and geometry

### PHYS-01 Common rules, not room exceptions

- This refines the existing Vector-06C port; it is not a new engine or a separate demonstration screen. Keep the existing game path and evidence seam as the reference implementation unless a measured replacement is explicitly selected under the architecture rules.
- Identical object types and identical neighbourhood relationships obey the same rules in every room and every level. Do not add a room-number, screen-coordinate, test-route, HUD-clock, or fixed-capture exception to make a frame or test fit.
- Establish which combinations exist from the complete map, not from one playthrough. If a combination is absent from the normal Level 1 route, verify the full map or use a minimal prepared scene through the same emulator seam without changing the released map.
- The level map is game-world data: occupancy, topology, object type, state, and links. Visual projection and perspective adaptation are appearance. Never change map topology or object links to hide a collision or projection mismatch.
- When an existing test expectation conflicts with the agreed reference behaviour, replace the outdated expectation with verification of the new result while keeping useful coverage; do not re-pin a defect merely because a test passed before.

### PHYS-02 Coordinate model and projection boundary

- Use one shared transformation for backgrounds, foreground masks, actor poses, and environment objects, accounting for source cropping, perspective, and rounding. The transform is defined in `rendering.md` (`REN-07`). The same world cell must agree with its visible top surface, front face, side face, and overlaying foreground detail.
- A logical cell is defined by room, column, story, object type, state, and neighbours, never by a rectangular copy region in video memory.
- Keep distinct concepts: the support edge is where usable floor ends along the landing line, not the lower front face of the stone; the support point is the cell and offset occupied by the feet in the current pose and facing, not the PNG corner, canvas centre, or sword; the body side boundary and width belong to the pose, not the whole transparent canvas; the hand zone is the reach used to grab an exposed edge and enter a hang, not the foot cell or empty background; an obstacle profile is side, thickness, clearance, and state, not every non-empty cell; the visual projection is the visible surface and overlying details, not an extra playable column and not an extension of the load-bearing masonry.
- The current screen baseline is a 256×256 frame with a 256×246 playfield and 10 status lines, ten 24-pixel columns, three 82-pixel stories, and 8-pixel strips showing adjacent rooms at the sides. Current landing lines are 68, 150, and 232; the current foot contact offset is 9 pixels in X from the floor front face. These are baseline representation parameters, not proof of correctness and not values frozen after a redesign.
- The original logical block is 14 units wide while the current Vector cell is 24 pixels wide. Do not use original numeric thresholds directly as raw screen pixels; convert them through the shared model. Do not accumulate rounding error across each small step: prefer prepared bindings and tables, or a proven fixed-point/internal representation.
- Eight-pixel alignment applies to horizontal storage and writing only. It is not a requirement for story height, foot position, object contour, obstacle coordinate, or visual alignment.
- Do not change the default grid by default. First localize discrepancies and compare with the reference. If contacts cannot be reconciled without a new projection, rebuilding backgrounds and masks for all 24 rooms together, with updated bindings and checks, is allowed. A new internal coordinate system is acceptable only if measurement shows no loss of smoothness, input response, or pose deadlines.

### PHYS-03 Support edges, support points, and load-bearing floor

- Support is determined by the visible top surface of the logical floor cell and its current state, using the pose-specific support point. A lower front face, a decorative face, or a sprite corner does not extend support.
- Removed loose panels, open holes, and destroyed supports remove support in the same phase in which the opening becomes visible. A visible fragment of a fallen panel is not a floor.
- A strip showing the neighbouring room at the screen edge does not create support or an obstacle. A visible surface in another room exists only after the actual room transition.
- Support comes from the actual map geometry and the current state, with the same prepared rule for all rooms and all stories; do not derive physics directly from a sampled background pixel colour or from a separate hand-maintained list of exceptions.
- A pose carries its own support offset and collision width, including the original narrowed-silhouette flag. Moving between poses must evaluate the footprint of the destination pose, not only the previous footprint and not the whole sprite rectangle.

### PHYS-04 Body bounds, obstacles, and lateral collision

- Side motion tests the pose's leading body boundary against the actual obstacle profile: side, thickness, available clearance, and object state. It must not treat every non-empty cell as a solid full-cell block and must not let the sprite's transparent margin define collision.
- Distinguish an overlap already permitted by the current pose/position from a newly crossed boundary. Compare the previous and current poses, and consider neighbouring stories and neighbouring rooms when the boundary crosses a seam or story edge.
- The Prince must not be pushed past the nearest wall, disappear into solid masonry without corresponding foreground geometry, or remain visibly embedded in a wall face. Perspective overlap with a foreground leading detail is allowed only when the geometry and layer order provide for it.
- When a pose changes near a wall or an edge (crouch, stand, turn, hang, land, recover), the changed body bounds must not shift the Prince through the obstacle, off intact support, or into an unintended fall. A blocked direction must not accept motion into the obstacle; the opposite direction remains available when the original rules allow it.
- An unarmed Prince must not enter a fighting stance or a sword-bearing pose merely because an obstacle or guard is nearby.

### PHYS-05 Support sampling in movement phases

- Test support in the movement phase prescribed by the original rules, not unconditionally before motion begins. In particular, do not forbid starting a run merely because the next sample point would be beyond an edge; a normal run may leave the edge without automatic protection, while a careful step is limited by the visible edge or obstacle.
- A careful step advances to the last supported point allowed by the edge or obstacle, then performs its prescribed edge check. The first fresh command at an exposed edge tests the void with the foot and returns to a stable supported pose; holding that command does not issue further commands.
- A fresh, separate command after the edge test may deliberately step off. The ordinary run is not converted into this protected sequence and does not silently stop before an edge that the player can see.
- Crouching or standing uses the logical support and obstacle rules: on solid floor or at a valid distance from a drop it stays planted; near a wall or edge it must not drift into the obstacle or off the support. Losing support during a pose change starts the appropriate fall rather than freezing the character in the old pose.
- When support is lost, the fall starts at the position and phase where support actually disappeared. Do not start the fall early from an animation flag or delay it until the end of a pose.

### PHYS-06 Edge thresholds, careful steps, and turns

- Use the reference conditions in the original's own coordinate system. The original compares directed distance to the front edge with a threshold of 3 and checks the rear edge from a value of 8 in the same frame of reference. These are different conditions, not one symmetric radius in screen pixels. Verify positions before, exactly at, and after each threshold, in both facings.
- Down at an accessible drop while facing it starts the step-off with the normal support check and fall, distinct from crouch. Down with the back to an accessible drop starts the descent-to-grab path, not an immediate transfer to the lower floor and not an ordinary crouch.
- A short opposite direction while standing turns in place on the existing support without taking an unintended step over an edge. A fresh reversal after a blocked wall contact is allowed away from the wall; only continued motion into the collision side stays blocked, and releasing both directions is not required before reversing away.
- Careful movement supports supported room seams: when the destination floor supports the landing anchor, the stride may cross; when the destination is empty, the same stride behaves as an exposed edge or falls according to the reference rule. Do not give a seam a special invisibility exception.

### PHYS-07 Jumps, falls, landings, and fall severity

- Preserve the distinct trajectories and horizontal travel of a deliberate step-off, a standing jump (direction plus Up), and a running jump (direction plus Up while already running). Jump input at the open exit staircase enters the exit instead; see `controls.md` and `environment.md`.
- Vertical fall follows the original acceleration and vertical-link transitions, including crossing into a connected lower room without resetting the column or trajectory. The panel-fall acceleration rule is an environment-object requirement in `environment.md`; the Prince's own fall must preserve character and timing in its own units.
- Landing classes follow the original height/phase rules: in Level 1, a one-story drop is safe, a two-story fall causes injury, and a sufficiently high fall is fatal. The result is visible as the corresponding landing, injury, or death sequence, not a single indistinguishable stop.
- After landing, holding the direction continues the run in the correct phase without restarting from the initial standing run-in. Releasing it follows the normal braking path. A landing cannot leave the Prince supported in mid-air or preserve a stale airborne velocity into a later action.
- Airborne direction changes are processed in the phase where the original accepts them. An opposite key in the air must not snap the facing or reverse momentum before the allowed phase; when accepted, the resulting direction is coherent with the visible pose and landing.
- In the air, distinguish a jump collision from touching a wall during an already started fall. Preserve the remaining vertical motion and the presence or absence of a supporting floor below; the wall reaction must not freeze the fall or convert it into a ground landing.

### PHYS-08 Collision reactions and blocking

- Distinguish normal braking after releasing a direction on free support from soft ground bump, strong ground bump, and airborne wall reaction. They have different visible pose sequences and must not all collapse to the same stance on the next frame.
- On ground contact, select the soft or strong reaction from the phase before contact. The original provides the strong ground reaction for phases including 24–25, 40–42, and 102–106, not for every running pose. Do not return the same reaction for every touch.
- In the air, apply the wall-touch reaction appropriate to the original phase while retaining vertical fall and support checks. Repeated collision with the same wall must not accumulate bounces in place, and a wall must not launch the Prince through the nearest obstacle.
- On contact with a blocking obstacle, the figure must not visually penetrate the wall beyond the allowed foreground overlap, must not stick inside it, and must not be pushed around it by a fixed-screen shortcut.
- An environmental impact on the Prince (falling panel, spike, or other object) is resolved by the original room, column, height, action, and phase rules in `environment.md`. One contact must not apply damage on every frame of the same collision; on survival, the current pose determines the applicable reaction.

### PHYS-09 Crouch and low-pose movement

- Down on solid ground or at a position without a valid edge/descent action enters the crouch sequence; Down at an edge uses the directional rule in PHYS-06 before crouch.
- While Down is held in the stable crouch, the pose stays planted and is not restarted cyclically. A fresh direction in crouch produces the original short low-pose displacement and return to the stable crouch when support remains, not an ordinary run clipped to a lower height.
- Releasing Down exits through the original gradual stand-up poses and offsets; the transition must not teleport the support point, drift through a nearby wall, or fall off a valid edge merely because the body bounds changed.
- The entry, hold, forward low-pose movement, stand-up, and fall-recovery paths use the original pose offsets and timing. The exact pose lists are defined in `animation.md`; this requirement governs their support and collision behaviour.

### PHYS-10 Ledge grabs, hanging, pull-up, and release

- A grab is available only when the original conditions hold: correct side and facing, exposed reachable edge, free space for the body, current state of the supporting panel, not blocked by a gate or obstacle, and the actual hand position within the hand zone. Feet support alone does not make an edge grabbable.
- Shift starts the grab in the allowed window and holds the hang while the edge remains available and the action permits hanging. Release Shift or a fresh Down lets go according to the original rule; Up pulls up only when space above and the destination support allow it. Do not add an implicit automatic pull-up or an indefinite automatic hang without the held action.
- A grab attempted too late, at an unreachable side, or through a closed passage misses. The character must not latch to a wall face, a neighbouring-room strip, or an opening that is not yet passable, and must not climb through an intact panel from below.
- At a room seam, preserve the reached offset relative to the seam, facing, and phase; hands stay at the actual edge rather than jumping to the far room edge. Pressing a linked exit plate with the grab happens before the pull-up completes as specified in `environment.md`.
- If the gripped edge collapses or loses its support, the hang loses its anchor and transitions to a fall from the reached height. The hand contact, body position, and visible opening must agree in the same phase.

### PHYS-11 Room seams and adjacent-room strips

- Crossing a room seam preserves the achieved offset, direction, movement phase, and vertical motion where the destination allows it. Do not clamp the Prince to the first or last column on arrival, and do not reset the run cycle or fall merely because the room changed.
- The visible strip of the adjacent room is not part of the current collision world. Do not let it supply support, block movement, or trigger a grab before the real transition.
- On arrival, evaluate the destination's actual loaded geometry and support before applying landing, fall, wall, or grab consequences. A seam must not cause a teleport to the far side, a fall onto a destination floor that is not visible/supporting, or a hang that overhangs unsupported ground.
- A fall that leaves one room through a vertical connection continues in the connected lower room with the column and impact result preserved, even when the Prince and an environment panel do not travel together.

### PHYS-12 Environment contact interfaces

- Environmental objects use the same logical cell, pose, support, and projection model as the Prince. Their own triggering, falling, debris, button, gate, spike, and item rules are owned by `environment.md`; do not duplicate or replace them with private collision exceptions here.
- A falling panel's contact with the Prince is evaluated by room, column, height, action, and phase, not by one X projection; an applicable pass-under phase must not be converted into a hit. Damage and follow-up reaction obey `environment.md`.
- Spikes, pressure plates, gates, exit plates, and pickups use their actual map links and states. A particular visual frame, a room number, or a single tile column must not replace the contact condition.
- World consequences persist for the current attempt as specified in `environment.md` and `rendering.md`; cold boot or restart restores the initial physical state and removes stale crouch, hang, velocity, or collision locks from a previous attempt.

### PHYS-13 Implementation cost and determinism

- Precompute fixed offsets, pose bounds, support profiles, hand zones, obstacle profiles, and other repeated geometry at build time where that reduces gameplay-loop work. Compare the real scene cost; do not introduce expensive per-frame coordinate maths that worsens running evenness, response, or pose deadlines even if one screenshot fits better.
- The same input sequence on the same world state produces the same physical outcome; no random or time-dependent branch may alter a deterministic contact or landing result.
- Keep contact checks within the one-disk, one-256-KiB-EDD, stock-CPU, 64-KiB-RAM envelope. Do not rely on an extra disk, an extra EDD, a faster CPU, or disk reads during an interactive action. Detailed memory, disk and cadence budgets are owned by `rendering.md` and the resource/performance specifications; this requirement forbids a physics implementation that violates their timing or space limits.
- Respect active environment rendering and layer updates when measuring physics timing, including interrupts, mask restoration, and room transitions; isolated probes do not prove gameplay cadence.

### PHYS-14 Poses and collision data

- Use the pose definitions of `animation.md` for the visible sequence and the pose-specific support/collision values. An animation change that alters canvas size, offsets, or silhouette updates the corresponding contact data and checks; never leave a visual pose using a stale collision box.
- Entry, hold, forward low-pose movement, stand-up, edge probe, repeated step, back descent, release, pull-up, landing, and wall reactions are distinct physical states. Do not merge them into one transition or substitute a single pose for the required path.
- Do not add intermediate poses or physical holds that delay input acceptance beyond the original timing, and do not remove required repeats, delays, or next-action availability windows to make an animation shorter.

### PHYS-15 Verification and evidence obligations

- Verify through the built disk in `v6emul` after cold boot and starting from RAM, using real key presses and releases, retrace stepping, and visible frames. Internal memory may prepare only the initial scene and collect diagnostics; it must not force a support check, landing, grab, death, or collision result being verified.
- For each scenario record the tested image/build, emulator and boot ROM identity, room, story, position, facing, world state, key sequence and durations, expected and observed physical states/frames, relevant masks/geometry, limitations, and next step.
- Test adjacent positions around every threshold, both facings, negative cases, a mirrored case for directional behaviour, and the boundary between supported and unsupported space. If a combination is absent from the natural route, use a prepared scene with the room's real assets and label it prepared; do not claim it as a natural route.
- Check the same physical rule across all 24 Level 1 rooms, including prepared scenes for unreachable rooms 13, 18, and 24, and across return entries. Emulator verification is not verification on physical Vector-06C hardware.

## Acceptance coverage

The Level 1 matrix in `../acceptance/level-1.md` is authoritative for row wording and final evidence. This specification owns the movement and contact requirements behind rows `A01`–`A08`, `A10`, `A11`, `A17`–`A20` (interaction boundaries), and `A22`–`A23`; rows `A09`, `A12`–`A16`, `A17`–`A19`, and `A21` also rely on `environment.md`, `rendering.md`, `animation.md`, `controls.md`, and `combat.md` as indicated there.

## Out of scope

- Environment object lifecycles, buttons, gates, spikes, panel falls, debris, pickup effects, and exit completion rules (`environment.md`).
- Combat exchange, guard profiles, parry/strike resolution, and enemy AI (`combat.md`).
- Visual layer composition, masks, palette effects, and memory/disk/EDD layout (`rendering.md` and resource specifications).
- New levels, story scenes, music, interface redesign, saves, localization, or player-facing extras.
- Mandatory physical-hardware testing for Gate 1; that limitation is recorded, not waived.
