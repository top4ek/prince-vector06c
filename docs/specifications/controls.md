# Player controls specification

**Scope:** player input interpretation, key mapping, edge-versus-hold behaviour, contextual command priority, one-shot actions, control documentation, and input evidence across the port. Player movement consequences are specified in `physics.md`; pose sequences and their visible phases in `animation.md`; pickup, gate, exit, and item effects in `environment.md`; combat resolution in `combat.md`.

**Requirement IDs:** `CTRL-01` through `CTRL-13`. Requirement IDs are stable and must not be reused for different behaviour. Acceptance rows `A01`–`A08`, `A17`–`A20`, and `A22` in `../acceptance/level-1.md` cover this specification together with the other domain requirements named there.

**Source priority.** Input eligibility, command priority, and timing come from the supplied Apple II source in `apple2/01 POP Source/Source/` (notably `CTRL.S`, `CTRLSUBS.S`, `TOPCTRL.S`, and `SEQTABLE.S`). Read the handler for the current state, not one global key table, when conflicts arise. Preserve intentional original behaviour; record ambiguous cases with competing observations for an owner decision.

This specification carries forward and replaces the control requirements in the legacy Level 1 fidelity specification (`D3` and its interaction with `D2`, `D4`, `D9`): stories 1–25, 47–68, and 72 for input behaviour.

## Input model

### CTRL-01 Fresh press, hold, release, and sampling

- Distinguish a fresh key press, a held key, and a release. A key combination that is held continuously must not turn into a new command on every later frame or pose boundary merely because a pose changed.
- Sample input at the reference poll points. A press accepted only at a particular phase is accepted when that phase is reached; it must not be silently dropped when the phase is reachable, nor repeat as a fresh command after acceptance unless the original does so.
- Measure short taps and held durations against the reference. Where the original polls once per pose and can miss a tap shorter than the poll interval, reproduce or correct that boundary only with reference evidence; do not guess a new timing.
- The same fresh press performs at most the command selected by its context for that press. Changing pose during the hold must not trigger a second unrelated command from the same press. Releasing the key ends the hold action; a second action requires a fresh press where the original requires one.

### CTRL-02 Global key meanings

| Input | Context | Required result |
| --- | --- | --- |
| Direction key | Standing, free space in front | Start the run, including from the last support at an edge without retreating first |
| Opposite direction key | Standing on supported ground | A short press turns in place on the same support without an accidental step over an edge |
| Direction key plus Up | Free movement | Standing jump or running jump according to the current phase; at the open exit staircase, Up enters the exit instead |
| Shift plus forward direction | No item action active, on supported ground | Careful step limited by the distance to the visible edge or obstacle; at a verified edge the first fresh command probes the void and holding does not repeat it |
| Down | Facing an accessible drop within its action zone | Deliberate step off with the normal support check and fall |
| Down | Back to an accessible drop within its descent zone | Descent over the edge into the grab/hang path, without immediate transfer to the lower floor |
| Down | Solid floor, or no valid edge action | Crouch; holding Down keeps the stable crouch without restarting its entry |
| Direction key in crouch | Supported crouch | Short low-pose movement and return to the stable crouch; not an ordinary run clipped in height |
| Release Down | Stable crouch | Exit through the gradual stand-up sequence |
| Shift | Friendly side of the grab window | Grab the exposed reachable edge when direction, position, clearance, and phase allow |
| Held Shift while hanging | Hanging on an accessible edge | Hold the hang under the original rules while the edge remains available |
| Release Shift while hanging | Hanging | Transition to a fall from the reached height |
| Up while hanging | Hanging with space above | Pull up when the destination is clear; never pass through an intact ceiling/floor or ignore an obstacle |
| Fresh Shift press | Standing or crouching within an item's reach and orientation zone | Contextual pickup attempt, not an attack and not an automatic action on passing through the zone |
| Up | In front of the open exit stairs | Enter the staircase instead of jumping |
| Combat | Shift, Ctrl, Down | Strike, parry, and sheathe respectively; see `combat.md` |
| Ctrl plus Down | Any playable state | Restart the attempt; must not compete with crouch or pickup |

### CTRL-03 Direction, run start, turn, and careful approach

- Holding a direction from a standing pose starts ordinary running, including when the Prince is on the last supported point before a visible edge. The run is not protected by an invisible stop; leaving the edge proceeds by the physics rules.
- A fresh opposite direction while standing turns in place. The turn must preserve support and must not add a forward or backward step that carries the Prince off an edge.
- After a blocked wall-direction contact, a fresh reversal away from the wall is accepted without requiring a neutral frame first. Continued holding into the wall stays blocked; a held collision direction does not accumulate repeated reactivation.
- Shift plus a forward direction starts the careful step in the original supported movement phase. The first fresh command advancing to an edge probes with the foot and returns to a stable pose. While Shift and the direction remain held no further command is issued. A separate fresh press after the probe may deliberately step off.
- A careful step along a supported floor or across a supported seam behaves as an ordinary advanced careful step into the next room according to the phase. At an unsupported destination seam it must be checked as an edge, not silently treated as supported.
- The careful step remains distinct from ordinary running and from a jump. Shift alone without movement must not start a run or jump.

