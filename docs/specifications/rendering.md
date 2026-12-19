# Rendering and composition specification

**Scope:** how the Vector-06C game image is composed, restored, loaded, and budgeted for Level 1. It covers layer ordering, affected-region restoration, masks and foreground occlusion, editable artwork, real-room loading and overlays, 2+2 plane and palette rules, cadence/memory constraints, visual verification, and the M3 investigation of palette variation between levels. Environment-object behaviour is specified in `environment.md`; actor movement and input are outside this document.

**Requirement IDs:** `REN-01` through `REN-16`. Requirement IDs are stable and must not be reused for different behaviour. Acceptance IDs `A22` and `A23` from the Level 1 matrix are preserved here with rendering-specific scenarios; `REN-16` is the planned M3 research requirement.

## Composition contract

### REN-01 Layer order and visible result

- Base the composition on the original order of operations: restore the affected area, update the stationary part and the changed background, draw moving objects and characters, overlay foreground details, and keep the status display correct.
- This is a contract about the visible result and overlap order, not a requirement to reproduce the Apple II video-memory layout or low-level operations literally.
- A character or object must never disappear inside solid masonry without matching foreground geometry, and a restored area must show what is actually behind the moving object at that moment.

### REN-02 Update region and footprint computation

- Compute the update region from the previous and new positions of every affected object, including protruding side faces, neighbouring cells, and intersections with other active objects. Do not use only the new bounding rectangle.
- A copy rectangle may be aligned to byte columns for storage and writing, but the byte rectangle does not define which part of the picture moved. Do not clear or redraw untouched pixels merely because they share a byte column.
- When two moving objects intersect, use the geometry, current frames, and layer order of that pair instead of redrawing both objects in an arbitrary order. Overlap data generated at build time must be derived from the actual patch rectangles, masks, and states, with no exception for a particular room.

### REN-03 Current-underlay restoration

- When an object moves or disappears, restore the current background under its previous footprint, not the static room background unconditionally.
- The current underlay includes already opened openings, removed pickups, settled debris, opened exit, current button state, and the current gate phase/frame. For example, a plate rising over an open gate must reveal the open-gate underlay, not baked closed bars.
- Restoring an old footprint must restore the exact previous composite when an object returns to its starting state, leaving no ghost, seam, or leftover pixels in the old or new area.
- Removing a pickup must clean the entire former item area — highlights, edges, and the neighbouring byte — to the current floor surface.

### REN-04 Transparency, masks, occlusion, and actors

- Do not fill transparent parts of a sprite with a solid colour and do not erase unrelated details together with an object.
- Use a mask that agrees with the current visible phase for every overlap, including opaque dark areas. For character sprites under the current 2+2 scheme, palette index 0 is transparent and indices 1–3 are opaque; a gate's bar image and its actor-occlusion mask must agree so the Prince is visible in holes but never paints over opaque bars in front of him.
- Foreground masks derived from the current room artwork must hide or reveal the actor correctly, including permanently opaque foreground details. The mask for an actor's current frame must match that frame, not another pose or a stale room.
- Static neighbours outside the moving object's projected area must remain bit-for-bit unchanged on every frame of its animation.

## Artwork and data preparation

### REN-05 Editable artwork and palette-index contract

- Keep original graphics as editable indexed PNGs. Preserve palette index order and transparency rules:
  - Room backgrounds are 240x189 indexed images with an opaque index 0; background indices 0–3 map to the four environment colours (current adaptation: `#000000`, `#202040`, `#808080`, `#406080`). The build maps those current RGB values to indices 0–3 and must reject unsupported colours.
  - The room foreground mask is black and white; white hides the Prince and black leaves him visible. It includes opaque black foreground such as the foreground pass in the original/DOS-derived export. Update the mask together with any foreground geometry change.
  - Character sprites use index 0 as transparent; indices 1 and 2 each enable one colour bitplane and index 3 enables both (three visible character colours plus transparency).
  - Gate artwork uses only indices 0 and 1. Potion sprites use the character transparency/bitplane rule. The sword, loose panel, plates, spikes, debris, HUD, and flask each keep their documented palette contract in the artwork source.
