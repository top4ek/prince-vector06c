# Sound Effects and Optional AY Music

## Problem Statement

The current port has no audio implementation: no VI53 effect player, no optional AY detection, and no music cue handling exist in `src/` or `tools/`. A full game without sound effects loses immediate feedback for footsteps, plates, gates, sword clashes, damage, deaths and discoveries. The Vector-06C includes a VI53 timer chip suitable for primitive effects; an optional AY-compatible sound card, when present, can host music. Audio must never delay input, disturb physics/pose timing, require extra hardware, or read the floppy during controlled actions.

## Solution

1. **After Gate 1**: implement nonblocking primitive sound effects on the stock VI53, driven from the existing timing structure/main loop or a bounded interrupt, with a small deterministic event queue and priority rules. Map the Apple II sound events to gameplay triggers while adapting pitches/durations to VI53 within measured budgets.
2. **After all levels are playable (M8, last step)**: audit the available Apple II music cues and tracks, their source/availability and cost, then optionally integrate an AY music player that runs only when an AY-compatible card is present. Without AY, the game has VI53 effects only and plays no music; there is no fallback music on VI53 and no synthesized substitute.

## Requirements — VI53 Sound Effects (M2)

### REQ-AU-001 — Stock-hardware VI53 effects only

Sound effects SHALL be produced by the stock Vector-06C VI53 timer hardware. Playing effects SHALL NOT require an AY card, any other expansion, an extra disk, or a second EDD. When an AY card is present, VI53 effects SHALL continue to use the VI53 path and SHALL remain available.

Effects are a post-Gate-1 feature: no sound effect is required for Gate 1 acceptance, and adding effects SHALL NOT change Gate 1 physics, input or rendering results.

### REQ-AU-002 — Nonblocking playback and cadence preservation

Effect playback SHALL NOT busy-wait or block the gameplay loop. Tone duration, silence and queue advancement SHALL be handled by bounded work from the retrace interrupt and/or the per-pose loop without delaying committed poses or input sampling.

With effects enabled versus disabled, the same scripted gameplay replay SHALL show no new missed pose updates and no input-latency or worst visible-pose-interval regression beyond the approved budget. Any measurable change SHALL be reported with before/after cycle counts and period measurements, and an explicit owner decision is required before accepting a regression.

### REQ-AU-003 — Apple II event reference and effect-to-trigger catalog

The effect catalog SHALL derive from the Apple II sound set in `SOUNDNAMES.S` / `SOUND.S`. The implementation SHALL document the mapping from each port gameplay event to its effect, including any adaptation of the Apple II `tone` pitch/duration parameters to VI53 frequencies and durations. The mapping SHALL preserve event identity, trigger moment and relative ordering; exact waveform/timbre need not match the Apple II speaker.

At minimum, these Apple II sound events and their port triggers SHALL be covered where the corresponding gameplay event exists:

| Apple II name | Source reference (`SOUND.S`) | Port trigger / behavior |
| --- | --- | --- |
| `PlateDown`, `PlateUp` | `DoPlateDown` pitch 70/dur 4; `DoPlateUp` pitch 90/dur 4 | Pressure plate pressed and released |
| `RaisingExit` | pitch 40/dur 6 | Exit door/stairs opens |
| `RaisingGate`, `LoweringGate` | pitch 20/dur 2; pitch 7/dur 8 | Gate begins lifting / lowering |
| `GateDown`, `GateSlam` | pitch 70/dur 4; pitch 1000/dur 3 | Gate reaches floor / slams |
| `Footstep` | pitch 35/dur 3 | Committed foot/step pose while moving |
| `SwordClash1`, `SwordClash2` | pitch 15/dur 50; pitch 40/dur 50 | Parry/clash outcomes as in original event mapping |
| `SpecialKey1`, `SpecialKey2` | pitch 15/dur 50; pitch 40/dur 50 | Original auxiliary key/pickup acknowledgement events where mapped |
| `GotKey`, `FlashMsg` | alternating 500/dur 15 and 100/dur 25, repeated twice | Important pickup / sword flash / message effect |
| `Splat`, `MirrorCrack`, `LooseCrash` | pitch 1000/dur 3 | Death splat, loose-floor crash and equivalent impact events |
| `SmackWall`, `Impaled` | pitch 1000/dur 3 | Wall impact and spike death |
| `JawsClash` | pitch 10/dur 50 | Spike/gate jaws mechanism event |

Unused Apple II events SHALL be listed as not applicable with a reason. Parameters in parentheses are the source constants from `SOUND.S` and are the starting point for conversion; actual VI53 register values, waveform (square/noise) and duration conversion SHALL be measured and recorded in the implementation ticket.

### REQ-AU-004 — Single trigger per event and state correctness

