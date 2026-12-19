# Story Scenes, Ending and Credits

## Problem Statement

The current port has no introductory scene, no interludes between levels, no ending sequence and no credits; it starts inside Level 1 and shows only a build-time `LEVEL 1 COMPLETE` banner. The approved campaign requires a skippable, noninteractive intro, interludes, ending and credits that preserve the Apple II story beats without interfering with gameplay, global timer, save boundaries or optional audio hardware.

## Solution

Add a data-driven cinematic player on the Vector-06C that renders animated scenes and text cards from a scene script, advances frames on measured timing, ignores gameplay controls, exposes a visible skip prompt, handles transitions/palette restoration safely, and stops the global timer. Author the intro, level interludes, victory ending and credits from the Apple II reference, adapted to the Vector's 256×256 four-color display and memory/disk budget. Scenes work silently on stock hardware; optional AY music cues are hooked later (`audio.md`), and all text strings are localizable (`localization.md`).

## Requirements

### REQ-CN-001 — Scene set and lifecycle

The game SHALL provide these cinematic sequences:

1. **Intro**: played on New Game before the first playable level; includes title/publisher/author splash, main title, prologue, the Princess/Vizier hourglass scene and second prologue in the reference order (`MASTER.S`: `PubCredit`, `AuthorCredit`, `TitleScreen`, `Prolog1`, `PrincessScene`, `Prolog2`, `SilentTitle`).
2. **Interludes**: story scenes between campaign levels at the reference boundaries where Apple II `LoadNextLevel` plays princess cuts before levels 2, 4, 6, 8, 9 and 12 (`TOPCTRL.S`: `cut1`, `cut2`, `cut3`, `cut8`, `cut4`, `cut5`), subject to the final campaign level numbering in the campaign specification.
3. **Victory ending**: played after completing the final level; adapts the Apple II victory cut and epilogue (`PlayCut7`, `EPILOG`: Princess and Prince rejoin, mouse, happy ending) to Vector art and text.
4. **Credits**: publisher/author/title attribution and ending credits, displayed as timed text pages/roll after the ending and reachable from the title attribution flow.

Each sequence SHALL be a scripted sequence of scene frames/waits/text cards with stable scene identifiers and cue hooks. No gameplay interaction occurs inside a sequence.

### REQ-CN-002 — Noninteractive isolation from gameplay

During a cinematic the game SHALL ignore gameplay inputs (arrows, Shift, Ctrl, Down, restart combos and any bound gameplay action). Gameplay simulation, physics, hazards, guards, combat, room timers, global timer and health SHALL remain stopped or unchanged; no room/object state SHALL be mutated. Only skip/advance input defined in REQ-CN-003 is accepted.

Any key held when the cinematic begins SHALL be released and pressed again before it can skip or advance. When the cinematic exits to Gameplay, Gameplay SHALL start with fresh input edges and the level's initial state (after any interlude/transition setup). No pause menu SHALL open from a cinematic.

### REQ-CN-003 — Skip behavior

Every cinematic SHALL display a localized skip hint and accept one fresh Confirm/skip press at any visible frame after the scene starts. Skipping SHALL abandon the remaining sequence cleanly and go directly to that sequence's defined exit:

- Intro skip → start of Level 1 gameplay.
- Interlude skip → start of the next level gameplay.
- Ending skip → Credits (or the defined post-ending destination).
- Credits skip → Title screen.

Skipping SHALL stop active scene audio/music cues immediately, complete any palette/VRAM restoration, discard held input, and not charge timer time. A second skip press while transitioning SHALL not double-trigger or skip a gameplay level. Full sequences SHALL auto-advance through every scene without requiring input, and waits/animations SHALL remain responsive to the skip check (no unskippable blocking loop).

### REQ-CN-004 — Timing, frame cadence and safe palette transitions

Scene animations and text pages SHALL advance on deterministic measured timing derived from the Apple II reference beats and adapted where needed to Vector rendering costs. Maintained holds SHALL have defined durations; the cinematic player SHALL poll/accept skip during any hold. Frame pacing and transition costs SHALL be measured (visible frames, worst interval); scene load/pause durations are reported separately from gameplay cadence.