- If a canvas size or anchor changes, update the corresponding positioning/contact data; do not silently stretch or shift an asset at build time to hide an anchor mismatch.
- Generated tables, encoded rooms, code overlays, and probe disks are build outputs, not editable sources. Do not hand-edit generated files in place of source artwork/data. The reference exporter that can overwrite edited PNGs is not part of the normal build.

### REN-06 Build-time preparation and generated overlap data

- Prepare masks, offsets, constant transformations, and immutable variants at build time where that reduces work in the gameplay loop, after measuring the full frame-time and memory cost.
- Generated overlap/correction data must be derived from geometry, masks, state selectors, and actual layer frames. Moving or editing artwork must regenerate the affected data; a room-specific exception is not allowed.
- If the current map contains an object rectangle that overlaps more than one neighbour, the build must stop with an explicit error rather than silently ignoring an overlap. Re-evaluate and widen the generator when the map requires it.
- Do not assume that storing every ready-made phase or drawing the entire frame on the CPU is mandatory or forbidden: compare real-scene cost for the candidate approach. The EDD preload and compact phase/art representation may change when measurements justify it, provided the behaviour and budgets in this document hold.

## Geometry, projection, and screen layout

### REN-07 Shared geometry and coordinate baseline

- Background, foreground, actor poses, and environment objects use one shared transformation that accounts for source cropping, perspective, and rounding. The same world cell must map consistently to its visible surface, front face, side face, and overlaying details.
- The current screen baseline is 256x256: a 256x246 playfield and a 10-line status area at the bottom. Rooms use ten 24-pixel columns (240 pixels) and three 82-pixel stories (246 pixels), with 8-pixel strips showing adjacent rooms at the sides rather than adding playable columns.
- The current floor landing lines are Y=68, 150, and 232, with the floor contact point offset by 9 pixels in X from the floor front face. These are baseline representation parameters, not proof of correctness and not values frozen after a redesign.
- Byte alignment applies to horizontal storage/writing of 8 pixels. It is not a requirement for story height, foot position, object contour, or obstacle coordinate. Unaligned X positions, including all eight residues modulo a byte, must be handled without a visible jump.
- Do not change the default grid merely for convenience: first localize each discrepancy and compare with the original. If the agreed contacts cannot be reconciled without a new projection, rebuilding the backgrounds and masks of all 24 rooms together with their anchors and checks is allowed; do not rebuild only the single affected room.
- In the original, the logical block width is 14 units; in the existing Vector image a cell is 24 pixels wide. Do not use original thresholds directly as screen pixels and do not accumulate rounding error from each small step.
- A cell's logic type/state/neighbours, its support edge, its obstacle profile, and its visible projection are distinct concepts. Do not substitute one for another (for example, a copy rectangle for a logical cell or a sprite's top-left corner for the support point). See `environment.md` for environment rules and the movement specification for actor contact rules.

## Real rooms, loading, and overlays

### REN-08 Real room loading on entry

- The room shown on screen must come from the destination room's actual data: background, foreground mask, terrain/object state, and object drawing code/graphics overlay. Entering a room by a normal player transition loads those assets before interaction begins.
- When a room has no extra object overlay, skip it cleanly. When it does, load it into the shared overlay area; the previous room's overlay must be replaced, never left active in the new room.
- Loading on room entry is the only allowed place for the decoration/overlay disk read during play. Do not read the floppy in the middle of a step, fall, effect, or moving object on the current screen. Changing stories within a room must not require a disk read.
- A test or a prepared scene may set the initial position/state, but it must load the destination room's real assets. Changing only a room pointer while retaining the previous room's background/static mask/overlay is not valid evidence for room behaviour.

