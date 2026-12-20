# M1-CBT01 — Level 1 world combat oracle

[Combat contract](../specifications/combat.md). This is an expected-result matrix, not a claim that the port passes CBT02–17. Use the world loop, not the drill. References below are in `01 POP Source/Source/` at Apple II revision `25243550b6e1d035d7b51b5d7e5114a83ebcb5c0`: A = AUTO.S, C = CTRL.S, S = SEQTABLE.S (sequence IDs in SEQDATA.S), M = MISC.S. Numbers in pose chains are character frames, not retraces. Compare visible phases, not numeric Vector sprite indices.

## Fixtures and clock

`tools.level1.load().rooms` decodes LEVEL1: room 3 block 17 (row 1), room 21 block 6 (row 0), both facing left, program 0. `world_guard_map` starts them at Vector X 188 and 164 respectively, 3 HP each. Use 2 → 3 from the left for the doorway case. For isolated cases start on the loaded room's supported floor, no entry link, both alive at 3 HP, guard alert, player standing without sword or standing with the room 15 sword. For exchanges start both ready, facing each other. Repeat with player left of guard facing right (forward Right) and right of guard facing left (forward Left); back is the opposite key. Mirror support and obstacles too. Change initial placement only before playback.

Sample input against the previous pose; test contact against the upcoming pose. Use facing-relative `getopdist` (d), not pixel separation or blade overlap. Apply each edge at the named update, release next update unless testing hold. Unless a row says otherwise HP is unchanged, and the next ordinary decision is at ready R = 158 → 170 → 171 (hold). Compare both actors and blades, cleared old pixels and HP together. Missing evidence is not a pass.

## Player and shared transitions

| Condition and input | Expected event, interrupt and next state | Evidence |
|---|---|---|
| No possession, approach or flee; try Shift/Ctrl | Exploration remains available; no draw, attack or parry. Pickup consumes its press. A defenseless hit kills. | C 1031–1098; M 380–444 |
| Standing with sword, alert ≥2, d = −10…89 | Draw 207–210 → R; at −6…−1 turn first. Outside range or without alert no automatic draw. Guard draws directly to R. Do not start a standing draw mid-flight. | C 1053–1098,1607–1625; S 214–236 |
| Ready, no input; opponent passes behind | Hold R; overlap −4…−1 does not turn. Farther behind, turn, retreat, R. On lost alert (except loose support) or forward d ≥90, player waits for 171 then resheathes. | C 757–804; S 421–426 |
| R, forward / back | Player 164→165 / 160→157, then R; guard advance adds 163 first. No second step from mid-step. Check support at wall and lip: forward bump backs out, rear bump 160→157; armed landing returns to R. | C 990–1024,223–228; S 281–313,381–407 |
| Fresh Shift at R, 157 or 165 | Player 151→152→153→154→155→156→157→R. Guard prepends 168. No held repeat; release and press again at eligibility. From 150 or 161 use 162→152 instead. | C 809–833,958–988; S 318–356 |
| Ctrl at R, 168 or 165 | Against 168 wait; versus 151/152/162 start 169→150; versus 153 skip the first pose. Otherwise a wasted block (also d ≥32), not immunity. Test one update early and late. | C 896–955; S 361–367 |
| Incoming 153 or 154, defender 150/161, d = 0…28 | Block before damage. Defender 161: fresh Shift counters, otherwise retreat. Attacker 167→155 and recovery, or Ctrl from 167 gives 159→160→150. At 29 no block. | A 951–979; C 810–816,909–910,945–950; S 343–376 |
| Unblocked extension, same story, attacker en garde | Only 154 can wound. Against ready test 11/12/28/29; against off guard 7/8/28/29: miss/hit/hit/miss. Re-evaluate after retreat; wrong story, stairs 219–228 or absent player exclude contact. | A 74–95,904–1004 |
| Hits coincide or differ by one update | Test guard then player, mark victims, resolve together: player wins exact tie. Earlier wound interrupts the victim's pending attack. No repeated loss on recovery or dead target. | A 922–929,1009–1039; M 380–444 |
| Armed victim survives / dies; defenseless victim | Lose one HP if en garde, otherwise all. Survivor 172→173→174→156→157→R. At zero, 179→180→181→182→183→185 held; space behind and edge distance ≥4 selects fight fall instead. No attack from death. | M 380–444; S 241–251,1393–1411 |
| Fresh Down at R | Lower guard, retain sword, 234→236→238→240→134→stand. Holding Down is not another draw. While off guard require button to redraw in danger; leaving danger clears off-guard on the standing check. Ctrl+Down restarts instead. | C 835–869,1053–1098; S 1286–1292; combat contract CBT13–15 |

After a successful block resolve the counter decision first. Otherwise try fresh strike, Down, Ctrl (reference Up), forward, back in that order; non-controllable action ≥2 locks ordinary fight commands. The Vector `world_duel_input` tests Down and block before attack: do not infer reference priority from that dispatch.

## Guard decisions (A 99–124, 455–629, 695–820, 1022–1024)

- Alert 0: follow a dropped opponent or leave guard stance; 1: wait across separation; 2: engage. A rear approach needs an alert to turn unless already overlapping. Wait during stunned recovery 102–117 with action 5 at forward d ≥12.
- En garde below 12: advance if opposed, retreat if facing alike. At 12–34 against a defenseless target, strike below 29, otherwise advance, unless refractory. Against ready, consider defense first, then strike at 12–28 unless refractory or opponent 169/151; at 29–34 consider advance.
- Program 0 compares random byte **below** 75 to strike, 255 to advance (ignores patience), 0 to block, impaired block or restrike. Test 74/75 and 254/255. A failed choice can wait. After a guard wound set refractory timer 20. A blocked guard strike sets impaired timer 4. `MaybeBlock` examines 152/153/162, but even roll 0 cannot pass this profile. Guard parry and its counter are not positive Level 1 cases; player parry and counter are. Do not import a harder profile to make CBT08 pass.
- At forward d ≥35 wait if refractory; against an approaching run (7–14) strike below 40, jump (34–43) below 50, else wait. Otherwise advance on two solid cells, retreat at a gap. Apply the same pose eligibility as the player, not a periodic guaranteed attack.

## Disk comparison

At `d0bd487`, `python -m tools.build`, then `xvfb-run -a python -m tools.profile_world > build/world.json` (inspect `guard`) and `xvfb-run -a python -m tests.test_world_hazards`. v6emul 1.1.0.r0.g5db448a; SHA-256 disk `c69fc995915271298f0e6fc14dc3f610fd386e114b9f73f06b6902b45c73d33e`, boots.bin `cb5a7173f4a6abbd34721eba42b13914e653720daa89f370201716983ca97d6c`.

Stock FDD, staged room 3 row 1 X=174, no sword. Right down at retrace 0, up 12; Ctrl+Down 75–78. State changes at 4, HP 3→0 at 9: consistent with the defenseless branch, not proof of an exact Apple contact distance. Before restart the longest completed visible change interval is 5 retraces (e.g. 14→19); the first pixel difference against neutral is at 9, not necessarily a voluntary movement. The stationary death tail is not another moving pose. The only observed load starts at 78 and ends at 120 during restart; the whole trace's 9-retrace interval at 144 is outside combat. No active fight load. The doorway hazard check separately stages proximity after entry; neither run certifies uninterrupted traversal, armed exchanges or mirrored play.
