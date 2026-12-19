# Campaign Foundation — Shared Progression Across All Stages

## Evidence base and data-versus-stage boundary

- Level records are the 15 files `apple2/01 POP Source/Levels/LEVEL0` through `LEVEL14`, each 2,304 bytes (`0x900`). The editor copies in `apple2/04 Support/Levels/` are byte-identical for all 15 files (checked hashes match pairwise).
- The blueprint layout is documented in `apple2/04 Support/MakeDisk/S/COMMENTS.S:237-315`: BLUETYPE at `+0` (720 bytes, 24 rooms × 30 blocks), BLUESPEC at `+720` (720 bytes), LINKLOC at `+1440` (256 bytes), LINKMAP at `+1696` (256 bytes), MAP at `+1952` (96 bytes, four links per room), INFO at `+2048` (256 bytes). Object IDs are in `apple2/01 POP Source/Source/BGDATA.S:6-30`; player/guard start fields are read in `tools/level1.py` and `SUBS.S:1441-1605`.
- `LEVEL0` is the Apple II attract/demo blueprint, not a campaign stage. `TOPCTRL.S:149-162` accepts level 0 as demo and calls `DemoCtrl` for level 0 in `CTRL.S:566-570`; `TOPCTRL.S:532-538` ends that demo. Attract/demo mode is out of scope in `interface.md` and `cinematics.md`. The campaign therefore contains exactly 14 playable stages, `LEVEL1`–`LEVEL14`; a level file or an extra data exit pair is never by itself a playable stage.
- `apple2/04 Support/DRAZ/` and other reference artwork, build tools and disk-protection sources are development material, not stages. The campaign uses adapted Vector artwork under the project's asset rules.
- Facts in `full-game.md` were extracted from these records with the parser semantics in `tools/level1.py`; they are a data inventory, not evidence that a route was played. Runtime claims require emulator evidence on the candidate disk.

## Shared campaign state

| State | Reference anchor | Carry rule |
| --- | --- | --- |
| Stage number | `TOPCTRL.S:432-469`; `GAMEEQ.S` `level`, `NextLevel` | 1 through 14 in fixed order; changes only at a completion trigger. |
| Global timer | `SPECIALK.S:68-71,1261-1277`; `SUBS.S:1318-1332` | 60 timer minutes, 725 committed gameplay frames per minute; carries across stages and restarts; frozen outside active Gameplay. |
| Entry/restart health `origstrength` | `TOPCTRL.S:149-162,420-425`; `SUBS.S:1520-1526` | Starts at 3 (`initmaxstr`); set from `MaxKidStr` on stage completion (and at the Level 3 milestone). |
| Maximum health `MaxKidStr` | `TOPCTRL.S:1331-1353`; `CTRLSUBS.S:128,2020-2042` | Equals `origstrength` at stage entry/restart; type-2 potion raises it by 1 up to 10 and refills current health. |
| Current health `KidStrength` | `MISC.S:257-343`; `CTRLSUBS.S:2020-2042` | Starts equal to `MaxKidStr`; damage reduces it without wrapping; type-1 potion adds 1 up to `MaxKidStr`; zero kills. |
| Sword ability `gotsword` | `TOPCTRL.S:328-336`; `CTRL.S:1056-1068`; `MISC.S:263-276` | 0 on Level 1 entry/restart; 1 on entry/restart of every other stage; sword pickup sets 1. |
| Level 3 milestone `milestone` | `AUTO.S:1589-1600`; `SUBS.S:1476-1510`; `TOPCTRL.S:420-424` | Set once per Level 3 attempt after crossing the first gate; survives retries in Level 3; cleared on entering another stage and New Game. |
| Transient level state | `SUBS.S:1441-1470`; `TOPCTRL.S:260-325`; `MOVER.S:389-460` | Room, guard, gate, exit, plate, loose-floor, spike, pickup and alert state belong to the current attempt and are reset on entry/restart. |
| Random seed `RNDseed` | `GRAFIX.S:1381-1395` | Reference LCG `seed = (5 × seed + 23) mod 256`; deterministic for a fixed seed and input trace. |