### REN-09 Room-load and state coherence across all rooms

- Verify all 24 rooms, including the normally unreachable rooms 13, 18, and 24 through prepared scenes with their real assets, using the same rules. Record explicitly what was prepared rather than presenting it as a natural route.
- Verify every room transition used by the map (in both directions where links exist), including 21 -> 5, and every return entry. The destination's background, foreground mask, object overlay, and mutable state must agree from the first presented frame.
- State changes from the current attempt (open hole, opened exit, buttons, gates, debris, taken items) remain coherent when returning to a room. Cold boot or restart resets to the initial map, art, and state.
- The current baseline uses one cylinder per room starting at cylinder 18 and a shared 4 KiB EDD slot for room object code/graphics; 19 of the 24 rooms need an overlay. These layout details may evolve with measured changes, but the loading/coherence guarantees remain.

### REN-10 Overlap handling between moving objects

- Where two animated room patches project over each other, the build must produce precomposed correction strips for each visible state pair, selected from the actual patch frames and state maps.
- Overlap selection must handle the room's map/state combinations without hard-coding a room number, object pair, or screen coordinate. The current preview generator supports one overlapping neighbour per patch; that limitation is explicit and enforced at build time until the generator is extended.
- Test overlap behaviour on the actually loaded room with visible input, not only with generated-strip unit checks. Moving or recolouring a source asset or shifting a patch rectangle must change the generated data and the resulting picture accordingly.

### REN-11 Coverage across all 24 rooms and prepared scenes

- Rendering rules apply uniformly to all 24 rooms and all visible object instances, including prepared scenes for unreachable rooms 13, 18, and 24. No room may need a drawing exception to hide a defect in projection, masks, restoration, or loading.
- Every room's background, foreground mask, and object overlay must agree with one another in the loaded composite: foreground details occlude the actor only where intended, dynamic patches do not bake closed states into the mask, and adjacent-room strips do not overwrite the play area.
- An audit report must list every room, its overlay presence, the visible environment classes it contains, and the checks applied. If a room cannot be reached naturally, the report must state how its real assets were loaded in the prepared scene and what remained unverified.

## 2+2 colours and palette

### REN-12 Two-plane colour contract and palette effects

- Keep the 2+2 scheme: two background planes (four environment colours) and two actor planes yielding three visible actor colours plus transparency. All four planes address VRAM as the existing Vector layout; background index 0 is opaque and actor index 0 is transparent.
- Background/foreground palette indices, actor colours, and HUD markers must remain distinguishable in all rooms and active scenes. Do not introduce a separate blood colour or repurpose an actor colour in a way that breaks silhouettes.
- A temporary effect that changes the visible palette (such as the sword pickup flashes) must remain visible even if VRAM bytes do not change, and must restore the full game palette, background, actor, and HUD afterwards without stopping simulation or leaving a colour shift. The effect timing is specified in `environment.md` ENV-18.
- A palette change must not corrupt room masks or make previously transparent/opaque indices behave differently. Any future per-level palette mechanism is governed by REN-16 and must preserve these transparency rules.

## Performance and resource constraints

### REN-13 Cadence, responsiveness, and worst-case rendering budget

- Compare baseline and candidate builds on the same emulator, same scene, and same key sequence; separately measure new actions that had no previous equivalent. Do not transfer a result from an isolated probe to the full game without measuring the game.
- Record visible pose intervals in retraces, input-to-first-visible-action latency, worst preparation and write time, number of missed updates, and minimum slack before the next deadline. Include interrupts, main loop, background restoration, plane writes, overlaps, and EDD bank switches. Report scene, scale, included costs, and worst case — not an average FPS or a cycle count without context.
- Test unaligned X positions including all eight residues modulo a byte in a representative movement, simultaneous moving object events, and room transitions separately from ordinary running. Distinguish an intentional held pose from a missed update, and game animation time from raw retrace time.
- Accept a variant only with no new missed deadlines, lost poses, or worse smoothness/response compared with the comparable baseline scene. If a deliberate action duration changed, compare it to the original Apple II duration, not to the old instantaneous switch. If a candidate worsens running evenness or response, do not adopt it even when a single screenshot fits better. Dropping an insignificant phase requires owner approval; actions, transitions, and physics phases are never dropped for speed.
- Room-entry loading pauses are measured separately from pose intervals; optimize them below gameplay priority and report them without mixing them into the action cadence metric.

