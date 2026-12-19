# Full Campaign — Per-Stage Acceptance, Event Inventory and Release QA

## Evidence boundary and data files versus playable stages

- The 15 level files `apple2/01 POP Source/Levels/LEVEL0`–`LEVEL14` are 2,304-byte blueprints; `apple2/04 Support/Levels/` holds byte-identical copies of all 15 (checked pairwise). They are data files, not playable stages by themselves. The campaign uses exactly 14 stages: `LEVEL1`–`LEVEL14` (`campaign.md` REQ-CAM-001). `LEVEL0` is the Apple II demo/attract blueprint (`TOPCTRL.S:149-162,532-538`; `CTRL.S:566-570`) and is excluded from campaign stages and from release scope (`interface.md`, `cinematics.md`).
- Blueprint layout and object IDs are documented in `apple2/04 Support/MakeDisk/S/COMMENTS.S:237-315` and `apple2/01 POP Source/Source/BGDATA.S:6-30`. Start/guard/object parsing and map links follow `tools/level1.py` and `SUBS.S:1441-1605`.
- Every number and object location below is a property of the pinned records, extracted with the schema, not a claim that a candidate disk passed. A data-only row or an unreachable room is not a substitute for a playable stage; staged diagnostic entry is labelled separately from real-route evidence (`GEN07`).
- Both copies of the records must stay unmodified; source-art edits, room packing and disk layout are generated from editable project assets. Per-level themes are selected by `MISC.S:770-775` (`bgset1`/`bgset2` identical and `chset`), and guard base strength/colour by `AUTO.S:129-138` and `AUTO.S:1930-1948`.
- Directed reachability in the tables is computed by following the MAP bytes in their stored `left/right/up/down` direction from the start room; it describes data topology, not physical collision traversal. Unreachable rooms remain required data (`campaign.md` REQ-CAM-012) and must not be rewired or deleted.

## Stage map and data summary

### Start, theme, completion and exits