## Requirements

### REQ-CAM-001 — Campaign stage set and data/stage distinction

The campaign SHALL consist of exactly 14 sequential stages corresponding one-to-one, in order, to `LEVEL1`–`LEVEL14` in the pinned reference. `LEVEL0` SHALL NOT be loaded or counted as a stage, and the build/validation manifest SHALL identify the 14 stage records separately from the demo record and from artwork or support files. There SHALL be no level selector, stage reordering, skipped stage or player-facing extra unlocked by stage data. A bundled data file containing multiple data exits, guard records or unreachable rooms SHALL NOT be split into additional stages.

Acceptance: the build manifest lists 14 stage records and explicitly labels `LEVEL0` as reference demo; New Game runs stage 1; no production flow addresses stage 0 or a stage outside 1–14; `full-game.md` has one acceptance row per stage.

### REQ-CAM-002 — Blueprint schema, validation and immutable source records

Each stage record SHALL be validated as a 2,304-byte blueprint with the six sections and sizes listed above. Validation SHALL accept all 14 pinned reference records without rewriting them, shall check room count 24, block indices 0–29, start room 1–24, start block 0–29, guard block ranges (or no guard), MAP entries in 0–24, reference bounds and trigger-link termination. BLUETYPE object IDs are masked with `0x1F`; BLUESPEC is interpreted per object kind; LINKLOC/LINKMAP plate links shall follow `MISC.S`/`MOVER.S` semantics (termination at `0xFF` or bit 7 of LINKLOC, bounded traversal, no unbounded loop on malformed data). Invalid runtime records SHALL fail deterministically before any gameplay state is changed. Source records in the repository SHALL remain immutable reference inputs; generated working state is per-attempt and never written back.

Acceptance: validation accepts all 14 reference records and rejects truncated, wrong-size, out-of-range and cyclic/corrupt link fixtures with a named error; no out-of-bounds read/write occurs; initial state is recreated from the immutable record on each entry/restart.

### REQ-CAM-003 — Shared object and trigger semantics across stages

All stages SHALL use one shared rule set for tile objects, plate links, gates, exits, loose floors, spikes, slicers, pickups, torches, guards and room transitions; no room-specific or stage-specific workaround is permitted outside the explicit hook inventory (REQ-CAM-011). Plate links SHALL resolve every target entry in order and stop at the reference termination rules; one plate may affect several mechanisms and mechanisms remain independent. Source plate kinds follow `BGDATA.S:10-23`: `pressplate=6` and `dpressplate=5` lower gates, `upressplate=15` raises gates, `rubble=14` jams a gate open; an exit target opens only when closed (`MOVER.S:561-590`). Gate initial state follows `FRAMEADV.S:2217-2234`: raw BLUESPEC 1 maps to open (`gmaxval=188`), raw 2 maps to closed (`gminval=0`). Plate timers use the low five bits of LINKMAP; gate timers and jammed state use the reference `MOVER.S` rules. Data links that target unsupported object kinds are rejected by validation unless the reference defines a handler.

Acceptance: representative multi-target, independent, timed, jammed, lower and exit links from all 14 stages behave identically under one engine path; no stage id or room number appears in shared mechanics code other than the enumerated hook dispatch; changing one stage's data cannot alter another stage's semantics.

### REQ-CAM-004 — Campaign state model, carry and reset rules

The game SHALL implement the state table above. On stage entry and restart: `MaxKidStr = origstrength` and `KidStrength = origstrength`. Type-1 potion adds one current point up to the maximum without wrapping; type-2 potion raises maximum health by one up to 10 and refills current health; damage never wraps below zero; death occurs at zero. On completion of a non-final stage, the next stage's `origstrength` SHALL be set to the completed attempt's `MaxKidStr`; current damage, guard health, room state and all transient level flags SHALL NOT carry. Level 1 entry/restart SHALL start with `gotsword=0`; every other stage entry/restart SHALL start with `gotsword=1`; sword pickup sets it to 1. The global timer, stage number, `milestone` (only while remaining in Level 3) and health rules above are the complete persistent campaign state supplied to later persistence (`saves.md`); no other level state is persistent.