### CTRL-04 Down: edge, descent, and crouch precedence

- Evaluate Down in the original order before selecting a result. Facing an accessible drop in its action zone uses the intentional step-off, not crouch. With the back to an accessible drop and a usable hand edge in its zone uses the descent/hang path, not an immediate landing below and not crouch. Once the descent sequence has started, do not require a second Down press to finish it; it continues to the original end condition and subsequent Shift hold rule. Only where no edge action applies does Down enter or hold crouch.
- A drop reachable only as a wall, a closed gate, an unloaded neighbouring-room strip, or an edge outside its action zone must not trigger step-off, descent, or grab. Use the actual map and loaded room geometry. Verify positions on both sides of the original thresholds (`3` for the directed front distance and `8` for the rear edge condition in the reference frame), not one symmetric radius converted directly to screen pixels.
- On solid support, holding Down enters the original crouch sequence and then holds the stable crouch without cycling back through its entry poses.
- A fresh forward direction while crouching produces the short low-pose displacement and return to the stable crouch if support remains; it must not turn into the ordinary run sequence. Releasing Down exits through the prescribed stand-up poses.
- Down must not consume an item, grant a sword, or drink a potion; pickup is on Shift as specified in CTRL-06. Down in combat sheathes the sword as specified in `combat.md`, and Ctrl plus Down restarts as specified in CTRL-08.

### CTRL-05 Jump, exit, ledge grab, hang, and pull-up

- Direction plus Up jumps according to the current standing or running phase. Up does not jump when the Prince is in front of an already open exit staircase; it enters the exit instead. Up otherwise has no grab or pull-up effect when not hanging.
- Shift in the grab window initiates the grab only when the original eligibility holds: facing/side, exposed and reachable edge, free body space, supporting panel state, gate or passage clearance, and the hand within its zone. A too-late press, an unreachable side, a closed passage, or an intact panel above does not latch or pass through.
- While hanging, Shift is held to remain attached. Releasing Shift releases the edge and falls from the reached height on the physical path. Up starts the pull-up only when the space above and destination support permit; holding Up must not pass through a solid floor or ceiling. A fresh Down while hanging releases according to the original rule.
- Do not introduce an indefinite automatic hang without the held action and do not introduce an automatic pull-up. Conversely, while Up is held through a valid grab/transition, it must not be rejected merely because the grab animation is still finishing.
- The exit plate under the grabbable edge is triggered by the grab before pull-up completes, as specified in `environment.md`; the control mapping must not delay or duplicate that trigger. A wall edge that collapses during a hang removes the anchor under `physics.md`.

### CTRL-06 Item pickup action and Shift precedence

- Outside combat, a fresh press of Shift checks the item in reach and the Prince's orientation. It selects the pickup only when the original eligibility and approach/position conditions are met, including the valid crouch transition where required. The action sequence belongs to `environment.md` (pickup gating and sword/potion effects).
- Passing an item, pressing Down once, or entering its zone with Shift already held must not consume it. One fresh Shift press performs the action once; holding Shift must not repeat pickup, switch to another item, or trigger an unintended combat/step action after the pose changes.
- When Shift could mean careful movement, ledge grab, or item pickup, use the handler priority for the current state and proximity. Do not let a fresh pickup press also start a careful step or grab, and do not let a held careful-step Shift later become a pickup.
- Changing pickup to Shift does not alter combat strike, parry, sheathing, open-exit entry, or Ctrl plus Down restart. The shipped `README.md` controls table and any other live controls description must be updated together with the actual behavior change, describing Down for movement/crouch/descent and Shift for pickup/action as verified; do not document unshipped controls.

### CTRL-07 Combat controls boundary

- In combat, Shift strikes, Ctrl parries, and Down sheathes the sword as defined in `combat.md`. Direction keys step or turn by the combat rules. Those inputs must not be intercepted by the new non-combat pickup mapping or by careful-step logic.
- The unarmed Prince must not gain combat actions or a fighting stance from Shift, Ctrl, or Down merely because a guard is present. Acquisition of the sword is an environment action; possession then enables combat actions.
- The exit-staircase entry on Up and the non-combat contextual Down are suppressed in combat where the original handler gives combat priority. Verify the boundary around an encounter and after sheathing.

### CTRL-08 Restart and session controls

