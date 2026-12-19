# Product contract — Vector-06C

This is a target, not a feature announcement. `README.md` describes the shipped build; GitHub Issues owns work and status. Use the requirements and evidence rules below, not issue ordering or historical progress notes, to assess a candidate.

## Product boundary

**GEN01 — Reference.** Use the supplied Apple II source at `25243550b6e1d035d7b51b5d7e5114a83ebcb5c0` for play, input eligibility, timings, room links and events. Use DOS as visual direction only. Keep the port's editable artwork and Vector projection. Resolve differences against observed behavior, not incidental implementation instructions. Fix clear original defects; record ambiguous cases with competing observations for owner decision. Never alter a map or add a room-specific physics exception to make a test pass.

**GEN02 — Platform.** Stock CPU, 64 KiB main RAM, one 256 KiB EDD, floppy, VI53, optional AY. No turbo or extra memory prerequisite. Use v6emul for verification and provide a hand-playable disk. Do not claim physical compatibility from emulator tests. Prefer one disk; first compare individually usable packed groups including LZU5. A second disk needs a new decision. No disk reads during interactive action; freeze gameplay and campaign clock during loading overhead.

**GEN03 — Non-negotiable quality.** Correct contacts and response, uniform motion, complete applicable actions and transitions, and correct compositing are all mandatory. Optimize code/drawing first, then placement, preprocessing, secondary decoration and only then timing. A visually redundant intermediate may be omitted only after an explicit owner decision with measured alternatives and side-by-side frames. Never remove an action, physical event or transition. Separate room blackouts from intra-room cadence. A better average does not excuse a new stall. Review the worst case and input latency for the same replay.

**GEN04 — First gate.** Audit first. No campaign expansion, replacement UI, effects or music before the owner accepts Level 1. Require all 24 rooms, both directions of every bidirectional link, every reachable Level 1 action and interruption, complete encounters, object state on return, death/restart, cold boot to exit, reviewed real frames and zero known in-scope physics, animation or compositing defects on one disk. Staging is diagnostic, not a substitute for the route. Later-only actions have explicit later work. An unresolved defect is a failure, not a waiver through a closed issue.

**GEN05 — Progression.** After Gate 1 add interface and VI53 effects. Share rules across all levels; distinguish data records, playable stages and interludes. Accept stages in play order while preparing independent work in parallel. Cover all events, optional areas, countdown, failure and ending. Noninteractive scenes can be skipped without changing play state. Preserve each visual theme; test palette-only differences before allocating duplicate graphics. No new training mode, public level selector or difficulty settings in this scope.

**GEN06 — Late features.** Persistence only after a working end-to-end campaign and scenes. English by default, Russian switchable late. Music is the final feature, exclusively with AY. Without AY play VI53 effects only. A silent music channel must never be treated as a missing game dependency. Final release repeats gameplay acceptance in both configurations and both languages.

**GEN07 — Evidence.** Each behavior change starts from an observation on the named base. Record revision, disk hash, emulator and boot ROM identity, initial room and actual loaded art, input edges/durations in retraces, expected and observed frames/events, command, worst timing, budget delta, negative and mirrored cases, and remaining gaps. Only stage initial state. Mark unexercised rows unverified. Keep private captures out of issues; publish reproducible commands and approved evidence, never personal paths. An active defect blocks its gate even if an earlier build passed. A changed disk invalidates final integrated evidence until rechecked.

**GEN08 — Source and delivery.** The build must reproduce art edits from source without manual disk changes. Update tracked `prince.fdd` from the verified build in every game-affecting PR. Preserve the last playable disk while evaluating replacements in isolation. Record input mapping changes alongside the change, not ahead of the shipped controls. Keep layout changes separate from documentation PRs.

## Reading order and precedence

Read `roadmap.md`, then `architecture.md` and the domain specifications for the affected behavior. `acceptance/level-1.md`, `acceptance/performance.md` and `acceptance/full-game.md` define evidence. `specifications/` owns controls, physics, animation, rendering, environment, combat, memory, storage, campaign, interface, cinematics, audio, saves and localization. Requirements use file-qualified IDs. The product contract overrides older scope exclusions and any incidental suggestion of non-AY music. Domain rules refine, never weaken, the contract. Acceptance criteria are cumulative.

## Document index

- [Delivery roadmap](roadmap.md)
- [Prince of Persia for Vector-06C — architecture](architecture.md)
- [Physics and contact specification](specifications/physics.md)
- [Player controls specification](specifications/controls.md)
- [Animation and pose specification](specifications/animation.md)
- [Rendering and composition specification](specifications/rendering.md)
- [Level 1 environment specification](specifications/environment.md)
- [Combat — Level 1 acceptance contract](specifications/combat.md)
- [Prince of Persia for Vector-06C — memory and EDD layout](specifications/memory.md)
- [Prince of Persia for Vector-06C — storage and disk layout](specifications/storage.md)
- [Prince of Persia for Vector-06C — timing, budgets and diagnostics](acceptance/performance.md)
- [Campaign Foundation — Shared Progression Across All Stages](specifications/campaign.md)
- [Full Campaign — Per-Stage Acceptance, Event Inventory and Release QA](acceptance/full-game.md)
- [Player Interface and Presentation Screens](specifications/interface.md)
- [Sound Effects and Optional AY Music](specifications/audio.md)
- [Story Scenes, Ending and Credits](specifications/cinematics.md)
- [Localization and Runtime Language Switching](specifications/localization.md)
- [Persistent Progress and Between-Level Saves](specifications/saves.md)
- [Level 1 acceptance — Gate 1](acceptance/level-1.md)
- [Legacy requirements crosswalk](level1-fidelity.md)