Acceptance: scenario matrix covers start, potion type 1/2 at cap and below cap, damage, completion carry, Level 1 unarmed entry, sword pickup, restart reset and next-stage carry; observed maxima/current values and carried fields match the table; no transient object state leaks between stages or retries.

### REQ-CAM-005 — Stage entry initialization, entrance and start hooks

Entering any stage S in 1–14 SHALL: load the immutable blueprint; apply initial gadget states (`SUBS.S:1441-1470` with `FRAMEADV.S:2217-2246`), initial guards (`SUBS.S:1675-1730`) and room links; place the Prince at the INFO start room/block with `KidStartFace xor 0xFF`; restore health/timer/sword per REQ-CAM-004; close an entrance exit pair in the starting room when present (`TOPCTRL.S:1361-1380`); and apply only these exact stage hooks:

- **Level 1:** `gotsword=0`; push the press plate at room 5 block 2 to close its linked gate (room 5 block 9), and begin with the `stepfall` entry sequence (`TOPCTRL.S:328-336`; `SUBS.S:1531-1547`).
- **Level 3:** when `milestone` is nonzero, start in room 2 block 6 (column 6, row 0) with stored face `0xFF` (effective right) and erase the loose floor at room 7 block 4 to space; otherwise use the INFO start (`SUBS.S:1476-1510`).
- **Level 7:** after placement at room 17 block 22, cut down into room 1 as the scripted fall-in (`SUBS.S:1587-1600`).
- **Level 13:** start with the `running` pose sequence instead of the normal turn/stand sequence (`SUBS.S:1538-1548`).
- **All other stages:** normal start sequence with no extra entry hook.

Level-specific initial object placement from the blueprint (for example Level 4 mirror absent until opened, Level 5 thief absent until triggered, Level 8 mouse absent until triggered, Level 12/13 sword tiles as data) SHALL follow the resource and event inventory; no stage may inherit a transient hook from a previously loaded stage.

Acceptance: all 14 stage entries produce the documented start room/block/facing/health/sword and entrance state; retries reproduce the same initial state except timer and the allowed Level 3 milestone; hooks fire once at the documented entry; no disk access occurs during a controlled input action.

### REQ-CAM-006 — Completion triggers, advancement and inter-stage handoff

Advancement SHALL occur only through the reference completion trigger for the current stage:

- **Stages 1–5, 7–11 and 13:** using an open exit staircase (standing in front of an open `exit` tile and pressing up; `CTRL.S:1150-1168`; `COLL.S:1136-1175`) completes the stage and increments `NextLevel`. The exit pair is opened only through linked mechanisms per REQ-CAM-003; the pair behind the start is the closed entrance and does not complete the stage.
- **Stage 6:** when `level == 6`, `KidScrn == 1` and `KidY < 20`, the next-frame check increments `NextLevel` (plunge transition; `TOPCTRL.S:541-558`). The exit pair in room 22 is closed and unlinked data and is not the completion trigger.
- **Stage 12:** when `KidScrn == 23`, the next-frame check increments `NextLevel` to 13 and requests suppression of the first Level 13 announcement (`TOPCTRL.S:560-570`). Its only exit pair is the closed entrance in room 3; there is no stair completion.
- **Stage 13:** either open exit pair (room 3 blocks 13/14, room 5 blocks 24/25) is opened by its linked events; defeating the Vizier sets `exitopen` and triggers the room 24 block 0 plate so both exits open (`SUBS.S:1699-1730`). Using an open exit completes the stage; `GoneUpstairs` omits the exit music on level 13 (`COLL.S:1162-1175`).
- **Stage 14:** entering room/screen 5 (`PrepCut`, `TOPCTRL.S:1044-1052`) wins immediately; there is no next stage and no exit-stair completion.