| Stage | Theme bg/ch | Start room:block (col,row) dir | Completion trigger | Data exit pair rooms |
| ---: | --- | --- | --- | --- |
| 1 | 0/0 | 1:0 (0,0) R | exit room 9 blocks 13/14 opened by upress room 9 block 0 | 9 |
| 2 | 0/0 | 5:13 (3,1) R | exit room 23 blocks 13/14 opened by upress room 9 block 11 | 5 (entrance), 23 |
| 3 | 0/1 | 9:24 (4,2) L | exit room 6 blocks 23/24 opened by upress room 6 block 8 | 6, 9 (entrance) |
| 4 | 1/2 | 1:16 (6,1) L | exit room 24 blocks 12/13 opened by upress room 4 block 17 | 1 (entrance), 24 |
| 5 | 1/2 | 7:24 (4,2) R | exit room 18 blocks 13/14 opened by upress room 18 block 18 | 7 (entrance), 18 |
| 6 | 1/3 | 24:12 (2,1) L | plunge: level 6, room 1, `KidY < 20` (`TOPCTRL.S:541-558`) | 22 (unlinked data), 24 (entrance) |
| 7 | 2/2 | 17:22 (2,2) R → fall in room 1 | exit room 3 blocks 23/24 opened by upress room 3 block 28 | 3 |
| 8 | 2/2 | 1:18 (8,1) R | exit room 3 blocks 21/22 opened by upress room 3 block 7 | 1 (entrance), 3, 11 (unreachable data) |
| 9 | 2/2 | 11:16 (6,1) R | exit room 5 blocks 23/24 opened by upress room 5 block 1 | 5, 11 (entrance) |
| 10 | 1/2 | 1:14 (4,1) R | exit room 8 blocks 23/24 opened by upress room 8 block 1 | 1 (entrance), 8, 23 (unlinked data) |
| 11 | 1/2 | 6:16 (6,1) L | exit room 24 blocks 16/17 opened by upress room 13 block 12 | 6 (entrance), 24 |
| 12 | 2/4 | 3:24 (4,2) L | room 23 visited: level 12 check increments `NextLevel` (`TOPCTRL.S:560-570`) | 3 (entrance only) |
| 13 | 2/5 | 23:19 (9,1) L | exit room 3 blocks 13/14 (or data pair room 5 blocks 24/25) via exit links; Vizier defeat opens them | 3, 5 |
| 14 | 1/5 | 4:14 (4,1) R | entering room 5 (Princess's room): victory (`TOPCTRL.S:1044-1052`) | 4 (entrance), 23 (unreachable data) |

The exit pair at a stage start room is the closed entrance (`entrance` closes an exit in the start screen, `TOPCTRL.S:1361-1380`); it is not the completion trigger. Stages 6, 12 and 14 do not complete via stairs. Stage 8's room 11 exit pairs are closed data with no event links and are in a directed-unreachable room.

### Objects, hazards and event-link counts

Columns: `Guards` = count of guard records; `Gates` = total (initially open by raw 1, and raw 188 where listed in REQ-CAM-012); `Loose`, `Spikes`, `Slicers`, `Rubble`, `Torches` = tile counts; `Plates` = press(6)/upress(15)/rubble(14); `Links` = plate-link entries counted by target action (`raise gate`, `lower gate`, `open exit`); `Reach` = rooms reachable by directed MAP links from start. `dpressplate` (5) occurs zero times in all 14 reference records.

| Stage | Guards | Gates | Loose | Spikes | Slicers | Rubble | Torches | Plates p/u/r | Links +/−/exit | Reach | Flasks by type | Sword |
| ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | --- | --- | ---: | --- | --- |
| 1 | 2 | 5 (1 open) | 12 | 11 | 0 | 10 | 40 | 2/9/10 | 19/2/1 | 21/24 | 1×4 | r15:b22 |
| 2 | 5 | 3 (1 open) | 7 | 6 | 0 | 20 | 31 | 2/3/20 | 43/2/1 | 24/24 | 1×6, 2×1, 5×1 | — |
| 3 | 0 | 2 (0 open) | 4 | 1 | 5 | 22 | 32 | 0/4/22 | 25/0/1 | 22/24 | 1×3, 2×1 | — |
| 4 | 4 | 12 (4 open) | 4 | 13 | 4 | 4 | 41 | 2/12/4 | 19/2/1 | 24/24 | 1×4, 2×1 | — |
| 5 | 4 | 17 (4 open) | 4 | 12 | 6 | 1 | 26 | 3/13/1 | 14/4/1 | 19/24 | 1×5, 2×1 | — |
| 6 | 1 | 9 (1 open) | 3 | 12 | 3 | 4 | 24 | 2/8/4 | 14/2/0 | 14/24 | 1×2 | — |
| 7 | 3 | 10 (3 open) | 6 | 9 | 4 | 9 | 26 | 6/10/9 | 20/7/1 | 24/24 | 1×1, 2×1, 3×1 | — |
| 8 | 5 | 7 (0 open) | 3 | 11 | 6 | 18 | 29 | 2/8/18 | 63/4/1 | 21/24 | 1×4, 5×1 | — |
| 9 | 4 | 8 (1 open) | 8 | 8 | 7 | 11 | 30 | 3/12/11 | 23/3/1 | 24/24 | 1×3, 2×1, 4×2 | — |
| 10 | 6 | 10 (0 open) | 18 | 6 | 3 | 2 | 30 | 3/11/2 | 20/4/1 | 19/24 | 1×3 | — |
| 11 | 3 | 2 (1 open) | 47 | 22 | 1 | 0 | 14 | 4/2/0 | 2/4/1 | 23/24 | 1×3, 2×1 | — |
| 12 | 0 | 1 (0 open) | 22 | 1 | 0 | 5 | 10 | 0/2/5 | 7/0/0 | 24/24 | — | r15:b1 |
| 13 | 1 | 1 (0 open) | 31 | 4 | 0 | 7 | 16 | 0/2/7 | 0/0/18 | 11/24 | 1×1 | r15:b1 |
| 14 | 3 | 5 (raw quirks) | 3 | 4 | 0 | 13 | 34 | 2/7/13 | 23/3/0 | 6/24 | 1×4, 2×1, 5×1 (raw encoded) | — |

Potion type meanings (`MISC.S:257-343`): 1 = heal 1 point up to max; 2 = raise max by 1 (cap 10) and refill; 3 = weightless; 4 = invert screen; 5 = yecch (−1 current). Guard program numbers use fighter parameter tables `AUTO.S:99-140`; program values `>= 12` are clamped to default 3 (`AUTO.S:1919-1928`). Base guard strengths/colours per stage come from `AUTO.S:129-138` (Level 1: 3/blue, 2: 3/blue, 3: 3/blue, 4: 3/red, 5: 4/red, 6: 5/red, 7: 4/blue, 8: 4/blue, 9: 5/blue, 10: 5/red, 11: 5/red, 12: 4/blue, 13: 6/blue; Level 14 lookup is out of table, see REQ-CAM-012).

## Unique event inventory

Event IDs are stable identifiers for acceptance and issue mapping; they are not implementation names. `EV-G*` are campaign-wide events, `EV-S*` are stage hooks, `EV-I*` are interludes. A row is verified only by its stated trigger and observable outcome on the candidate disk; source inspection alone does not close it.

### Campaign-wide events

| ID | Trigger and required outcome | Reference | Requirements |
| --- | --- | --- | --- |
| EV-G01 | New Game initializes stage 1, 60:00 timer, `origstrength=3`, `gotsword=0`, `milestone=0`, seed; intro runs before Level 1 with timer stopped. | `TOPCTRL.S:149-162,165-177,329-348`; `campaign.md` REQ-CAM-004/014; `cinematics.md` REQ-CN-007 | REQ-CAM-004, REQ-CAM-014, REQ-FG-018 |
| EV-G02 | Any stage entry: load immutable record, initialize gadgets/guards, place Prince at start, close entrance exit, apply only the stage's entry hook; no transient state leaks. | `TOPCTRL.S:260-325,1361-1380`; `SUBS.S:1441-1605` | REQ-CAM-005, REQ-FG-001..014 |
| EV-G03 | Normal open-stair completion on stages 1–5,7–11,13: climb open exit, increment stage, apply next-stage strength/milestone rules and correct pre-level interlude. | `CTRL.S:1150-1168`; `COLL.S:1136-1175`; `TOPCTRL.S:407-492` | REQ-CAM-006, REQ-CAM-013, REQ-CAM-014 |
| EV-G04 | Non-final completion boundary produces the immutable snapshot for `saves.md` at a natural pause; no timer tick; final/defeat/Time Up/restart write nothing. | `MISC.S:743-766`; `saves.md` REQ-SV-006..008 | REQ-CAM-013, REQ-FG-022 |
| EV-G05 | Defeat: death animation/song ends, timer frozen, Retry/Restart reloads current stage initial state with entry health and preserved timer; no save; no retry at zero time. | `TOPCTRL.S:1120-1165`; `SUBS.S:1476-1605`; `interface.md` REQ-UI-008/009 | REQ-CAM-008, REQ-FG-019 |
| EV-G06 | Timer expiry/final chance: stages 1–12 fail at zero; stage 13 continues at zero while alive and stops clock when `exitopen` is set; stage 14 clock is stopped; death at zero fails. | `TOPCTRL.S:576-596,1120-1135`; `SPECIALK.S:68-71,1261-1277` | REQ-CAM-007, REQ-FG-021 |
| EV-G07 | Stage 14 room 5 victory: immediate YouWin, no next stage, ending and credits per `cinematics.md`; timer stopped; no campaign save boundary. | `TOPCTRL.S:1044-1052,1080-1087`; `SUBS.S:521-573`; `MASTER.S:661-675` | REQ-CAM-006, REQ-CAM-014, REQ-FG-018 |

### Stage hooks and scripted events

| ID | Stage | Trigger and required outcome | Reference | Requirements |
| --- | ---: | --- | --- | --- |
| EV-S01 | 1 | Start room 1 block 0 without sword; press plate room 5 block 2 lowers linked gate room 5 block 9; entry uses `stepfall` sequence. | `TOPCTRL.S:328-336`; `SUBS.S:1531-1547`; LEVEL1 links `(5,2)→(5,9)` | REQ-FG-001, REQ-CAM-005 |
| EV-S02 | 3 | Left cut out of room 7 sets `milestone=1` and `origstrength=MaxKidStr`; retry starts room 2 block 6 with stored face `0xFF`, removes loose room 7 block 4; reset on stage change. | `AUTO.S:1589-1600`; `SUBS.S:1476-1510` | REQ-FG-003, REQ-CAM-009 |
| EV-S03 | 3 | With no active opponent, `exitopen != 0`, room 1 visible and `KidBlockX` 2 or 3: bones at room 1 block 15 (x5,y1) become floor; skeleton spawns at x5,y1 facing left, program 2, ID 4, strength 3, sword ready. | `MISC.S:595-670`; LEVEL3 room 1 block 15 | REQ-FG-003, REQ-CAM-011 |
| EV-S04 | 4 | When the exit reaches open, mirror appears at room 4 block 4 (x4,y0); standing before it draws a mirrored reflection; wrong-side/hidden rules follow source. | `SUBS.S:1743-1758`; `MOVER.S:805`; `MISC.S:482-561` | REQ-FG-004, REQ-CAM-011 |
| EV-S05 | 4 | Once exit is open (`exitopen != 0` and not the `77` sentinel), row 0 in room 11 plays the Danger mirror cue once and sets the sentinel; no repeat. | `AUTO.S:1639-1659` | REQ-FG-004, REQ-CAM-011 |
| EV-S06 | 4 | Running jump at mirror from right facing left (`CharPosn` 39–43) smashes it, sets `createshad=0xFF`; reflection comes alive as Shadowman with ID 1, `MaxOppStr=MaxKidStr`, Prince strength set to 1; mirror-level shadow run/vanish rules apply. | `COLL.S:537-562`; `MISC.S:563-580`; `AUTO.S:308-316` | REQ-FG-004, REQ-CAM-011 |
| EV-S07 | 5 | In room 24, while flask at block 3 remains, thief spawns at `shadpos5`; once gate room 24 block 1 state `>= 20`, played sequence `ShadProg5` runs, the flask is removed/stolen, and thief vanishes after `CharX < 15`. | `AUTO.S:272-303,1084-1088,1128-1138,1806-1825`; `MOVER.S` pickup path | REQ-FG-005, REQ-CAM-011 |
| EV-S08 | 6 | On level 6, when room 1 is visible and `KidY < 20`, next-frame transition increments `NextLevel` and sets `KidY=-1`; no stair completion. | `TOPCTRL.S:541-558` | REQ-FG-006, REQ-CAM-006 |
| EV-S09 | 6 | On room 1, shadow spawns at `shadpos6a` (stand, x=0x51,y=0x76, block (0,1)); Danger cue once with `exitopen=77`; when `KidPosn==43` and `KidX<0x80` it presses then advances. | `AUTO.S:253-263,1084-1086,1779-1804` | REQ-FG-006, REQ-CAM-011 |
| EV-S10 | 7 | Start placement at room 17 block 22 is followed by a down cut into room 1 as the fall-in start; no entrance exit pair in room 17. | `SUBS.S:1587-1600` | REQ-FG-007, REQ-CAM-005 |
| EV-S11 | 7 | Flask type 3 at room 1 block 28 applies weightless state for 200 frames with `vibes=3`; weightless gravity uses term velocity 4/accel 1; expiry flash behavior matches source. | `MISC.S:311-322`; `SUBS.S:1610-1645`; `TOPCTRL.S:1684-1700` | REQ-FG-007 |
| EV-S12 | 8 | After an exit is open and room 16 is visited, `exitopen` increments from 1 to 150; at 150 a mouse spawns at top row x=200 facing left with `Mscurry`, crosses the top upress plate (opening gate room 16 block 3 via link), and vanishes; no repeat. | `TOPCTRL.S:1661-1677`; `MISC.S:352-373`; `AUTO.S:193-224`; LEVEL8 room 16 links | REQ-FG-008, REQ-CAM-011 |
| EV-S13 | 12 | During a right-edge cut while current room is 18, if the sword tile at room 15 block 1 (x1,y0) exists, it is removed to floor. | `AUTO.S:1555,1603-1614` | REQ-FG-012, REQ-CAM-011 |
| EV-S14 | 12 | On entering room 15 with `exitopen==0`, `mergetimer==0` and sword tile removed, final shadow spawns at `shadpos12` with `stepfall`, ID 1, strength 4; `exitopen` set to 1; waits/advances/duels per `FinalShad`, including sword-up/offguard branches. | `AUTO.S:1754-1804,319-435,1089-1092` | REQ-FG-012, REQ-CAM-011 |
| EV-S15 | 12 | Kid/shadow damage mirrors through `ChgKidStr`/`ChgOppStr`; killing either triggers `UNHOLY` mutual death/lightning; facing-down merge triggers white flash, `boostmeter`, rejoin sound, `mergetimer=42`, shadow absorbed and vanished. | `TOPCTRL.S:1313-1330`; `MISC.S:450-470`; `AUTO.S:390-435` | REQ-FG-012, REQ-CAM-011 |
| EV-S16 | 12 | When `mergetimer < 0`, on `CharBlockY==0` in room 2 or 13 with block column `>=6`, missing floor underfoot creates a floor tile on the fly as the Prince steps. | `CTRL.S:326-355` | REQ-FG-012, REQ-CAM-011 |
| EV-S17 | 12 | In room 23 the next-frame level-12 check increments `NextLevel` to 13, sets `skipmessage=1`, and loads the next stage without a stair exit. | `TOPCTRL.S:560-570` | REQ-FG-012, REQ-CAM-006 |
| EV-S18 | 13 | On visible screen 23 or 16, loose floors in the screen above at bottom row columns 2–7 are triggered with randomized negative initial wiggle state (`breakloose1`). | `SUBS.S:103-140` | REQ-FG-013, REQ-CAM-011 |
| EV-S19 | 13 | While `exitopen==0` and room 3 is visible, Jaffar's cue plays; Vizier alert waits for the current song cue to finish before en garde. | `AUTO.S:1621-1631,185-186,496-505` | REQ-FG-013, REQ-CAM-011 |
| EV-S20 | 13 | Defeating the Vizier plays victory cue/white flash, sets `exitopen=1`, stops the level clock, pushes room 24 block 0 plate to open both linked exit pairs; exit completion uses no level-13 exit music. | `SUBS.S:1699-1730`; `TOPCTRL.S:576-592`; `COLL.S:1162-1175` | REQ-FG-013, REQ-CAM-006/007 |
| EV-S21 | 14 | Moving into room 5 immediately triggers YouWin before normal room presentation; clock stopped; ending/credits handoff; no next stage. | `TOPCTRL.S:1044-1052,1080-1087` | REQ-FG-014, REQ-CAM-006/014 |

### Interludes (owned by `cinematics.md`; triggered by campaign)

| ID | Boundary | Trigger and required handoff | Reference | Requirements |
| --- | --- | --- | --- | --- |
| EV-I01 | Stage 1 → 2 | Princess cut 1 before entering stage 2; skippable to stage 2 start; no timer tick. | `TOPCTRL.S:456-481`; `SUBS.S:594-640` | REQ-CAM-006, REQ-CAM-014 |
| EV-I02 | Stage 3 → 4 | Princess cut 2 before entering stage 4. | `TOPCTRL.S:457-483`; `SUBS.S:646-657` | REQ-CAM-006, REQ-CAM-014 |
| EV-I03 | Stage 5 → 6 | Princess cut 3 before entering stage 6. | `TOPCTRL.S:459-485`; `SUBS.S:640-645` | REQ-CAM-006, REQ-CAM-014 |
| EV-I04 | Stage 7 → 8 | Princess cut 8 (mouse sent) before entering stage 8. | `TOPCTRL.S:463-491`; `SUBS.S:456-493` | REQ-CAM-006, REQ-CAM-014 |
| EV-I05 | Stage 8 → 9 | Princess cut 4 (mouse returns) before entering stage 9. | `TOPCTRL.S:465-487`; `SUBS.S:496-519` | REQ-CAM-006, REQ-CAM-014 |
| EV-I06 | Stage 11 → 12 | Princess cut 5 (ominous hourglass) before entering stage 12. | `TOPCTRL.S:467-489`; `SUBS.S:590-630` | REQ-CAM-006, REQ-CAM-014 |

## Per-stage acceptance requirements

Each stage requirement is the normative outcome for that stage. Invariants from `campaign.md` apply: shared entry/timer/retry/loading rules, one shared engine, no map edits, no new disk read inside active input, no room hack. Existing open issue packages `#7`–`#12`, `#16`, `#20`, `#23` and `#13` remain prerequisites outside this set; they do not certify a full stage.

### REQ-FG-001 — Stage 1 (LEVEL1): starting cell, sword, guards and exit staircase

Data: theme 0/0; start room 1 block 0 (0,0) facing right; no start-room exit. Guards: room 3 block 17 (7,1) left program 0; room 21 block 6 (6,0) left program 0. Gates: room 5 block 9 open (raw 1), room 5 block 5, room 7 block 9, room 8 block 9, room 12 block 9 closed. Flasks type 1 at room 5 block 23, room 14 block 5, room 17 block 23, room 22 block 6. Sword at room 15 block 22; completion exit pair at room 9 blocks 13/14 opened by upress room 9 block 0. Hazards/data: 12 loose, 11 spike cells, 40 torches, 10 rubble, 2 press/9 upress/10 rubble plates; links 19 raise gate, 2 lower gate, 1 exit. Directed reachable rooms 21/24 (13, 18, 24 unreachable data).

Acceptance: EV-S01 entry has no sword and the initial plate closes gate (5,9); sword is obtainable only at (15,22) and persists; both guards, all four type-1 flasks, all 12 loose panels (including cross-room falls into room 2), spikes, gates and 22 links behave under shared rules; exit opens only through the (9,0) plate and using the open staircase completes to stage 2 with EV-I01; return visits and retries restore initial state except timer; no unreachable room is counted as route evidence.

### REQ-FG-002 — Stage 2 (LEVEL2): five guards, entrance/exit pairs and potion mix

Data: theme 0/0; start room 5 block 13 (3,1) facing right; entrance exit pair room 5 blocks 12/13; completion exit room 23 blocks 13/14 opened by upress room 9 block 11. Guards: room 4 block 10 (0,0) right program 1; room 7 block 11 (1,1) right program 2; room 11 block 13 (3,1) right program 1; room 15 block 10 (0,0) right program 1; room 24 block 10 (0,0) right program 3. Gates: room 13 block 15 open; room 7 block 9 and room 18 block 9 closed. Flasks: six type 1 at rooms 3:b25(5,2), 6:b27(7,2), 8:b22(2,2), 12:b26(6,2), 13:b18(8,1), 18:b26(6,2); type 5 at 13:b13(3,1); type 2 at 20:b12(2,1). No sword. 7 loose, 6 spike cells, 20 rubble, 31 torches, 2 press/3 upress/20 rubble plates; links 43 raise gate, 2 lower gate, 1 exit. All 24 rooms reachable by directed MAP.

Acceptance: entrance pair closes at entry and completion requires the room 23 staircase opened by room 9 block 11; all 24 rooms, all five guards, all eight pickups with their exact potion effects (type 1, 2 and 5), gates and 46 links are exercised; no sword object exists; completion advances to stage 3 with no interlude; retry resets the stage while preserving timer.

### REQ-FG-003 — Stage 3 (LEVEL3): skeleton, checkpoint, slicers and exit

Data: theme 0/1; start room 9 block 24 (4,2) facing left; entrance exit room 9 blocks 23/24; completion exit room 6 blocks 23/24 opened by upress room 6 block 8. No guards. Gates room 2 block 9 and room 5 block 9 closed. Flasks type 1 at room 2 block 7, room 17 block 23, room 21 block 4; type 2 at room 16 block 5. No sword. 4 loose, 1 spike cell, 5 slicers, 22 rubble, 32 torches, 0 press/4 upress/22 rubble plates; links 25 raise gate, 1 exit. Directed reachable rooms 22/24 (23, 24 unreachable data).

Acceptance: EV-S03 skeleton rises only under the exact room-1/exit-open/block-2-or-3 conditions from bones at room 1 block 15 and behaves as skeleton program 2 with sword; EV-S02 checkpoint (campaign REQ-CAM-009) and normal start both pass; the single spike, five slicers, four loose panels, gates and exit links work; completion to stage 4 uses EV-I02; retry restores the stage including removal of the milestone loose panel only when milestone is active.

### REQ-FG-004 — Stage 4 (LEVEL4): mirror appearance, shadow, danger cue and exits

Data: theme 1/2; start room 1 block 16 (6,1) facing left; entrance exit room 1 blocks 15/16; completion exit room 24 blocks 12/13 opened by upress room 4 block 17. Guards: room 2 block 14 (4,1) right program 4; room 18 block 5 (5,0) left program 3; room 22 block 8 (8,0) left program 3; room 24 block 15 (5,1) left program 4. Gates: open at room 6 block 19, room 7 block 19, room 17 block 9, room 24 block 19; closed at room 1 block 19, room 8 block 19, room 9 block 19, room 10 block 6, room 14 block 9, room 16 block 19, room 18 block 1, room 23 block 9. Flasks type 1 at room 3 block 17, room 7 block 27, room 12 block 17, room 22 block 10; type 2 at room 23 block 5. No sword. 4 loose, 13 spike cells, 4 slicers, 4 rubble, 41 torches, 2 press/12 upress/4 rubble plates; links 19 raise gate, 2 lower gate, 1 exit. All 24 rooms reachable.

Acceptance: mirror is absent initially; EV-S04 mirror appears at room 4 block 4 only when the exit opens, reflection obeys mirror-side rules; EV-S05 danger cue fires once at room 11 row 0 and sets sentinel 77; EV-S06 mirror smash and shadow emergence run with source strengths and shadow behavior; all guards, flasks, spikes, slicers, loose panels, 12 gates and 22 links work; completion to stage 5 uses EV-I03; retry removes the dynamically added mirror and resets all state.

### REQ-FG-005 — Stage 5 (LEVEL5): thief sequence and early gate network

Data: theme 1/2; start room 7 block 24 (4,2) facing right; entrance exit room 7 blocks 23/24; completion exit room 18 blocks 13/14 opened by upress room 18 block 18. Guards: room 8 block 5 (5,0) right program 3; room 9 block 15 (5,1) left program 3; room 12 block 12 (2,1) right program 4; room 16 block 12 (2,1) right program 4. Gates: 17 total; open at room 8 blocks 9 and 29, room 10 block 18, room 13 block 23; remaining 13 closed. Flasks type 1 at room 2 block 25, room 4 block 6, room 7 block 7, room 14 blocks 24 and 25; type 2 at room 24 block 3. No sword. 4 loose, 12 spike cells, 6 slicers, 1 rubble, 26 torches, 3 press/13 upress/1 rubble plates; links 14 raise gate, 4 lower gate, 1 exit. Directed reachable rooms 19/24 (1, 3, 5, 6, 19 unreachable data).

Acceptance: EV-S07 thief spawns in room 24 while the room 24 block 3 flask exists; gate room 24 block 1 opening (`>=20`) starts the sequence and the flask is removed/stolen per reference; all reachable guards, flasks, hazards, gates and links behave; unreachable data rooms are retained and not reported as route; completion requires room 18 exit opened by room 18 block 18; retry restores initial room 24 gate/flask and resets thief state.

### REQ-FG-006 — Stage 6 (LEVEL6): plunge transition and room-1 shadow

Data: theme 1/3; start room 24 block 12 (2,1) facing left; entrance exit room 24 blocks 11/12. Completion is the plunge in EV-S08; exit pair room 22 blocks 15/16 is closed data with no event link. Guard: room 6 block 12 (2,1) right program 5. Gates: 9 total; open room 13 block 23; closed room 1 block 12, room 2 block 19, room 4 block 19, room 5 block 19, room 6 block 19, room 13 block 19, room 18 block 19, room 22 block 19. Flasks type 1 at room 14 blocks 24 and 25 (room 14 is directed-unreachable). No sword. 3 loose, 12 spike cells, 3 slicers, 4 rubble, 24 torches, 2 press/8 upress/4 rubble plates; links 14 raise gate, 2 lower gate, no exit link. Directed reachable rooms 14/24 (4,8,13,14,16,17,19,20,21,22 unreachable).

Acceptance: stage enters at room 24; all reachable objects/links and room 6 guard work; EV-S09 shadow on room 1 and its exact `KidPosn`/`KidX` plate branch work; reaching room 1 with `KidY<20` triggers EV-S08 to stage 7 (no interlude) with state carry; exit room 22 never acts as completion; retry resets stage including shadow/gates/loose state; unreachable data (including the two flasks) covered only by staged labelled checks.

### REQ-FG-007 — Stage 7 (LEVEL7): scripted fall-in and weightless potion

Data: theme 2/2; start record room 17 block 22 (2,2) facing right, then EV-S10 fall-in to room 1; no start-room exit pair. Completion exit room 3 blocks 23/24 opened by upress room 3 block 28. Guards: room 2 block 4 (4,0) left program 1; room 10 block 2 (2,0) left program 3; room 22 block 26 (6,2) left program 2. Gates: 10 total; open room 7 block 22, room 8 block 11, room 10 block 18; remaining seven closed. Flasks: type 3 at room 1 block 28; type 2 at room 6 block 25; type 1 at room 24 block 25. No sword. 6 loose, 9 spike cells, 4 slicers, 9 rubble, 26 torches, 6 press/10 upress/9 rubble plates; links 20 raise gate, 7 lower gate, 1 exit. All 24 rooms reachable.

Acceptance: EV-S10 placement/cut sequence lands in room 1 as reference; EV-S11 type-3 flask at room 1 block 28 grants weightless for 200 frames with vibes and modified gravity, expiry flash; all other guards/flasks/loose/gates/slicers/links work; completion exit opens from room 3 block 28 and advances to stage 8 with EV-I04; retry restores normal start and resets all transient effects.

### REQ-FG-008 — Stage 8 (LEVEL8): mouse rescue, exit and data exit pairs

Data: theme 2/2; start room 1 block 18 (8,1) facing right; entrance exit room 1 blocks 17/18; completion exit room 3 blocks 21/22 opened by upress room 3 block 7; room 11 has two extra closed exit pairs (blocks 12/13 and 15/16) with no event links and is directed-unreachable. Guards: room 5 block 5 (5,0) right program 7; room 12 block 1 (1,0) left program 2; room 19 block 15 (5,1) left program 0 (unreachable room); room 22 block 27 (7,2) left program 3; room 24 block 6 (6,0) left program 3. Gates: all 7 closed at room 7 block 9, room 13 block 9, room 15 block 15, room 16 block 3, room 16 block 9, room 22 block 9, room 23 block 9. Flasks: type 5 at room 2 block 15; type 1 at room 7 block 17, room 14 block 28, room 17 block 22, room 23 block 12. No sword. 3 loose, 11 spike cells, 6 slicers, 18 rubble, 29 torches, 2 press/8 upress/18 rubble plates; links 63 raise gate, 4 lower gate, 1 exit. Directed reachable rooms 21/24 (11,15,19 unreachable).

Acceptance: EV-S12 mouse rescue occurs only after exit open and the full room-16 wait count of 150, spawns at exact position, opens gate room 16 block 3 through the linked plate and vanishes without repeating; all reachable guards, flasks (including type 5), hazards and gates work; room 11 exit pairs never complete a stage and remain data; completion requires exit room 3 opened by room 3 block 7 and advances to stage 9 with EV-I05; retry resets mouse/exit counter and all transient state.

### REQ-FG-009 — Stage 9 (LEVEL9): four guards, invert potions and dense gate links

Data: theme 2/2; start room 11 block 16 (6,1) facing right; entrance exit room 11 blocks 15/16; completion exit room 5 blocks 23/24 opened by upress room 5 block 1. Guards: room 2 block 7 (7,0) left program 3; room 13 block 27 (7,2) left program 1; room 17 block 10 (0,0) right program 3; room 20 block 3 (3,0) left program 1. Gates: 8 total; open room 22 block 25; closed room 1 blocks 5 and 11, room 2 block 9, room 4 block 19, room 10 block 29, room 12 block 19, room 18 block 12. Flasks: type 1 at room 3 block 11, room 15 block 2, room 19 block 28; type 2 at room 6 block 3; type 4 at room 7 block 17 and room 10 block 4. No sword. 8 loose, 8 spike cells, 7 slicers, 11 rubble, 30 torches, 3 press/12 upress/11 rubble plates; links 23 raise gate, 3 lower gate, 1 exit. All 24 rooms reachable.

Acceptance: all 4 guards, both type-4 potions (inversion toggles and redraws safely), all 6 flasks, gates/links, loose panels, spikes and slicers are exercised; completion exit room 5 opens only via room 5 block 1; advance to stage 10 with no interlude; retry resets inversion and all transient state while preserving timer.

### REQ-FG-010 — Stage 10 (LEVEL10): six guards, default-program record and exit

Data: theme 1/2; start room 1 block 14 (4,1) facing right; entrance exit room 1 blocks 13/14; completion exit room 8 blocks 23/24 opened by upress room 8 block 1; extra exit pair room 23 blocks 13/14 has no event link and room 23 is directed-unreachable. Guards: room 2 block 24 (4,2) left program 3; room 5 block 2 (2,0) right program 4; room 7 block 6 (6,0) right program 3; room 8 block 22 (2,2) left program 4; room 14 block 7 (7,0) left program 3; room 21 block 15 (5,1) left program 255 (runtime clamps to default 3; room 21 directed-unreachable). Gates: 10, all closed (room 1 blocks 7,9,27,29; room 5 blocks 9,29; room 7 block 26; room 8 blocks 9,29; room 10 block 18). Flasks type 1 at room 2 block 6, room 17 block 24, room 22 block 28. No sword. 18 loose, 6 spike cells, 3 slicers, 2 rubble, 30 torches, 3 press/11 upress/2 rubble plates; links 20 raise gate, 4 lower gate, 1 exit. Directed reachable rooms 19/24 (6,21,22,23,24 unreachable).

Acceptance: stage entry/exit works; all reachable guards, three type-1 flasks, 18 loose panels, hazards, gates and links are exercised; room 21 program-255 record is preserved raw in data and any staged load/clamp matches default program 3; room 23 exit never completes; completion through room 8 exit advances to stage 11; retry resets all state.

### REQ-FG-011 — Stage 11 (LEVEL11): large loose-floor field and sparse mechanism set

Data: theme 1/2; start room 6 block 16 (6,1) facing left; entrance exit room 6 blocks 15/16; completion exit room 24 blocks 16/17 opened by upress room 13 block 12. Guards: room 15 block 7 (7,0) left program 4; room 16 block 7 (7,0) left program 3; room 22 block 8 (8,0) right program 4. Gates: room 2 block 17 open; room 19 block 18 closed. Flasks type 1 at room 1 block 27, room 14 block 23, room 20 block 22; type 2 at room 6 block 0. No sword. 47 loose, 22 spike cells, 1 slicer, 0 rubble, 14 torches, 4 press/2 upress/0 rubble plates; links 2 raise gate, 4 lower gate, 1 exit. Directed reachable rooms 23/24 (18 unreachable).

Acceptance: entry/exit works and exit opens from room 13 block 12; the 47 loose panels (including cross-room falls and cascades within shared rules), 22 spike cells, one slicer, guards, potions, gates and 7 links are exercised across reachable rooms; room 18 remains data; completion advances to stage 12 with EV-I06; retry resets all object state while timer carries; performance measured for the dense loose-floor scenes (REQ-CAM-017).

### REQ-FG-012 — Stage 12 (LEVEL12): sword theft, final shadow, phantom bridge and room-23 exit

Data: theme 2/4; start room 3 block 24 (4,2) facing left; entrance exit room 3 blocks 23/24 only. No stair completion; room 23 triggers EV-S17. No initial guards. Gate: room 18 block 1 closed; 7 event links all raise this gate from rubble/upress sources. Sword at room 15 block 1 (1,0). No flasks. 22 loose, 1 spike cell, 0 slicers, 5 rubble, 10 torches, 0 press/2 upress/5 rubble plates; links 7 raise gate, no exit link. All 24 rooms reachable by directed MAP.

Acceptance: EV-S13 removes the sword at room 15 block 1 under the exact room-18 right-cut condition; EV-S14 spawns the final shadow only when room 15 is entered after sword removal with `exitopen==0`/`mergetimer==0`; EV-S15 symmetric damage/mutual death/merge outcome and EV-S16 phantom bridge floor creation in rooms 2 and 13 obey exact conditions; all 22 loose panels, spikes, gate/link, torches and rubble behave; entering room 23 advances directly to stage 13 with announcement suppression (no interlude); retry resets gate/sword/merge timers/shadow state; no stair exit exists.

### REQ-FG-013 — Stage 13 (LEVEL13): entry crumble, Vizier, exits and clock stop

Data: theme 2/5; start room 23 block 19 (9,1) facing left with running entry sequence; no start-room exit pair. Exits: room 3 blocks 13/14 and room 5 blocks 24/25; nine plate link lists (18 exit-target entries) each open both exit pairs. Guard: room 1 block 7 (7,0) left program 9 (Vizier). Gate: room 18 block 1 closed. Sword at room 15 block 1; flask type 1 at room 20 block 17 (both rooms directed-unreachable from start). 31 loose, 4 spike cells, 7 rubble, 16 torches, 0 press/2 upress/7 rubble plates; links 0 gate, 18 exit. Directed reachable rooms 11/24 (5,6,7,8,9,12,14,15,18,19,20,21,22 unreachable; reachable rooms 1,2,3,4,10,11,13,16,17,23,24).

Acceptance: EV-S18 crumble triggers the screen-above loose row columns 2–7 when entering room 23 or 16 and uses a valid RNG value; EV-S19 Jaffar cue and Vizier song-wait alert behavior match; EV-S20 Vizier defeat sets `exitopen`, opens both exit pairs via room 24 block 0 plate, stops the clock and completes to stage 14 without level-13 exit music on stair use; STAGE 13 timer final-chance rules in campaign REQ-CAM-007 work; reachable loose/spikes/plates/links/guards work; unreachable sword/flask/data rooms remain data and are staged-only evidence.

### REQ-FG-014 — Stage 14 (LEVEL14): gated path to the Princess's room and victory

Data: theme 1/5; start room 4 block 14 (4,1) facing right; entrance exit room 4 blocks 13/14; victory by entering room 5, not by stairs; data exit room 23 blocks 13/14 is directed-unreachable. Reachable rooms 6/24 by directed MAP (rooms 1–6 only). Critical path follows room 4→3→2→1→5: gate room 3 block 19 opened by start-room upress room 4 block 18; gate room 1 block 19 opened by room 2 block 19 (also room 1 block 18 links to room 5 block 19 and room 1 block 19); gate room 5 block 19 opened by room 1 block 18. Additional gates: room 1 block 19, room 3 block 19, room 5 block 19 raw 2; room 13 block 15 raw 188; room 18 block 9 raw 0 (see REQ-CAM-012). Guards: room 11 block 13 right program 1; room 15 block 10 right program 1; room 24 block 10 right program 3 (all directed-unreachable). Flasks raw BLUESPEC 32, 32, 160, 32, 32, 64 at rooms 8:b22, 12:b26, 13:b13, 13:b18, 18:b26, 20:b12 (raw-encoded, see REQ-CAM-012). 3 loose, 4 spike cells, 13 rubble, 34 torches, 2 press/7 upress/13 rubble plates; links 23 raise gate, 3 lower gate, no exit. EV-S21 victory triggers on entering room 5; level 14 clock is stopped and no stage announcement/time request is issued (`TOPCTRL.S:340-341,415-416,576-578`); handoff to ending/credits.

Acceptance: entry closes the room 4 entrance; the exact gate/plate path reaches room 5 and triggers EV-S21; timer stays frozen and no next stage/save is created; only approved anomaly policy (REQ-CAM-012) is used for raw gate/flask and guard-table data; unreachable rooms 7–24 remain data and are not required route evidence; retry/defeat rules obey time remaining; ending/credits handoff matches `cinematics.md`.

### REQ-FG-015 — Event inventory completeness and traceability

Every event ID in the unique event inventory SHALL map to at least one executed verification on the final candidate or to an explicitly labelled staged diagnostic for a directed-unreachable or otherwise unreachable data event. Global events EV-G01–G07 SHALL be verified in the integrated campaign flow; stage events EV-S01–S21 SHALL each have a dedicated executed scenario; interludes EV-I01–I06 SHALL be verified in sequence and skip paths. No event may be omitted because its stage has no dedicated implementation branch, and no event may be counted from source inspection alone. Each row shall record disk identity, input trace, observed state/frames and pass/fail; unresolved rows block stage/release acceptance.

Acceptance: the event matrix has one row per EV ID (34 rows) with evidence pointer or labelled staged reason; all 14 stage requirements map to their events; no duplicate or unassigned EV ID; gaps reported explicitly.

### REQ-FG-016 — Stage data fidelity and map preservation

All 24 rooms and all blueprint bytes of each `LEVEL1`–`LEVEL14` record SHALL remain represented in the built game data; the per-stage summary tables, counts, start/completion fields and link topology in this document shall match the built artifacts and reference records. Map links SHALL NOT be edited to make a room reachable, unreachable rooms SHALL NOT be deleted, and data-only exits/gates/flasks SHALL NOT be reclassified. Build validation shall report the stage table before acceptance; a stage whose layout/object counts differ from the reference without an approved owner decision fails.

Acceptance: machine-readable build manifest reproduces all 14 rows/counts; byte-identical reference hashes recorded; no unreachable room missing; no map edit; test/validation report links each table column to source/build output.

### REQ-FG-017 — Reproducible release candidate and disk identity

A release candidate SHALL be produced from a clean published checkout by the documented build command (`python -m tools.build` and required tool versions), with no manual disk edits, no local-only game commits and no unapproved asset. Repeating the build SHALL reproduce the same disk image hash (or an explicitly documented deterministic difference approved before release). The candidate identity (source revision, tool versions, asset manifest, `prince.fdd` SHA-256) SHALL be recorded once and used by every subsequent QA report; the tracked playable disk shall be refreshed from this verified build and the previous playable image preserved outside the release path the product contract.

Acceptance: clean rebuild yields identical identity; `prince.fdd` matches manifest; no hand-edited sectors; build log and hash attached; build uses only repository inputs and documented emulator/toolchain.

### REQ-FG-018 — Complete cold-boot campaign playthrough on the final image

On the exact final candidate, a complete uninterrupted playthrough SHALL boot normally through the boot ROM from the one floppy image, reach the Title screen, select New Game with real keys, play intro, and complete all 14 stages in order through every required completion trigger and the six interludes, ending in the victory ending and credits. The run SHALL NOT use debug keys, level selection, staged memory/state injection, emulator save-state shortcuts or manual disk edits. It SHALL record inputs, visible frames/captures, stage entry/completion outcomes, timer values at boundaries, health/sword state, interludes and ending; it shall exercise at least one defeat/retry separately or in a second documented run because failure resets are not allowed to be waived. All save/branch events may be validated in separate targeted runs where the full run cannot contain them simultaneously, but no required stage may be skipped.

Acceptance: one full cold-boot run reaches credits with no hang, crash, failed load or unintended stage skip; artifacts identify candidate hash; all 14 completion triggers and interludes observed; timer/health/sword observations match campaign rules; known limitations listed; owner/manual run recorded separately from automated evidence.

### REQ-FG-019 — Full per-stage, guard, hazard, pickup and branch regression matrix

For the final candidate, every stage requirement REQ-FG-001…014 and every event row shall have an executed regression outcome covering initial state, completion trigger, guards, potions, sword, gates, plates/links, loose panels, spikes, slicers, rubble, torches where visible, exits, failure/retry reset, timer/health carry and optional branches. Both directions/link directions and mirrored orientations SHALL be checked where applicable. Reachable rooms shall be checked by real room transitions; directed-unreachable rooms/data exits/raw-record anomalies shall be checked by labelled staged diagnostics that do not masquerade as route evidence. The matrix shall distinguish historical baseline evidence from results on the final hash; if the hash changes, affected rows are invalidated and rerun.

Acceptance: matrix covers 14 stages × required checks plus 34 events; every row pass or owner-approved exception with attached frame/state evidence; no known physics/animation/compositing defect in scope; no failing row hidden by average; retries/Time Up/Continue behavior included; report references command and tool versions.

### REQ-FG-020 — Campaign-wide timing, cadence and resource budget gate

For all 14 stages and hook events the release candidate SHALL record worst visible interval, input-to-visible response, load/transition pause and memory/EDD/FDD usage using the repository tools and `docs/agent-skills/vector-budget-check/SKILL.md` / `vector-emulator-repro/SKILL.md` methods. Results SHALL meet approved budgets and show no regression from the accepted baseline; any dropped phase/action, stage-specific timing exception or new stall requires explicit owner approval with measured side-by-side evidence. Loading/room pauses SHALL be reported separately from intra-room cadence; only verified EDD windows and measured compression/workspace trade-offs may be assumed; single-disk 64 KiB/256 KiB EDD constraints apply.

Acceptance: complete per-stage budget report attached to the final hash; max memory/EDD occupancy, disk size/read costs, worst intervals and latency are within approved limits or explicitly approved; no unverified upper EDD window; tests include real loaded art and effects; no regression in camera/room/door transitions.

### REQ-FG-021 — Release configuration matrix

The final candidate SHALL be exercised across the supported stock configurations: (a) stock Vector-06C with no AY — VI53 effects only, no music dependency; (b) AY present — optional music cues per `audio.md` without changing gameplay timing, pause/skip behavior or save flow; (c) English default and Russian selectable after `localization.md` — every screen, scene, prompt and status string readable and behavior-identical; (d) fresh New Game and Continue from valid save after `saves.md`, including cold boot; (e) pause/resume, restart, defeat, Time Up and victory with any supported sound setting. Physical hardware is not available in this phase; emulator-only acceptance shall be stated and known hardware limitations documented, with no claim of physical verification. No configuration may require extra disks, turbo CPU or unverified hardware.

Acceptance: configuration matrix rows executed and summarized; gameplay state/timer/cadence equivalent across audio/language/save configurations; missing AY gracefully leaves effects-only operation; Russian layout has no clipping/overlap; no level select/attract/extras appear; physical limitation explicit.

### REQ-FG-022 — Failure, recovery and save-integrity release matrix

On the final candidate, failure and recovery paths SHALL be exercised end-to-end: death/retry with positive time, zero-time Time Up, Level 13 final-chance flow, Level 14 death with positive/zero time, restart from gameplay/airborne/combat/completed states, pause/main-menu transitions, missing/valid/corrupt/truncated saves, cold-boot Continue, save-write failure/readback, timer zero-drift across save/load, and missing/wrong-disk style errors supported by the port. Every path shall reach a defined screen/state without hang, crash, state corruption, partial load or infinite loop; no save is written at defeat/Time Up/restart/final completion; failures leave the previous valid save and playable flow intact.

Acceptance: failure matrix executed on candidate; every path has observed exit screen/state and timer/health integrity evidence; errors visible and localized where required; recovery without data loss; no regression from `saves.md`/`interface.md`; known emulator limitations recorded honestly.

### REQ-FG-023 — Release documentation, controls and known limitations

The release package SHALL include updated English `README.md` and linked project documents that match the shipped build: exact boot/run method with `v6emul`/boot ROM, build command and prerequisites, single-disk/EDD configuration, actual keyboard controls for gameplay, menus, pause, restart, skip and language selection, campaign features and completed scope, pending/known limitations (including emulator-only hardware status), and evidence/issue locations. Documentation SHALL NOT advertise unimplemented modes (attract/demo, level select, extras, non-AY music), shall not include private machine paths or unpublished captures, and shall state that GitHub issues/status are authoritative. In-repository specs/roadmap/publication links and legacy migration notes shall remain navigable after publication.

Acceptance: documentation review against shipped controls/screens/states passes; all listed features are actually implemented and tested; unimplemented/out-of-scope items clearly listed; no stale caption/control text; release hash and evidence references accurate; English language requirement met.

### REQ-FG-024 — Owner acceptance and final release decision

The release gate SHALL require: complete automated regression and event matrix evidence on the exact candidate hash; full cold-boot playthrough; resource/timing report; configuration and failure matrices; no known physics, animation, compositing or progression defect remaining in scope; the owner's manual playthrough on the same candidate/build procedure in the emulator; and explicit owner approval. Owner rejection or a new active defect reopens the gate; any code/data change invalidates affected final evidence until rerun on the new hash. This gate is a decision, not an implementation bucket; planning documents alone never authorize publication.

Acceptance: a signed-off release record lists candidate hash, all gate evidence links, known limitations, owner manual observations and explicit approval decision; unresolved defects listed as blockers (not waived); final disk and docs match the approved candidate; no publication occurs before approval.

### REQ-FG-025 — Release build scope and debug/extra lockout

The shipped release build SHALL exclude player-facing extras not approved the product contract and shall exclude debug/cheat interfaces in production paths: no level selector, no stage-skip/teleport keys, no attract/demo playback, no difficulty/settings extras, no arbitrary room selection, and no test-only state mutation reachable through gameplay keys. Diagnostic tools and test hooks may remain in repository tooling or clearly separate non-release probe builds; release configuration flags shall disable development codes and present only the approved Title/campaign flow. Release build assets SHALL be the project's reproducible adapted assets, not copied reference disk art or private material.

Acceptance: source/build configuration audit shows no development code active in release; key sweep on candidate finds no extra shortcuts; no attract/demo path loads `LEVEL0`; asset manifest is reproducible and rights-safe; non-release diagnostic builds are labelled separately.

## Release QA flow (M9)

1. Freeze source; build candidate with `REQ-FG-017`; record identity and preserve previous disk.
2. Run automated budget, domain and per-stage/event matrices (`REQ-FG-018`–`REQ-FG-020`); any failure returns to a small issue and a new candidate hash.
3. Run configuration and failure matrices (`REQ-FG-021`, `REQ-FG-022`), including save/corruption paths once M6 exists, language switching once M7 exists and AY/no-AY once M8 exists.
4. Complete documentation and scope audit (`REQ-FG-023`, `REQ-FG-025`).
5. Give the owner the exact candidate, build/boot command, manual test script, expected observations and known limitations; record the owner's result separately.
6. Only explicit owner approval closes `REQ-FG-024`; no known physics/animation/compositing/progression defect may remain; unresolved defects block release.

## Gaps and open points

- **Per-stage facts are reference-data inventory, not runtime proof.** Every value above comes from `tools/level1.py` parsing `LEVEL1`–`LEVEL14` at the pinned commit; playability, edge collisions, scripted event timing, guard AI and visual frames still require emulator evidence on the candidate disk. Directed-reachable room counts do not prove collision-level traversability.
- **Unreachable data rooms are extensive.** Stages 5, 6, 8, 10, 13 and 14 (and Level 1) contain rooms/objects unreachable by directed MAP links, and several exit pairs/gates are data-only. They remain in validation and staged diagnostics, but cannot be counted as natural route acceptance; acceptance must not silently reconnect maps.
- **Level 14 raw data anomalies** (`REQ-CAM-012`): pre-shifted flask bytes, out-of-range gate state bytes and out-of-range guard strength/colour lookups need an owner decision and safe validation before Stage 14 can pass. The proposed default is to honor already-encoded values as intended initialized states and document a safe guard fallback, but no decision is recorded yet.
- **Persistence and later milestones:** save-write capability, corrupt-save recovery, language switching, AY music and credits text depend on M6/M7/M8/M5 and their own evidence; this document only defines handoff and release matrix requirements for them. No physical hardware is available; release claims are emulator-only with documented limitations.
