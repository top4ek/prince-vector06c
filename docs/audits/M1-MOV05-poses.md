# MOV05 — Level 1 movement on the playable disk

[Issue 83](https://github.com/top4ek/prince-vector06c/issues/83) · [ANIM-01](../specifications/animation.md#anim-01-reference-sequences-and-visible-phases). **Inventory complete, motion not accepted.** Findings [332–346](https://github.com/top4ek/prince-vector06c/issues?q=is%3Aissue+MOV05) block the final image review (#12). Some are reachability or timing questions, not confirmed visible defects. No phase omission is approved here.

## Reading the comparison

Port `42714b4`, Apple II `25243550b6e1d035d7b51b5d7e5114a83ebcb5c0`, `01 POP Source/Source/`. First column is `SEQDATA.S` entry, then `SEQTABLE.S` label (or alias); numbers in the second column index the **main** `FRAMEDEF.S` table, not image numbers. Ranges include both ends. X/Y are signed source changes, before reflection. `p` means `build/scene.inc` slot, left/right starts respectively. Test names abbreviate `tests.test_world_…`; a scenario only establishes the observations it checks, not pixel parity for a whole row.

[Build](../../tools/build.py) `phases` accumulates chx/chy up to goto. For locomotion the build differences successive rounded X positions (24/14), keeps jump Y, and rebases standing turns to the planted foot. `actor` adds each pose's scaled Fdx with facing and Fcheck parity, Fdy and band offset; collapse uses baseline 158 instead of 161. Thus even unmoving anchors can have different drawings (1–4 Fdx 1,1,3,4). The action bank instead uses `_world_actor_actions` and separate offset tables; [motion](../../src/world_motion.inc) selects cursors and [objects](../../src/world_objects.inc) selects action frames. A table match below means order/data, **not** a claim that every raster was observed.

| Entry / source | Reference order and changes | Disk mapping, scenario or open finding |
|---|---|---|
| 2 stand; 1 startrun; 84 running | 15 holds; 1–6 then 7–14 loop. First three X changes zero, then +8,+3,+3; cycle +5,+1,+2,+4,+5,+2,+3,+4 | p0/1, p24/38, cycle p30/44; cold right sample below, `turn`, `jump_landing` |
| 13 runstop | 53–56,49–52 → 15; X +2,+7,+2,−2 | brake p110/118, not bump; `jump_landing` release |
| 5 turn; 43 turnrun | flip +6,45–52 → 15; continued turn can branch −1 to 1 (`CTRL.S:1338`) | p152/160; `turn` checks reversal, `world_advance_turn` finishes before idle; #333 |
| 6 runturn | 53–65, final −14, flip → 13,14 then 7 | reverse p126/139 → p36/50; `turn` is not proof of the running branch; exercise held reversal in `test_world_interrupts` |
| 3 standjump | 16–33; −6/+6 Y at 24/25, then stance | p74/92; `reg07_stand` in [REG07](M1-REG07-trajectories.md) |
| 4 runjump | 34–44; Y changes −3,−9,−2,+11,+3 after 39–43; → 7 | p52/63 → cycle if held; `motion`, `jump_landing` |
| 14 jumpup; 28 highjump; 11 hangdrop | 67–78, 79 once under ceiling or ×5 (Y −4,−2,0,+2,+4), then 81–85,+3 → 15 | vertical p168/190 has 22 slots, high only; ceiling skipped #335. Release dispatch separately #337 |
| 8 jumphangMed; 24 jumphangLong; 16 jumpbackhang; 15 fallhang | 67–80, final reach X 0 / +1,+2,+1 / −1,−2,−1,−1 respectively; falling catch 80 → 91 | `world_apply_air_pose` tests 79 (Fdx/Fdy 2/−10), enters ledge directly; `ledge` tests attachment not approach #336 |
| 9 hang; 25 hangstraight | 91 then `hang1` (90 down to 87×3, swing through 99, damp to 92 → hangdrop); straight 92,93×2,92×2,91 loop | `world_ledge_left/right` 62505/62136 only 91 (2/−10); `ledge` both sides #336 |
| 68 climbdown | 148,145–141 descending, −5,+63/down,140,138,136,91 → hang1 | `world_advance_climbdown` strides −3,−1,−2 in climb bank; row increments 141→140. `motion`, `test_world_edges`; missing swing #336 |
| 10 climbup | 135–140, +5,−63/up,141–149,118,119,+1 → 15 | 62510/62141; 140 Fdx/Fdy 7/−41, 141 2/17. Art changes from −17 to −82 Y at 141, logical row in `world_climb_done` #338; `ledge` checks destination |
| 73 climbfail; 23 hangfall | 135,136,137×2,138×4,137,136,135,−7 → 11; high release 81×3 with Y +6,+9,+12 then X +2 → 12 | no failure clip; `world_ledge_drop` probes support then idle or fall; `ledge` #337 |
| 29–32 step1–4 | 121,132; 121–122,132; 121–123,131–132 for 3/4 with final +1/+2 | all distances use step8 p2/13 with `world_careful_dx` #332 |
| 33–36 step5–8 | 121–124,129–132 for 5–7; 8 uses 121–125,127–132 (+1,+1,+3,+4,−1) | same p2/13; only 36 exact script; `careful` #332 |
| 37–42 step9–14 | 9/10: 121–126,128–132 (first X 0/+1); 11–14: 121–132, extra 0–3 before 127 | same p2/13 including fresh step-off, not fullstep #332 |
| 44 testfoot | 121–126,86,116–119; +1,+2,+4,+3,−4,−4,−2 net zero | p212/223; `careful` and left capture below |
| 50 stoop; 79 crawl; 49 standup | +1,107,+2,108,109 loop; 110–112,108,109 loop; 110–119 → 15 | crouch 62336/61967 indices 0–2 and 3–7, standup 62360/61991; generated X tables; `motion`, `recovery` |
| 26 rdiveroll; 27 sdiveroll | running 107,108,109×2 then 109 loop with +2 advances; standing label falls through to crawl | no distinct running bank; `CTRL.S:1360` vs Down, standing caller unresolved #334 |
| 7 stepfall; 19 stepfall2; 104 patchfall | +1,+3 then 102–105; 19 extra X +1; 104 −1,−3 → fall1 (`CTRL.S:447`, not later-only) | `world_fall_left/right` 62480/62111, 102–106 interpolated per story, `motion` #339 |
| 18 jumpfall; 21 rjumpfall; 12 freefall | 102–105 then 106 loop; after first +1, X +2,+1,+2 vs +3,+2,+3; setfall 2/15 vs 3/15 | same five slots, not separate trajectories; `reg07_stand/run` #339 |
| 45 bumpfall; 47 bump; 46 hardbump | air 102–105 → 106 with 0/15; soft −4,50–52; strong 102 at −1,−4 then 107–109 → 110–119 | air backs off and cancels drift #339; soft 62390/62021, hard 62399/62030, X table but first Y discarded #344. `turn`, `motion` |
| 17 softland | 107,108,109 loop (+1,+2) | `world_fall_landed_idle` instead; left sample #340 |
| 20 medland; 52 crush | +3,−2 to 108,109×29,110×3,111–119 → 15; crush jumps to medland | recovery counter renders 109 only then clears or stays crouched; `recovery` #341, panel trigger #104 |
| 22 hardland; 53 deadfall; 71 dropdead; 85 stabkill | hard +3,−2 to 185 hold; deadfall 185 loop; stabkill → 179–183,+1/−4,185 hold | `world_kill_prince` shared dead bank 62258/61889 (179–183,185), 185 Fdx/Fdy 4/7; `motion` proves lethality only #342 |
| 51 impale | +4 to 177 hold (0,+3) | same death bank, not 177; `motion` #78 |
| 70 climbstairs | left −5,−1; 217–221 once, 222–228 twice each, 13 blank ticks then nextlevel | p234–266, 33 slots including extra zero from disabled goto; `exit` both halves, verify last interval #345 |
| 78 drinkpotion | +4,191–204,205×3/effect/205×2,201,198,−4 | 191,193,195,197,200,203,205×5,201,198 #343 |
| 91 pickupsword; 92 resheathe; 93 fastsheathe | 229×6,230–232 → −5,233–240,133×2,134×3,48–52; fast 234,236,238,240,134 | pickup 107–109,229×2,230–234,239,240,133,134 #93; separate return #346 |

## Scope check

`tools.level1.load()` finds guard records only at room:block 3:17 and 21:6. The 720 foreground bytes masked with 31 yield {0,1,2,3,4,6,10,11,14,15,16,17,19,20,21,22}; no `BGDATA.S` slicer 18 for 54/178. No Princess, Vizier or Mouse slot: 94–103 and 105–114 stay with #136 per ANIM-13, **not** 104. No named live caller found for 48 superhijump (extended 79), 72 stepback (−5 → stand), or unnumbered `landrun` (107–115 → 4); these are source questions, not alternate passes for 28, 44 or 4. 53 is retained conservatively. Combat-only 55–67,69,74–77,80–83,86–90 belong to #112, including fightfall variants 81–83 (102–105 → 106 with combat drift); draw 55 uses 207–210,158,170 → 171, hurt 74 uses 172–174,156,157. This audit covers their shared fall/death and return boundaries, not exchange timing or enemy AI.

## Visible samples and reproduction

Default disk SHA-256 `23576eb6f3f6a798ce2d75e681f1825ac5d468912ac4471f9e5dde46ca93b37a`, resident 13,634/15,484 bytes. v6emul `1.1.0.r0.g5db448a`, boots.bin `cb5a7173f4a6abbd34721eba42b13914e653720daa89f370201716983ca97d6c`. Frame numbers are retraces; hashes below are prefixes of **frame** SHA-256. No capture files required in the repository.

- Room 1 staged upper row, left x85, Shift 160 + Left 37 [0,110), [120,132). Follow the upper actor, not the stationary staging remnant. Probe 7 `1e7d1c`, extension 26 `ea5186`, withdrawal 35 `cbb344`, original raster 58 `c511f1`. Second step 145 `45e7ad`, falling 178 `9f374b` x69, low landing 196 `44d17b` x63, upright 200 `8cc6d3` row 1, three lives. Changed rasters 4–5 retraces apart within each burst; 58–127 includes deliberate waiting. Series `af3a09165945`.
- Cold room 1 row 1, Right 39 [0,160). Distinct starts 6 `3a22d6`, 10 `dd0eba`, 15 `594fb4` all x60; at 19 x74, 33 `af65dd` x93 and 47 `8f64da` x105 running before fall. Maximum changed interval 5 through 47. Series `8a7e6d26896a`. Anchors are (placement_dx + 159) modulo 256, not foot coordinates. These are complementary samples, not a mirrored equivalence test.

```sh
mkdir -p build && touch build/shift.inc
python -m tools.build > build/world.log
python -m tools.resource_bounds build/world.log
for i in reg07_step cold_start_right; do
  xvfb-run -a python -m tools.replay --scenario tests/scenarios/$i.json --output build/$i.json --artifacts build/$i || exit 1
done
for t in turn motion ledge recovery careful jump_landing exit; do
  xvfb-run -a python -m tests.test_world_$t || exit 1
done
```

All seven modules passed. Other named tests and REG07 routes are reproduction pointers, not additional runs. No continuous playthrough, physical hardware, exhaustive input-window sweep or claim that a changed full-screen hash uniquely identifies a pose.