Before loading the next stage, the campaign SHALL set that stage's `origstrength` from the completed attempt's `MaxKidStr`, reset `milestone`, validate the next stage number is 1–14 (reject/recover without corruption otherwise), and preserve the global timer. On forward progression to stages 2, 4, 6, 8, 9 and 12, the matching princess interlude (cuts 1, 2, 3, 8, 4, 5 respectively; `TOPCTRL.S:456-492`) SHALL be invoked once before gameplay per `cinematics.md`; skipping or completing it reaches the next stage start without ticking the timer. Retry/Continue SHALL NOT replay an already-passed interlude. Completion of stage 14 SHALL hand off to the victory ending/credits (`cinematics.md`) and never create a Stage 15.

Acceptance: each trigger advances exactly one stage and no other input/state does; special Stage 6/12/14 conditions match the exact predicates; normal stair stages require an open exit; timer and health carry; cut mapping matches the six boundaries; Level 13 announcement suppression is limited to the one in-memory transition; invalid next-stage values cannot corrupt state.

### REQ-CAM-007 — Global timer semantics and stage-specific expiry rules

Start at 60 timer minutes, with 725 active gameplay updates per minute (`SPECIALK.S:68-71`). Preserve the exact remainder across stages, retry and save/load. Freeze during menus, pause, defeat, completion, scenes and storage operations. Stages 1–12 expire at zero. Stage 13 permits a living player to continue at zero; stop the clock when the exit opens after victory. Stage 14 freezes time at entry. Death at zero loses; positive time permits normal retry. Continued forward play at zero does not authorize a retry (`TOPCTRL.S:576-596,1120-1135`; `interface.md` REQ-UI-006/009).

Acceptance: 725-pose counting, freeze conditions, restart preservation, cross-stage carry, save round-trip, stage 1–12 expiry, stage 13 final chance and stage 14 freeze are each exercised; no timer tick occurs during non-gameplay states or loading; `00` display and end behavior match the approved reconciliation.

### REQ-CAM-008 — Defeat, retry/restart and New Game separation

On death the death animation and song SHALL complete with the timer frozen; if remaining time is positive the game SHALL offer the Defeat/retry flow defined by `interface.md`, and if time is zero it SHALL enter the failure/Time Up path (stage 1–12 rules, and stage 13/14 exception rules in REQ-CAM-007). Selecting Retry Level, Restart Level or the `Ctrl+Down` shortcut (when allowed) SHALL reload only the current stage's initial state per REQ-CAM-005 and REQ-CAM-004: initial room/start position, entrance state, all guards, gates, exits, plates, loose floors, spikes, slicers, pickups and transient effects reset; `MaxKidStr` and `KidStrength` return to the stage's `origstrength`; `gotsword` follows the stage rule; `milestone` is preserved only for Level 3; the stage number and remaining timer are preserved. Restart SHALL NOT write a save, SHALL NOT replay a pre-level interlude, and SHALL NOT perform disk reads inside a controlled action. New Game SHALL separately reset stage 1, timer to 60:00, `origstrength=3`, `gotsword=0`, `milestone=0`, all transient state and the campaign seed; it SHALL NOT be substituted for Retry. At zero time no Retry Level shall start.

Acceptance: death with positive time → Defeat → Retry reproduces a fresh stage entry except timer, and with zero time enters the correct failure/Time Up flow; New Game resets everything; `Ctrl+Down` from gameplay/airborne/hanging/combat/dead/completed obeys `interface.md` and resets the stage; no save write occurs; no pre-level scene replays.

### REQ-CAM-009 — Level 3 milestone checkpoint