Each mapped gameplay event SHALL trigger exactly once per occurrence: holding a key SHALL NOT repeat its sound, stepping on a plate SHALL not retrigger while held, and a single landed strike SHALL produce one hit/clash event. Repeated legitimate occurrences (separate footsteps, repeated strikes, separate plate presses) SHALL trigger normally.

Effects SHALL NOT play during Title, Controls, Pause, Defeat, Time Up, Level Complete, Cinematic/Ending/Credits or between levels except where explicitly mapped to a UI/gameplay transition. Active effects SHALL be silenced immediately on Pause, level restart, room transition, defeat, and menu entry. On return to Gameplay no stale pending effect SHALL play.

### REQ-AU-005 — Bounded queue, priority and deterministic overlap policy

The effect scheduler SHALL use bounded state: at most 8 pending events in a defined FIFO/priority queue (or a smaller documented capacity if memory demands it), with a fixed policy for full queues that never grows memory and never blocks. When the queue is full, non-critical new events MAY be dropped before critical events; the policy SHALL be defined in code documentation and tested.

Priority SHALL guarantee that death/impale, gate slam, loose-floor impact and sword clash events are not lost behind low-priority footsteps/plates. Duplicate identical events added in the same committed gameplay pose SHALL be merged unless the Apple II reference intentionally adds duplicates. Queue state SHALL be cleared by the resets in REQ-AU-004.

### REQ-AU-006 — No disk reads, bounded resources and test switch

Playing or advancing effects SHALL NOT cause floppy reads. Effect data and code SHALL be resident or loaded only at natural pauses; the disk-removal test (remove disk after a room is loaded, then trigger effects) SHALL still produce the effect register traces.

Effects code and data SHALL fit the audited ROM/workspace budget, use no unverified EDD window, and have measured worst-case cycles per retrace and per gameplay pose. A build-time or runtime debug switch SHALL allow disabling sound effects without changing gameplay logic so cadence and input latency can be compared A/B.

### REQ-AU-007 — Documentation of effect behavior

`README.md` SHALL describe that effects use the stock VI53, that no AY is needed for effects, and how to disable them for diagnostics if a build switch is exposed. Internal implementation notes SHALL record the final event table, VI53 register/channel allocation, conversions from Apple II constants, and measured costs.

## Requirements — Optional AY Music (M8)

### REQ-AU-008 — Optional AY presence; no music without AY

