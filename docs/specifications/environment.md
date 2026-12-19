# Level 1 environment specification

**Scope:** interactive environment objects in all 24 Level 1 rooms: loose floor panels, falling panels and debris, pressure plates and buttons, gates, exit staircase, spikes and fatal contact, sword and potion pickup. Combat rules, actor movement and collision physics, UI, and sound are outside this document. The first-level map, tile links, and Apple II behaviour are the source of truth; rendering mechanics shared by these objects are specified in `rendering.md`.

**Requirement IDs:** `ENV-01` through `ENV-20`. Requirement IDs are stable and must not be reused for different behaviour. Acceptance IDs `A09`–`A19`, `A21`, and `A23` match the Level 1 acceptance matrix and are preserved here so the environment requirements can be verified independently.

## Source priority and general rules

Reference sources are the Apple II level map and source in `apple2/01 POP Source/` (`MOVER.S`, `MOVEDATA.S`, `FRAMEADV.S`, `GRAFIX.S`, `CTRL.S`, `CTRLSUBS.S`, `SEQTABLE.S`, `MISC.S`, `TOPCTRL.S`, `SUBS.S`). Visual adaptation follows the existing DOS-oriented artwork adapted to the Vector-06C palette and resolution. When mechanics and appearance conflict, first preserve physics, responsiveness, and visible phases of movement; then simplify decorative detail.

### ENV-01 Data-driven shared rules

- The behaviour of each environment object is determined by the Level 1 map, object type, state, and map links, not by a room number, a particular screen coordinate, a test route, or a hard-coded exception.
- Separate game-world data (occupancy, topology, neighbours, links, state) from appearance (projection, artwork, side faces, masks). Perspective adaptation of artwork is allowed; changing the level topology to make a picture fit is not.
- Identical object types and identical neighbourhood relationships obey the same rules in every room, including unreachable rooms 13, 18, and 24 and prepared map-audit scenes.
- Establish which combinations exist from the full map, not from one playthrough. If a combination is absent from the map, verify it with a minimal prepared scene through the same emulator seam without changing the released map, and label it as prepared rather than natural.
- If an existing test expectation conflicts with the agreed behaviour, replace the outdated expectation with verification of the new result while keeping useful coverage. Do not re-pin a defect.

## Loose floor and debris

### ENV-02 Rattle and direct-contact states

- A landing on an ordinary floor cell briefly rattles every available, inactive loose panel on the same story of the room. Only each panel's own faces move; after a short rattle the panel returns completely to its intact state. The rattle alone never detaches a panel.
- Stepping or landing directly on a loose panel starts the collapse sequence, beginning with the panel's warning reaction while it still bears the Prince.
- Short rattle and the countdown before detachment are distinct states. The original has four rattle phases and starts the fall on phase 10 of its own numbering; visible phases and timing must correspond to those states, not be merged into one animation.
- Leaving the panel before it detaches does not cancel an already started collapse. The Prince may leave; the panel does not stick to the feet.

### ENV-03 Collapse lifecycle and support loss

- A push considers the whole applicable row of the room, as in the original, not only the two adjacent columns.
- A repeated push does not reset an already started collapse and does not return an occupied panel to a safe state.
- Separation is the moment support becomes an opening and the panel becomes a separate object. The visible gap and the beginning of the fall occur in the same phase that support is removed; the Prince must not remain supported over an already open hole or fall through a still intact panel.
- Once detached, the panel follows the original fall progression downward through the room's vertical links. Its support role is no longer active.

### ENV-04 Falling panel appearance and trajectory