Crossing left from room 7 into room 2 on Level 3 (the `CUTLEFT` path calls `milestone3` while `CharScrn == 7`; `AUTO.S:1589-1600`) SHALL set `milestone=1` and copy `MaxKidStr` into `origstrength`. While `milestone` is set, every subsequent Level 3 entry/retry SHALL start in room 2 block 6 (column 6, row 0), stored face `0xFF` (effective right), and SHALL remove the loose floor at room 7 block 4 by changing it to space (`SUBS.S:1476-1510`); all other Level 3 data stays unchanged and retries before the trigger use the normal start. The milestone and its removed tile effect SHALL NOT affect any other stage, and loading another stage SHALL clear `milestone`. Retry SHALL preserve the timer.

Acceptance: before-trigger and after-trigger retries of Level 3 show the two distinct starts; room 2 block 6 position/facing and room 7 block 4 removal are exact; the pocket is restored on a fresh New Game; no other stage reads the milestone; timer is unchanged across the retry.

### REQ-CAM-010 — Deterministic RNG and replayable campaign evidence

All gameplay randomness SHALL come from a documented deterministic generator (reference `GRAFIX.S:1381-1395`: `seed := (5*seed + 23) mod 256`) seeded by campaign initialization/entry rules, with no host time, pointer or uninitialized memory source. For a fixed starting state, seed and input trace, the event/pose sequence SHALL reproduce the same key state. Test tooling may set/read seed and boundary state only at natural pauses or before the first gameplay input, never during active playback; production builds shall not expose player-facing cheat or level-select tools. Evidence records SHALL include the seed or an equivalent reproducible trace and the disk identity.

Acceptance: two replays with the same seed and real input trace produce identical event/pose observations; different seeds vary only documented random choices; no unseeded randomness; seed changes only via the documented RNG calls; test hooks absent from the release path.

### REQ-CAM-011 — Explicit stage-specific hooks and isolation

Stage-specific behavior SHALL be limited to the reference branches enumerated in `full-game.md`: Level 1 entry, Level 3 milestone/skeleton, Level 4 mirror/music/shadow, Level 5 thief, Level 6 plunge/shadow, Level 7 fall-in/weightless data, Level 8 mouse rescue, Level 12 theft/final shadow/merge/phantom bridge/room 23 completion, Level 13 crumble/Vizier/Jaffar alert/timer/exit and Level 14 room-5 victory/timer. Each hook shall be dispatched from shared engine logic through a stage identifier/data script and shall retain the exact source predicate and constants. Stages not listed in the hook inventory shall receive no special-case branch. Hooks shall not be used to bypass shared collision, input, rendering, combat or budget rules.

Acceptance: source audit maps every documented hook to a `full-game.md` requirement and test; each condition has a positive and a negative case on a stage where it must not fire; no shared rule test depends on a hidden stage number except the enumerated hooks.

### REQ-CAM-012 — Reference anomalies and owner-decision register

The campaign SHALL preserve the pinned reference records and SHALL record the following observed anomalies explicitly, without silently normalizing them:

1. **Level 14 gate initial bytes:** `LEVEL14` BLUESPEC room 13 block 15 (`file offset 1095`) is `188` and room 18 block 9 (`file offset 1239`) is `0`, while `FRAMEADV.S:2217-2234` expects raw 1 or 2 and indexes the two-byte `initsettings` table (`FRAMEADV.S:22-23`) with `x-1`. The remaining Level 14 gates are raw 2.
2. **Level 14 flask bytes:** all six `LEVEL14` flasks store `32, 32, 160, 32, 32, 64` in BLUESPEC (`file offsets 952, 1076, 1093, 1098, 1256, 1302`), whereas `LEVEL1`–`LEVEL13` store potion numbers 1–5 and `GETINITOBJ` shifts them left five bits (`FRAMEADV.S:2239-2246`). Re-shifting Level 14 values yields 0; the raw bytes decode already-shifted as potion types 1, 1, 5, 1, 1, 2.
3. **Guard profile tables for Level 14:** `basicstrength` and `basiccolor` (`AUTO.S:129-138`) contain entries for levels 0–13 only; Level 14 guards (rooms 11, 15, 24; unreachable by directed MAP links from start) would read past the tables in `AUTO.S:1930-1948`.
4. **Level 10 guard program 255:** room 21 block 15 stores program 255; `AUTO.S:1919-1928` clamps values `>= numprogs (12)` to default program 3 at load. This is defined reference behavior and shall be preserved without rewriting the record.
5. **Directed-unreachable data rooms:** stages contain rooms unreachable by following MAP links from the start (for example Level 1 rooms 13, 18, 24; Level 14 all rooms outside 1–6). They SHALL remain in the 24-room record and SHALL NOT be rewired or deleted; any diagnostic access to them is staged and labelled separately from a playthrough.