### REN-14 Memory, EDD, and disk constraints

- Target hardware is the stock KR580VM80A, 64 KiB main RAM, one 256 KiB EDD, and one bootable floppy; no mandatory extra devices or accelerated CPU. The build's executable/workspace/stack limits must pass.
- Map code, stack, frame buffers, masks, mutable world state, tables, and actively used graphics. Distinguish peak simultaneous occupancy from the size of data on disk. Report bytes and addresses before and after for changed data and verify that active scene data fit simultaneously.
- The current preload occupies four 32 KiB EDD windows (128 KiB) out of the 256 KiB device. Before relying on any remaining capacity, prove how it is accessed, its bank-switch cost, absence of mirroring, and absence of conflicts between the program and interrupts. Do not assume eight equally available windows or 128 KiB of free contiguous space.
- Preserve the single-disk target. Before considering additional disks, evaluate LZU5 (or an existing project compressor) and build-time/load-time costs; multiple disks are not approved. `docs/ROM-COMPRESSION.md` is historical evidence, not a current disk benchmark.
- Check working-memory overlaps, room-graphics loading, and cold-boot operation without a pre-filled EDD. Keep the status/HUD and mutable state valid while graphics change. Never read the floppy during a step, fall, effect, or object animation on the current screen.

## Verification and evidence

### REN-15 Visual verification and evidence contract

- Verify through the built playable disk in `v6emul` after cold boot and starting from RAM, using real key presses/releases, retrace stepping, screen captures, and where useful VRAM/cycle reads. Internal memory may prepare a scene or diagnose, but must not force the result being checked (no writing the expected sword, gate, floor state, or death during a scenario). Prefer entering a room from a connected room by a normal command.
- For a visual defect, record the baseline build and scene (image, boot ROM, room, story, side, visible edge anchor, world state, key sequence and durations), reproduce the same visible symptom, and state the observable criterion the build fails. If a cropped image cannot prove the room number, identify it from environment/map/transitions rather than claiming a similar scene is exact.
- Capture not only stable start/end states but every retrace around a state change, object separation, seam crossing, effect appearance, and background restoration. Compare the fixed result on identical input and check adjacent positions, mirrored direction, and negative cases. Attach before/after observations tied to the same build and list untested conditions.
- Compare the playfield pixels accounting for emulator frame border and possible horizontal doubling. Define fixed masonry/edge control regions, the allowed movement region, and the cleanup region. Compare artwork and physical contact at the same phase, not different animation moments.
- For panels check stillness of neighbours, non-rectangular contour, separation, and continuous fall; for debris check readable fragment group and support attachment, not just black-area growth. For buttons/gates check both sides of the cell boundary and that arm movement is not counted as plate movement. For gates check actor visibility through openings and unchanged opaque bar pixels relative to the no-actor phase. For spikes match holes to bases and separately check front/rear areas around the death silhouette. For pickups compare the entire former area with the clean surface including highlights and neighbouring bytes. For flashes judge the visible result with palette state; identical VRAM alone does not prove a flash. A single changed-pixel count does not prove visual quality; keep a frame series plus independent checks.
- Each scenario record contains date, task ID and criterion, image/build and environment, scene and input, expected/actual, command, frame/measurement references, limitations, and next step. Performance records also include baseline/new image, scene, X phases, pose intervals, input latency, missed updates, worst costs/slack, and simultaneous RAM/EDD occupancy. Emulator verification is not physical-hardware verification.
- If a specific combination is absent from the normal route, verify the full map or use a minimal prepared scene with real assets as described in `environment.md` ENV-20, without altering the released map. If verification is impossible, record the limitation and do not close the criterion as passed.