Palette and screen changes SHALL use a beam-safe method verified with visible frames, with no resting half-palette or partially drawn frame. The gameplay palette, room image and status strip SHALL be restored before the first resumed gameplay pose. Scene transitions SHALL be clean at every tested skip point, not only at natural ends.

### REQ-CN-005 — Data-driven scene scripts and resource limits

Scenes SHALL be defined as data/scripts containing frame/art references, order, durations, text string IDs, palette selection and cue IDs, executed by one shared cinematic player rather than per-scene hardcoded code paths or room-specific fixes. The build SHALL validate script references and reject missing assets/strings/cues.

Cinematic code and data SHALL fit the audited memory/disk budget: stock 64 KiB RAM, one 256 KiB EDD (only windows proven available in #16), one floppy, no mandatory extra hardware and no second disk without explicit approval. Scene assets SHALL be loaded only at natural pauses (boot/title, level boundary, after victory, or before gameplay resumes), never during active controlled actions; LZU5 or build-time precomputation may be evaluated if space requires it. No unverified EDD window or unmeasured overlay is assumed.

### REQ-CN-006 — Narrative text and localization readiness

All narration, dialogue, prompts, skip hints, credit labels and captions SHALL come from stable string IDs rendered by the shared text renderer, not baked into scene art. Title/company logos and proper names may remain artwork where appropriate, but their readable text must be reproducible/localizable per `localization.md`. Text SHALL fit the 256×256 safe area with word wrapping and no clipping or overlap in English and, once M7 lands, Russian. Cinematic text SHALL NOT alter gameplay behavior when the language changes.

### REQ-CN-007 — Intro sequence behavior

New Game from the Title screen SHALL run the intro sequence before placing the player in Level 1. The intro SHALL preserve the Apple II story beats and order: attribution/title splash, title, prologue part 1, Princess's room with the Vizier and hourglass, prologue part 2, then transition to Level 1. The global timer SHALL NOT tick before the first gameplay pose of Level 1. The intro SHALL be fully skippable per REQ-CN-003 and SHALL run on every New Game, but SHALL NOT replay on Continue from a save (`saves.md`) or when returning to Title without starting a new game. Credits/attribution wording is content needing owner approval (see Gaps).

### REQ-CN-008 — Level interludes

The interlude before each designated campaign level SHALL play once when progression first enters that level from the previous level. Each interlude SHALL adapt the corresponding Apple II princess cut (hourglass state, Princess scenes, mouse, etc.) with Vector art and text, SHALL be skippable to the start of the next level, SHALL keep the global timer and health frozen, and SHALL NOT write a save in the middle of a scene. The boundary save (`saves.md`) represents the next level start; Continue resumes at the saved level start without replaying the intro or an already-completed pre-level interlude. Restarting a level SHALL NOT replay its preceding interlude.

### REQ-CN-009 — Victory ending sequence

Completing the final level SHALL stop the global timer and, after the Level Complete screen (`interface.md`), play the victory ending sequence adapted from the Apple II happy ending/epilogue. The ending SHALL be noninteractive and skippable to Credits, SHALL preserve story beats and text in the port's visual style, and SHALL NOT allow gameplay input or level selection. On exit from the ending/credits, the game SHALL return to the Title screen in a clean state. Whether a tragic scene is shown on Time Up or game over is governed by the campaign/interface flow and is not required by this specification.

### REQ-CN-010 — Credits and attribution

Title and ending credits SHALL show the required attribution for the original game creators and the port's contributors, in text approved by the owner, with readable timing/pages and a skip route back to Title. Credits SHALL be skippable, SHALL NOT tick the timer or mutate game state, and SHALL use localized labels with proper names preserved. Music for credits is optional and depends on AY (`audio.md`); credits SHALL display correctly in silence.

### REQ-CN-011 — Audio cue hooks without mandatory audio

Each scene SHALL be able to declare a music cue ID (for optional AY playback in `audio.md`) and optional VI53 effect cues, but SHALL play correctly and finish/skip cleanly when no audio hardware beyond stock VI53 is present. No music SHALL be synthesized or approximated on the VI53; with no AY the cinematic runs silently except any allowed VI53 effect cues. Skipping or leaving a scene SHALL stop its current cue cleanly with no stuck notes; audio cost SHALL not extend scene pauses or break skip responsiveness.

### REQ-CN-012 — Integration with Title, Continue, saves and localization

The Title screen flow (`interface.md`) SHALL invoke the intro only on New Game. Continue from a valid save SHALL bypass the intro and interludes up to the saved level and enter that level at its start. The between-level save boundary is defined in `saves.md`; cinematics SHALL not corrupt or overwrite save state. All cinematic text and skip hints SHALL switch with the selected language (`localization.md`) without re-authoring scenes, and Russian lines SHALL fit the same scene/text-card layout.

## Testing Decisions

- **Emulator seam**: built `prince.fdd` in `v6emul`, real keys; stage only initial campaign/level state where needed; capture visible frames at each scene beat and after transitions.
- **Intro**: New Game from Title runs the complete sequence in order and reaches Level 1 with the timer starting only on gameplay; skip with a fresh press reaches Level 1 immediately; held gameplay key at start cannot skip; repeat skip during transition does not skip Level 1; Continue does not replay intro.
- **Input/timer isolation**: during intro/interlude/ending/credits, send movement/action/combat/`Ctrl+Down` keys and confirm no gameplay state, timer decrement, health, room or save change; only skip works.
- **Interludes**: traverse campaign boundaries (using staged valid level transitions where full play is too long, plus a full-run check in integration) and verify the correct scene plays once, skips to the next level, and does not replay on Restart or Continue.
- **Ending/credits**: complete the final level, verify timer stopped, ending plays, skip goes to Credits, credits skip/end returns to Title, clean palette/screen/HUD restore on the next New Game.
- **Skip coverage and timing**: test skip at the first visible frame, middle holds, animations and transitions; record worst interval and scene-load pause; compare no-skip and skip paths for clean VRAM/palette.
- **Disk/memory budget**: verify scene loads occur only at natural pauses (FDD trace or disk-removal checks after load), run the repository budget check with memory/EDD/FDD/cycle report, and confirm all render/transition tests pass within the executable limit and verified EDD windows.
- **Localization**: after M7, capture every scene/text card in English and Russian and verify no clipping/wrapping defects and identical skip/control behavior.
- **Owner review**: narrative adaptation, art direction, text and credits require owner approval in the emulator; no physical hardware is available in this phase.

## Out of Scope

- Gameplay, room, camera or collision changes.
- Implementing AY music or VI53 sound engine (`audio.md`); only cue IDs/hook points are defined here.
- Russian translations and runtime language menu (`localization.md`).
- Save format/storage (`saves.md`) and Title/Pause/Defeat screens (`interface.md`).
- Player-facing extras, level select, attract/demo mode, animated intro on boot without New Game, or narration voice acting.
- Exact final credits legal text or use of external copyrighted artwork/music beyond what the owner approves.

## Gaps and Open Points

- Scene artwork and exact script/timing adapted from the Apple II source (or DOS/Vector art) are not designed or generated; this is a text specification only. The owner must approve the visual adaptation and scene script durations.
- Exact credits attribution text and contributor list are not yet supplied/approved by the owner.
- Mapping of Apple II princess cuts to the final campaign levels depends on the campaign specification (M3/M4); the reference plays cuts before levels 2, 4, 6, 8, 9 and 12 in the 14-level Apple II game.
- Whether a tragic/defeat scene plays on Time Up or game over, and where it hands off (Title vs. Defeat screen), is not decided; this specification keeps Time Up/Defeat in `interface.md` and requires only the victory ending in M5.
- Available memory/disk/EDD space for scene art, text cards and scripts is constrained by the pending layout audit (#16) and the ~2–2.6 KiB current free RAM in earlier builds; any FDD overlay or compression (LZU5) needs measurement and owner approval if it affects the single-disk constraint.
- `v6emul` AY/audio verification and optional music cue integration are unresolved until `audio.md` audits; scenes must pass silent acceptance first.
- Localized text fitting/translation is unresolved until `localization.md`; English layout is not automatically guaranteed to hold Russian lines.
- Physical hardware verification is unavailable now; emulator-only with owner manual disk checks.