- Only the detached panel's top surface, front face, and side face move. Surrounding masonry and neighbouring floor cells remain still on every frame.
- The fall accelerates according to the original rule (+3 units per step up to a cap of 29 in the original's own units). Transfer the character of the motion and the time to cross a story, not literal screen-pixel offsets.
- While falling, the panel must show thickness and perspective as one object against a clean opening; it must not drag a rectangular fragment of the floor, lose its perspective, or leave a ghost of its former position.
- The opening left by a detached panel shows the real background/underlay of the room, not preserved pixels of the panel.

### ENV-05 Cross-room fall and cascade

- When a panel falls into a connected lower room, preserve its trajectory, column, and impact result even if the Prince does not fall at the same time. Changing rooms must not truncate or restart the event.
- Meeting another loose panel knocks that panel loose and continues the fall; the first non-empty cell must not stop the cascade prematurely.
- Meeting a solid support ends the motion with an impact, the appropriate story reaction, and a separate destruction phase as specified in ENV-06 and ENV-07.

### ENV-06 Impact consequences by support type and persistence

- What a falling panel does on impact depends on the type of cell it meets. As in the original, this includes ordinary floor, spikes, potion, torch, and both button varieties; it must not convert every encountered object into debris unconditionally.
- If the impact replaces a cell's contents, do not leave an active item or trap behind under the debris. Likewise, do not destroy an object that the original rules leave intact.
- Pressing a button with debris uses that button's original type and map links. It must not be simulated by independently opening every gate in the room.
- Environment state produced during an attempt is retained when the player leaves and returns to a room: removed panels stay removed, debris stays where it settled, buttons and gates keep their current state, and taken items stay taken. State belongs to the current attempt; cold boot or level restart restores the initial map and live state.
- An impact on an ordinary support produces a debris state on the receiving surface where allowed by the original rules; it must not produce a row of evenly spaced dots or a solid bar.

### ENV-07 Debris appearance and receiving support

- Debris consists of several distinguishable irregular fragments with top and shadow faces, in stable contact with the receiving floor. Do not represent it as a regular row of points or a uniform strip.
- Preserve the receiving floor's upper edge and perspective; debris must not float above the floor, cut off the floor edge, or overwrite neighbouring masonry.
- Linked debris in another room rendered from a panel that fell through a vertical connection must appear at the correct receiving support and remain consistent with the source event.
- After a panel has left its original cell, its old footprint must restore cleanly to the current background (including the clean opening), with no leftover fragment, highlight, or duplicated edge.

### ENV-08 Falling-panel collision with the Prince

- Contact between a falling panel and the Prince is tested by room, column, height, action, and phase, not by one X projection alone.
- Where the original allows passing beneath a panel in a particular running phase, that phase must avoid the hit; a single column check must not make all positions equivalent.
- In applicable cases an impact removes one health division, kills on the last division, and on survival accounts for the Prince's current pose.
- One collision must not inflict damage on every frame while the same contact persists.

## Pressure plates and gates

### ENV-09 Button geometry, states, and seams

- A pressure plate's support around it, side joints, lower front edge, and surrounding masonry stay fixed. Only the plate's own surface changes.
- Distinguish the raised appearance, the pressed state, the return after release, and the state fixed under debris.
- Follow the two original button types: one when pressed looks like ordinary floor flush with the surface; the other keeps a distinct recessed pattern. Do not give both the same appearance.
- After a press, release, or debris fixation, no floating horizontal strip, duplicated edge, or cut-out seam may remain at the button boundary. The button must not leave a false object on the floor or shift the masonry along with it.

### ENV-10 Button triggering, map links, and independence

- Stepping onto a plate, repeated impact, grabbing an accessible edge, and a falling panel's impact are processed by their own rules and use the actual links stored in the Level 1 map.
- Grabbing the edge of the exit plate triggers it before the pull-up completes; releasing the edge afterwards does not cancel the already opened exit.
- Several plates and gates operate independently according to the level links. One button must not change unrelated gates, and simultaneous gates may be in different phases.
- Button timers, closing plates, and the lifted state of the exit must follow the original timing and state rules; the current visible plate state and gate clearance must correspond to the actual state.

### ENV-11 Gate structure, motion, and background

- Gate posts and guides remain stationary; the repeating bar sections and the bottom edge move together as one continuous construction.
- Account for the joint with the upper lintel, the neighbouring cell, and the floor in every phase, including intermediate positions that are not a multiple of the bar-section height.
- A visible break between bars, a detached hanging segment, or a repeating seam is not acceptable in any frame.
- The closed gate reaches the walkway surface. As the gate rises, the real background behind it is restored in the opening; preserved bars must never remain baked into the background underlay.
- The gate must not disturb neighbouring stonework or a raised adjacent plate outside its own projected area.

### ENV-12 Gate occlusion, clearance, and passability

- The Prince is visible between the bars, but his image must not overwrite opaque gate details that are in front of him in the current phase. The gate's actor mask and its rendered bars must agree on every frame.
- Passability is determined by the current clearance and the height of the Prince's pose with the original tolerance, not merely by a "fully open" flag. A sufficiently raised gate can admit him; a still-low gate stops him.
- Verify a partially raised gate for different body heights, both movement directions, and closing next to the Prince.
- Two gates in the same room with different phases must render independently, including when one is controlled by a closing plate and the other by a separate link.

## Exit

### ENV-13 Exit staircase activation and completion

- The exit plate uses its map link and state rules. Grabbing its accessible edge counts before the pull-up finishes; the gate/exit opening remains open after releasing once triggered.
- The open exit shows the arch and staircase without a leftover board or wrongly occluding door frame. Outside the open exit, the usual jump remains available.
- Pressing Up in front of the open staircase enters it instead of jumping and ends the attempt with `LEVEL 1 COMPLETE`; no second level is loaded. The exit's visible state and passage state must agree until completion.

## Spikes and fatal contact

### ENV-14 Spike and hole geometry and motion

- Hole artwork, spike trajectories, and both front and rear occlusion groups are designed together with the floor surface, using one shared projection.
- Every working hole has a spike at full extension, and every spike has a corresponding hole. Decorative marks must not look like a working hole or trap that never moves.
- Verify alignment by projection rather than by counting vertical lines: front and rear rows can be offset by perspective.
- During extension and return, the rods must move along the same axes; they must not slide across the floor, appear out of solid stone, or leave marks on the floor after returning. After retraction, the floor is clean.

### ENV-15 Death pose, occlusion, repeat contact, and full health

- On a fatal landing, align the body pose, entry points, and visible spike tips so the cause of death is readable without a separate blood colour. Expanding the palette for blood is not required or desired.
- Some spike tips overlap the body at the hit points while the rest stay behind the figure; do not draw the entire trap in front of or entirely behind the body.
- Preserve the original rules for careful passage, repeat landing on the same trap as a new contact, and fatal falling onto active spikes, including at full health. A prior careful step does not grant immunity.

## Sword and potion

### ENV-16 Action-button pickup gating and precedence

- Out of combat, a fresh press of Shift checks reach and orientation relative to the item, including whether the Prince can take the required position without stepping into empty space.
- Pickup from a standing pose includes the original approach or position correction and the valid crouch transition; from an already occupied crouch do not repeat an unnecessary transition.
- Distinguish the start of the crouch and the actual item-taking moment according to the original sequence. Do not introduce a separate Down command for pickup.
- Walking past an item, a single Down press, or entering the item's zone while the action button was already held must not consume the item. One held Shift press performs the action once; it must not repeat pickup or trigger an unintended action after the pose changes.
- Changing pickup to Shift must not alter combat actions, the open-exit entry command, or level restart. Combat itself is outside this specification.

### ENV-17 Sword world removal, floor cleanup, and persistence

- Remove the sword from the world at the moment of taking, before it is shown in the Prince's hand. After the Prince leaves, on repeated entry, and on adjacent animation phases there must be no leftover sword remnant, glint, or cut-out in the floor; compare the whole former item area including highlights and neighbouring-byte edges against the clean surface.
- The sword must not be granted before the pickup action succeeds, must not reappear after a room change, and must remain available for combat use after being obtained. Re-entering the room must not respawn the item or produce a second pickup.

### ENV-18 Sword display sequence, flashes, and timing

- On the first obtainment of the sword, show three separate white screen flashes with the game image restored between them, not merely a glint of the blade on the floor.
- After the effect, fully restore the game palette, background, actor, and status bar. Do not replace the effect with a long white screen or stop the simulation.
- Follow the original sequence: pose 229 repeats for six ticks, then poses 230–232, then 18 ticks of sheathing and return to stance. Of the 27 ticks after pickup begins, a separate blade is defined for 13 ticks: six repeats of 229 and one each of 230–236. A pose range ending at 237 alone does not prove the blade is visible, because pose 237 has no separate sword image.
- At the roughly 11 game frames per second noted in the original comments, that is approximately 1.2 seconds of visible blade and 2.45 seconds for the whole sequence without a preceding crouch. These are calculated reference values, not measurements, and do not require holding a static pose for a whole second.
- Update the controls description together with the verification: pickup uses Shift, not Down, in non-combat situations.

### ENV-19 Potion appearance, drinking phase, and healing

- The potion remains a distinct coloured sprite separate from the floor.
- Drinking restores health in the original drinking phase, not on entering the item zone and not when the key press begins.
- Remove the potion once at the appropriate moment; do not leave remnants, and do not restore the same potion on re-entry after it has been consumed. The drink applies once even if Shift is held.
- After the action, the floor surface must be clean in the same way as after the sword is removed.

## Real-room integration and persistence

### ENV-20 Real-room loading, state consistency, and acceptance seam

- Every environment check that depends on room appearance must run on the actually loaded room: entering a room by normal keyboard transition loads its background, foreground mask, and object overlay from disk before interaction. No disk read may occur in the middle of an active step, fall, effect, or moving object on the current screen; loading pauses at room entry are measured separately.
- A test or prepared scene may stage the initial position/state, but it must not substitute a room pointer while leaving the previous room's background, static mask, or object overlay in use. Where staging is used, load the destination room's actual assets and record exactly what was staged.
- Shared object-overlay data must be replaced on every room change; a room without an overlay must skip it cleanly. A stale overlay from the previous room must never draw or animate in the new room.
- Room geometry and object state behave by the same rules across all 24 rooms, including prepared scenes for unreachable rooms 13, 18, and 24. Return trips preserve the current attempt's state (openings, debris, plates, gates, taken sword/potion, exit opening); restart and cold boot restore the initial level state.
- Tests and acceptance evidence follow `rendering.md`: built boot disk in `v6emul`, real keys, visible frames and sequences; memory writes only for preparation and diagnostics, never to force the outcome being tested. Verification on the emulator is not verification on physical hardware.

## Acceptance matrix (environment coverage)

| ID | Scenario | Passing criterion |
| --- | --- | --- |
| A09 | Jump on ordinary support near loose panels; farther on the same story and on another story; repeated push | Only appropriate panels of the original row rattle, surroundings stay still, floor restores without a trace |
| A10 | Step onto a panel, land on its edge, leave before detachment, crouch on it, fall with it | Only the panel leaves; on separation its support and corresponding image part disappear together |
| A11 | Fall inside a room and from room 1 to 2, with and without the Prince leaving, then return | Acceleration, clean opening, old trace gone, impact and volumetric debris on the correct support |
| A12 | Cascade, hit on a button, hit on allowed replaceable objects, Prince with one and several lives, running past | Consequences follow support type and actor phase; no double damage or extra activation |
| A13 | Both button types: press, hold, repeated impact, release, debris fixation; grab and release at exit | Correct surface with no floating strip or masonry shift; only linked mechanisms trigger |
| A14 | Entry 21 -> 5, full gate cycle, simultaneously moving gates, pass threshold for different poses and directions | Continuous bars and joints in all phases, correct overlaps, clearance agrees with passability |
| A15 | Spikes without the Prince from hidden state to full extension and back | All working holes are occupied at peak, tips and bases do not jump, floor is clean after return |
| A16 | Fall into the room 6 shaft at full health, repeat landing on the same trap in room 19, both orientations | Fatal contact, readable pose and spikes among body details, neither entirely behind nor in front |
| A17 | Sword in room 15: pass by, Down, unreachable position, fresh and held Shift, approach from standing and crouch | No automatic or Down pickup; item disappears once, floor remains clean after leaving |
| A18 | Sword display, return to stance, repeated entry, meeting a guard | Three white flashes, correct duration and blade sequence, palette restored, sword available |
| A19 | Potion in room 5: pass, Down, Shift at reduced health, revisit | Coloured item until action, healing only in the drinking phase, one use, no traces or reappearance |
| A21 | Cold start and normal route from the starting cell to opening the exit and climbing the stairs in room 9 | Route reaches `LEVEL 1 COMPLETE`; time and health remain readable; no second disk is required |
| A23 | Review all 24 rooms, seams, return entries, loading, and state | Same rules work on all instances; neighbours, status, level links, and single-disk loading are intact |

## Out of scope

- Combat mechanics, guards, unarmed combat behaviour, shields/parries, or changing health rules outside the environment-object contacts listed here.
- Changing actor movement, ledge handling, input timing, or collision response except where an environment rule explicitly defines the consequence of an object contact.
- Levels after Level 1, story scenes, music, save files between sessions, localization, or player-facing extras.
- Changing the level map or mechanism links to hide a visual or timing defect.
- A separate drawing mode without EDD, a second EDD, an accelerated CPU, or a new palette for blood.
- Replacing the existing status bar/HUD design.