- Ctrl plus Down begins a fresh attempt from the original reset state, including after death, after completion, or during play. It must not be interpreted as crouch, pickup, sheathing, or two simultaneous actions, and no stale held action, strike, or movement from the old attempt may carry over.
- Releasing and repressing Ctrl plus Down is a new restart command. Holding the combination does not create unintended repeated resets beyond the reference behavior.
- Restart restores initial player state, room state, items, and level state as specified in `environment.md`, `physics.md`, and `campaign` requirements; it is not a shortcut that leaves old physics locks, stale item state, or open gates.

### CTRL-09 Conflict priority and handler state

- Resolve overlapping commands in the priority of the original handler for the current game state. Test both the priority order and the moment each command becomes available; do not invent a single universal key priority that works in one scene.
- In particular verify: a fresh Shift near an item against careful step and grab; held Shift through a pose change; Up at the open exit against jump and against pull-up; Down at an edge against crouch and restart; a direction change at a wall or edge against run/turn; and a block/strike/sheath around combat.
- A key press that is ineligible in the current state must not be buffered indefinitely and fired later from an unrelated state unless the original does so. A command accepted in one state must not be re-dispatched automatically in the next pose as a second command.
- Commands that are inherently one-shot (foot probe, deliberate step-off, pickup, parry, strike entry, sheathing transition, restart) require the fresh press or release pattern of their original handler.

### CTRL-10 Response timing and pose availability

- Input response is measured from the key press to the first visible consequence of the accepted command, as well as to the internal state transition. Record the phase dependence and the actual retrace sequence; do not claim a constant latency from one sample.
- Do not postpone input eligibility to the end of an unrelated animation, and do not accept a command before the original's available phase. New intermediate poses may not delay input beyond the original timing.
- A deliberate hold or repeat in the original is not a missed update; conversely, an input that is accepted internally but produces no visible phase when required is a defect. Input latency and visible pose cadence are measured together under the cadence rules of `animation.md` and `rendering.md`.
- Compare baseline and candidate on the same emulator, scene, key sequence, and phase. Fixing a visual pose must not add a delay to the accepted command or drop a short tap that the reference accepts.

### CTRL-11 Input state across transitions and room changes

- Carry the held state of direction and action keys across room seams and pose transitions as the original does, while a fresh command is still distinct from a held one. Entering a new room or accepting a transition must not turn a held key into a new press on the first frame of the new room, nor drop a valid held direction.
- On release of a key during a multi-phase transition, follow the original cancellation/continuation rule for that action. Do not cancel a one-shot effect already triggered; do not let a released key keep a continuing pose alive when the original ends it.
- A staged test scene may set initial position/state, but the input path under test must be driven by real key events; cannot write an internal action result to simulate a press, grab, pickup, or landing.

### CTRL-12 Control documentation

- The player-facing controls description (`README.md` and linked project skill/reference text) must describe the mapping actually present in the shipped build, in English, without promising unshipped controls.
- The mapping of discovery/exit controls remains explicit: direction and Shift for careful steps, Shift held to stay on a ledge, Up to pull up or enter the open exit, Down for crouch/edge/descent and sheathe, Ctrl for parry, Ctrl plus Down for restart.
- Update the description in the same change that ships a mapping change, and include a controls regression check in that change. Existing historical notes and the immutable migration crosswalk remain unchanged.

### CTRL-13 Input verification and evidence

- Verify every row of CTRL-02 on the built disk in `v6emul` after cold boot/start from RAM with real key presses and releases, retrace stepping, screen captures, and where useful diagnostic reads. Internal memory may prepare the initial scene and collect diagnostics only; it must not force the command outcome.
- Record device/emulator and boot-ROM identity, build/disk identity, room/row/position/facing, world state, scancodes with press/release durations and frame phases, expected and observed states/visible frames, negative and mirrored cases, and limitations. If a row cannot occur naturally on the Level 1 route, use a prepared scene with the real loaded room assets and label it prepared.
- Check that a held command does not repeat, that a fresh repeat works, that an ineligible command does nothing, and that competing commands resolve in the original priority. A pass in one orientation does not waive the opposite orientation. Emulator evidence is not physical-hardware verification.

## Acceptance coverage

Acceptance wording and final evidence requirements are in `../acceptance/level-1.md`. This specification owns control requirements for rows `A01`–`A08`, `A17`–`A20` (input/precedence boundary), and `A22` (input latency); item effects, combat resolution, and environment state remain owned by `environment.md`, `combat.md`, and `rendering.md` where indicated.

## Out of scope

- Movement/contact outcomes of accepted commands (`physics.md`); pose sequence and timing definitions (`animation.md`); item, gate, exit, and trap world effects (`environment.md`); combat exchange damage/guard logic (`combat.md`); interface redesign, new key bindings, configurable controls, localization, audio, later levels, or save data.
- Mandatory physical-hardware verification for Gate 1; emulator evidence is authoritative for the gate and hardware remains a recorded limitation.