## Palette variation between levels (M3 investigation)

### REN-16 Per-level palette hypothesis and FastPalProg feasibility

- The owner's working hypothesis is that later levels differ from one another only in colours/palette, with no variation within a single level, and that runtime palette reprogramming can follow the FastPalProg approach: <https://github.com/top4ek/retro_files/tree/main/vector06c/fast_pal_prog>. Treat this as a hypothesis to verify against the actual theme/art sources for every level and scene, not as an established fact.
- Survey the supplied Apple II/DOS/environment theme data for all levels and non-gameplay scenes (intro/interludes/ending as applicable in later milestones): list which colours change, whether any differences are per-room or within-level, whether foreground/mask/actor assumptions depend on fixed indices, and whether HUD/text remains legible under each alternative palette. Do not force the palette-only model if the sources contradict it.
- Evaluate FastPalProg as a documented reference: its README describes version 2.1 compatible with the original Vector scheme and modified boards, a faster one-`OUT 0Ch`-per-colour path, and known scanline/vsync regions where palette programming is restricted. Verify those restrictions and timing on the target stock Vector timing model (emulator at minimum) rather than assuming arbitrary writes are safe.
- If a palette-reprogramming prototype is built during the investigation, measure per-update cost, safe update windows, visual interference/glitches, interaction with the 2+2 planes/masks/HUD, room-transition/blackout behaviour, memory/code cost, and behaviour on both documented Vector variants. If the idea fails or costs too much, a measured negative result is a valid outcome and must record the exact constraints.
- Deliver an evidence matrix and a recommendation (runtime palette reprogramming, per-level indexed artwork/data, or a measured combination), with resource estimates and open risks for later M3 issues. Do not change shipped game palettes or art as part of the investigation unless a separate implementation issue is approved.

## Acceptance matrix (rendering coverage)

| ID | Scenario | Passing criterion |
| --- | --- | --- |
| A22 | Running in a free room and at an active plate, spikes, gate, and other moving environment objects, at different byte offsets; full-game budget review | No missed poses, intermediate clearing, jerkiness, or input delay introduced by new geometry, masks, or overlaps; cadence and memory measured against baseline |
| A23 | Review all 24 rooms, seams, repeated entries, loading, and state | Same rules work on all instances; neighbours, status, level links, overlays, and single-disk loading remain intact |

For combat scenes in the wider game, cadence is checked by the combat scope; this specification and `environment.md` cover the environment/rendering scenes without changing combat.

## Out of scope

- Changing actor movement, collision physics, input mapping, or combat rules; those are separate specifications.
- Later-level implementation or production palette changes (REN-16 is investigation only for M3).
- A full rewrite of the art direction, a higher resolution, a chunky/packed screen buffer on the Vector, literal reproduction of Apple II video memory, or a second EDD/CPU.
- UI redesign, status-bar layout changes, sound/music, cross-session saves, localization, or player-facing extras.

## Current implementation baseline (not frozen)

- Build via `python -m tools.build` produces `prince.fdd`; runtime checks boot it in `v6emul` with a boot ROM (`--fdd-autoboot`, start from RAM, do not use `-rom`) and drive it with real keys. Tests run under `xvfb-run` with `msgpack`.
- Editable art lives under `assets/` (levels/rooms, actor, sword, gates, HUD, dungeon props); build tools live under `tools/`; emulator scenarios live under `tests/`. The project layout may change under separate structural issues; requirements refer to behaviour, not frozen paths.
- The room codec packs two background planes and a compressed foreground coverage mask; dynamic patches carry frames per object type (gate, exit, sword, board, spikes, plate, debris). Overlap correction trailers are generated at build time. These are implementation choices that may be replaced when measured against REN-01 through REN-14.