For anomalies 1–3 the owner SHALL choose one documented policy — execute the reference bytes as stored, or interpret already-encoded values as intended initialized states (gate 188 open / 0 closed; potion types 1/2/5; an explicit safe guard-table fallback) — before Level 14 acceptance. The resolution and its evidence SHALL be recorded in this register; tests shall not accept two mutually exclusive outcomes silently.

Acceptance: anomaly register lists exact files, offsets/values and source citations; an owner decision exists for each ambiguous case; validation/load never reads out of bounds or hangs; all 14 reference records still load; no source reference file is edited.

### REQ-CAM-013 — Between-level boundary snapshot for persistence

After a non-final stage completes, at the natural pause before the next stage's playlist/interlude, the campaign SHALL expose one immutable boundary snapshot for `saves.md`: next stage number (2–14), exact remaining global timer state (including sub-minute counters/message stage needed for zero drift), `origstrength` for the next stage (the completed attempt's `MaxKidStr`), `milestone=0`, and no transient room/guard/object state. Inventory/sword ability is derived from the next-stage rule and need not be a separate field unless the save schema requires it. The persistence layer alone owns serialization/storage and decides whether to write and where; it SHALL write only at this natural pause, SHALL NOT charge timer time, and SHALL NOT make a final-stage completion, defeat, Time Up, restart or mid-level state a next-level save. Loading a boundary snapshot SHALL enter the saved stage from its initial state per REQ-CAM-005 with the saved timer/health/campaign fields, bypassing already-seen intro/interludes (`cinematics.md` REQ-CN-012). A save write/load failure SHALL leave campaign flow usable and never hang.

Acceptance: snapshot values match the actual next-stage entry state (stage, timer, health, milestone, sword rule); save→cold boot→Continue restores the same values with zero timer drift and no scene replay; non-boundary events write nothing; failure paths do not block progression; no second disk or unapproved storage is assumed.

### REQ-CAM-014 — Integration with title, interface, cinematics and scope

New Game SHALL initialize the campaign state and run the intro (`cinematics.md`) before the first Level 1 gameplay pose with the timer stopped; normal forward transitions SHALL play the six required interludes once; Level Complete, Defeat, Time Up, Pause and Title transitions SHALL follow `interface.md` and preserve campaign state and timer rules; final victory SHALL hand off to the ending/credits; Continue (once M6 exists) SHALL resume the saved stage without intro/interludes. The campaign SHALL NOT include attract/demo mode (`LEVEL0`), level selection, difficulty settings, player-facing extras or title/gameplay auto-start. Screen text and scene script text SHALL come from the shared string IDs (`localization.md`) and the release path shall not depend on audio hardware.

Acceptance: New Game → intro → Level 1, forward interlude mapping, final Level 14 victory → ending/credits, Continue bypass, and return to Title are exercised with real keys; timer is frozen in every non-gameplay state; no out-of-scope selector/demo/extra exists; held inputs cannot leak across transitions.

### REQ-CAM-015 — Loading pauses, disk access and hardware budgets