Music SHALL be played only when a compatible optional AY sound device (AY-3-8910/YM2149 or the port's supported equivalent) is detected. Detection SHALL be safe and non-destructive when no card is present: it SHALL NOT hang, alter game state, produce constant tones, or delay gameplay. When no AY is present, the game SHALL play VI53 effects only and NO music.

There SHALL be no fallback music synthesized on the VI53, no partial music cue, and no error screen on stock hardware. The game SHALL remain fully playable and identical in gameplay behavior with and without AY. No extra hardware is mandatory.

### REQ-AU-009 — Music cue catalog, source audit and event mapping

The available music SHALL be audited from the Apple II reference cues in `SOUNDNAMES.S` and `MASTER.S`: title/menu cues (`s_Presents`, `s_Byline`, `s_Title`, `s_Prolog`, `s_Sumup`, `s_Princess`, `s_Squeek`, `s_Vizier`, `s_Buildup`, `s_Magic`), in-game cues (`s_Accid`, `s_Heroic`, `s_Danger`, `s_Sword`, `s_Rejoin`, `s_Shadow`, `s_Vict`, `s_Stairs`, `s_Upstairs`, `s_Jaffar`, `s_Potion`, `s_ShortPot`, `s_Timer`, `s_Tragic`, `s_Embrace`, `s_Heartbeat`), and epilogue cues (`s_Epilog`, `s_Curtain`).

Before implementation, the audit SHALL record for each cue: whether a usable track/transcription is available, its source and usage terms, length, loop/stop points, and the game/scene events that trigger it. The final cue map SHALL align music with the corresponding campaign and cinematic events (title, level start, combat/alert, sword pickup, potion, stairs/level transition, Jaffar/final encounter, death categories, victory/ending, credits) without inventing cues absent from the reference. Unavailable cues SHALL be listed with their measured/availability reason rather than replaced by improvised tracks.

### REQ-AU-010 — Playback, transitions and pause/skip behavior

The AY player SHALL play at most one music cue at a time, with only one active cue owner (title/menu, gameplay, cinematic, ending/credits). Cue changes SHALL be immediate and clean at state transitions:

- Title/menu cue starts on Title and stops when leaving Title.
- Gameplay cues follow the approved event map; level completion/entry switches cues at the boundary without leaving notes playing from the previous cue.
- Pause SHALL suspend music cleanly; Resume SHALL restore the same cue deterministically (resume position or documented restart policy) with no stuck notes.
- Skipping a cinematic or leaving Credits SHALL stop/skip its cue immediately to the destination state's cue or silence.
- Restart Level, defeat, Time Up and return to Title SHALL stop/switch cues per the cue map.

Music data SHALL be loaded only at natural pauses (title, level/scene boundary, pause) or kept resident; no music-triggered floppy read SHALL occur during controlled gameplay actions. The player SHALL be nonblocking and independent of frame-rate jitter within the measured budget.

### REQ-AU-011 — Coexistence, timing and resource budgets

With AY music active, gameplay SHALL retain the same physics, collision results, input latency and visible pose cadence within the approved budget; there SHALL be no new missed pose updates. Music and VI53 effects SHALL coexist without blocking each other, and VI53 effects SHALL remain audible/mapped as in REQ-AU-003.

The audit and integration SHALL measure and document CPU cycles per retrace/pose, RAM/ROM usage, EDD/FDD placement and any interrupt-cost changes with AY present and absent. New code/data SHALL fit the audited layout (no unverified EDD window, no second disk, no mandatory extra RAM) or the shortfall SHALL be reported for owner decision.

### REQ-AU-012 — Sequence gating

VI53 sound effects SHALL be implemented after Gate 1 and before or independently of music. AY music SHALL be implemented only after the whole game is implemented, as the last development step before release. Earlier builds SHALL NOT require AY music and SHALL NOT include fallback music.

## Testing Decisions

- **VI53 trigger trace**: run focused emulator scenarios with real keys for each mapped event; record VI53 port/register-write traces (or use an emulator audio capture if available) to confirm the expected effect starts once at the expected trigger, with the documented register sequence and bounded duration. Confirm no effect starts in disabled states or repeats while a key is held.
- **Cadence and latency comparison**: replay the same inputs with effects on and off (and later with AY music on/off) and record visible pose intervals, worst interval and input latency; run the budget check per `docs/agent-skills/vector-budget-check/SKILL.md`; report memory/cycles deltas.
- **Disk independence**: stage a room normally, remove the floppy image or block FDD reads in the emulator harness, trigger effect events by real keys and confirm gameplay/effects continue without FDD access.
- **Pause/transition reset**: pause, restart, change room, enter defeat/level complete and return; confirm no stuck tone/queue replay and clean resume.
- **AY present/absent**: run with the emulator configuration that provides AY (if supported) and with stock configuration; verify cue transition matrix, pause/suspend/resume, skip cuts, no stuck notes, and identical gameplay/budget without AY. If `v6emul` lacks usable AY/audio verification, record that negative finding and use register-level traces or a documented emulator/hardware limitation; do not fabricate audible evidence.
- **Listening review**: owner listens in the emulator (or later hardware) to approve pitches/durations, effect audibility and music balance. Historical Apple II tone constants are a reference, not an already-approved Vector sound design.
- **Regressions**: existing World tests and Gate 1 acceptance scenarios SHALL produce identical physics/pose results with audio off and, for effects, unchanged input results with audio on within the approved budget.

## Out of Scope

- Sound effects or music in Gate 1 acceptance.
- Music fallback or music synthesis on VI53/AY-less systems.
- Additional sound hardware, MIDI, digital samples, speech, or external audio devices.
- Volume/mute/settings UI (not requested); a diagnostic build switch for testing is allowed but not a player requirement.
- Recording/importing music from sources beyond the audit in REQ-AU-009; copyright/licensing decisions are owner decisions.
- Changing gameplay event timing to match audio; effects/music adapt to existing gameplay timing.

## Gaps and Open Points

- `v6emul` audio output capture and optional AY-card emulation support have not been verified in this planning pass. If AY/audio cannot be exercised there, integration acceptance needs register-level verification plus owner listening on a capable emulator or later physical hardware.
- The Vector-06C VI53 wiring, available channels/noise path, port addresses and interaction with the existing interrupt/retrace and port 0x00–0x03 palette/keyboard mode switching are not yet audited. The player design must confirm safe register access alongside keyboard matrix reads and palette programming.
- Exact conversion from Apple II `tone` pitch/duration parameters to VI53 divider/duration values is not measured; sound-character choices require a prototype and owner listening approval.
- The Apple II source has 20 sound effects; the exact mapping of `SpecialKey1/2`, `MirrorCrack` and `GotKey`/`FlashMsg` to port gameplay events must be finalized against port interactions and documented; `DoSpecialKey1`/`DoSwordClash1`/`DoSwordClash2` share constants in `SOUND.S`.
- Apple II music track data/transcriptions, legality/usage terms, fidelity vs. Vector AY capabilities, and full cue map are unknown until the M8 audit; the audit may conclude some cues are unavailable or too costly.
- Current free RAM is roughly 2–2.6 KiB on earlier builds before the pending layout audit (#16), and no audio code exists. Memory/EDD/overlay placement and worst-case CPU/IRQ cost for effects and AY playback must be measured; the unverified upper half of the 256 KiB EDD is not assumed available.
- No physical Vector-06C or AY card is currently available; all current verification is emulator-based, with playable disks refreshed for owner testing.