Stage loading (blueprint/state/assets) SHALL occur only at natural pauses: Title/New Game boundary, after a completion trigger/interlude boundary, on Retry/Restart from a paused/dead state, or on Continue load. No FDD read or write SHALL occur inside a controlled gameplay action or active animation; during any allowed load/pause, gameplay simulation, input consumption and the global timer SHALL be frozen, and loading SHALL finish before the first accepted gameplay input. The campaign SHALL run on stock 64 KiB RAM, stock CPU, one 256 KiB EDD, one floppy and stock VI53; it SHALL use only EDD windows and resident/disk budgets proven by the audit, shall not assume the unverified upper EDD half and shall not require an extra disk. Packed formats including LZU5 shall be compared by measured complete-pause cost and workspace before use; extra disks require explicit owner approval. Every game-affecting PR shall refresh the verified playable `prince.fdd` from the build and keep the last playable disk for comparison; representative manual-test disks are required for owner review. Measurements shall record memory free, EDD occupancy/windows, disk bytes and worst load/cadence intervals.

Acceptance: disk access trace shows no load during active controlled actions; stage-load pauses are measured per stage and fit approved budgets; no unverified EDD window/compression is assumed; one-disk build boots on emulator; manual disk refresh and rollback copies exist per release procedure.

### REQ-CAM-016 — Per-stage visual theme selection

Each stage SHALL select its visual theme data using the reference per-level tables `MISC.S:770-775`: `bgset1` and `bgset2` indices `[0,0,0,0,1,1,1,2,2,2,1,1,2,2,1]` and `chset` indices `[0,0,0,1,2,2,3,2,2,2,2,2,4,5,5]` for level numbers 0–14. For stages 1–14 this gives background set/charset set: 1:0/0, 2:0/0, 3:0/1, 4:1/2, 5:1/2, 6:1/3, 7:2/2, 8:2/2, 9:2/2, 10:1/2, 11:1/2, 12:2/4, 13:2/5, 14:1/5. Theme palettes and decoration SHALL preserve each stage's visible distinction in the four-colour Vector display; palette-only differences may use beam-safe palette reprogramming (FastPalProg reference) only after measuring that geometry/masks are truly shared. No stage's geometry/masks shall be merged merely because its palette differs; rendering-specific rules remain in `rendering.md`.

Acceptance: each stage loads its reference style indices; visible captures of a representative room per stage match the accepted adapted theme; no missing palette transition/colour mixture; palette reprogramming is verified safe and restores gameplay colours.

### REQ-CAM-017 — Cross-stage cadence and regression parity

Shared physics, input eligibility, transitions and rendering budgets SHALL hold in every stage and every stage hook; no stage may trade an action, transition or contact for a timing exception. For each stage the worst visible pose/event interval and input latency SHALL be measured with the same replay/capture method against the accepted baseline, and stage loads/pauses shall be reported separately. A new stall or regression requires explicit owner approval with side-by-side evidence; an unresolved in-scope defect blocks campaign acceptance.

Acceptance: per-stage measurements and representative heavy-event captures exist for all 14 stages and all hook events; worst intervals/latency do not regress beyond approved budgets; no known physics/animation/compositing defect remains on the final candidate; measurements include actual loaded art/state and do not rely on staged still frames for cadence.

## Cross-document gaps and open decisions

- **Level 14 reference anomalies:** the bytes and source deviations in REQ-CAM-012 require an explicit owner policy before Level 14 can be accepted; the default proposal is to treat already-encoded gate/flask values as their intended initialized states and choose an explicit safe guard fallback, but this is not yet approved.
- **Persistence start point:** `saves.md` permits boundary saves after any non-final stage; Apple II `DOSAVEGAME` (`MISC.S:743-766`) refuses saves before level 3 and stores a smaller field set. Format/storage timing remains owned by M6; this campaign model supplies the full boundary snapshot.
- **Unreachable data rooms and staged evidence:** several stages have rooms unreachable via directed MAP links. They remain required data, but any test that enters them is staged and must not be reported as route evidence.
- **Budgets and hardware:** available free RAM/EDD windows and physical floppy behavior are still audited (`#16`, `#12`, `saves.md`); no physical hardware is currently available, so release acceptance remains emulator-based with documented limitations.
