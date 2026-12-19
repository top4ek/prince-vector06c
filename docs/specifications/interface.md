# Player Interface and Presentation Screens

## Problem Statement

The current port boots directly into room 1 of Level 1 and uses two build-time captions as its only full-screen messages: `LEVEL 1 COMPLETE` and `CTRL+DOWN TO RESTART` (`tools/build.py`, `caption()`). There is no title screen, pause screen, controls reference, defeat/time-up screen, level-complete flow, or entry point for save/Continue and language selection. The timer is reset to 60 minutes on every `world_reset`, including `Ctrl+Down` restarts, and the status strip only draws the remaining minutes and health markers.

A complete campaign needs a predictable screen flow, readable status information, and menu behavior that never alters gameplay state, consumes the global time limit, or leaks held gameplay input into a menu.

## Solution

Add a keyboard-only screen and menu layer on the Vector-06C's native 256×256, four-color display, preserving the existing room view and bottom 10-scanline status strip during gameplay. Provide a title screen, controls reference, pause menu, defeat and time-up screens, level-complete screen, and handoff to the ending/credits owned by `cinematics.md`. Share one text renderer and stable string IDs so the later localization work (`localization.md`) changes data, not screen code. Keep the 60-minute global timer semantics of the Apple II reference across levels, pauses, menus, restarts and disk-loading pauses.

## Screen and State Model

The interface has these states:

- **Title**: boot entry; no gameplay simulation or timer.
- **Controls**: read-only reference reached from Title and Pause.
- **Gameplay**: active room simulation with the status strip visible.
- **Pause**: frozen gameplay overlay/menu reached only from Gameplay.
- **Defeat**: shown after death with time remaining.
- **Time Up**: shown when the global timer reaches 00.
- **Level Complete**: shown when the exit staircase is used successfully.
- **Cinematic / Ending / Credits**: owned by `cinematics.md`; the interface hands off to and returns from them.
- **Save/Continue and Language entries**: defined by `saves.md` and `localization.md`; this specification defines where they appear and how selection is handled.

Every transition is explicit and deterministic. A transition that leaves gameplay stops simulation and input consumption for gameplay until the destination state is fully drawn.

## Requirements

### REQ-UI-001 — Deterministic screen states and transitions

The game SHALL implement the Title, Controls, Gameplay, Pause, Defeat, Time Up and Level Complete states as distinct states with explicit transitions, and SHALL hand off to and return from Cinematic, Ending and Credits states defined in `cinematics.md`.

Entering a state SHALL complete its screen redraw before accepting state-specific input. No gameplay pose SHALL advance while a non-Gameplay state is active. Returning to Gameplay SHALL restore the room view, status strip and palette without stale menu pixels, intermediate garbage strips, or a changed room state.

### REQ-UI-002 — Keyboard menu navigation and fresh-edge input

Menus SHALL be operated with the Vector keyboard only and SHALL use documented keys for Up, Down, Confirm and Back/Cancel. The exact key matrix mapping is an implementation decision verified on the emulator and documented in `README.md` and the Controls screen; existing gameplay bindings SHALL remain unchanged.

Menu navigation SHALL move one item per fresh press (no mandatory key repeat). Up/Down SHALL wrap at the ends of a menu unless a menu has one item. The default selection SHALL be the safe action: Resume in Pause, Retry Level in Defeat when time remains, Continue/Next in Level Complete.

A key held when entering a state from Gameplay or a cinematic SHALL NOT activate a menu item or skip prompt until it has been released and pressed again. Cancelling or resuming SHALL NOT trigger a gameplay action from the key used to cancel or resume.

### REQ-UI-003 — Title screen and main menu

Cold boot and reset SHALL land on the Title screen and wait for input; the game SHALL NOT auto-start a level or timer from boot. The Title screen SHALL present the game title and the menu entries in this order, omitting entries that are unavailable:

1. **New Game**: starts a new campaign from the beginning, resets the global timer to 60 minutes and health to the campaign's starting value, and starts the New Game flow (intro sequence in `cinematics.md`, then Level 1). It preserves any existing save on disk until the rules in `saves.md` overwrite it.
2. **Continue**: shown only when a valid boundary save exists (`saves.md`); loads the latest valid save and resumes at the saved level start.
3. **Controls**: opens the Controls reference screen.
4. **Language**: added by `localization.md`; when present, opens the language selector.

New Game starts with the default focus. The screen SHALL show the current language's text from string IDs (REQ-UI-012) and SHALL NOT display a level selector or other player-facing extras.

### REQ-UI-004 — Controls reference screen

The Controls reference screen SHALL list every player control currently documented in `README.md`: movement, careful step, jumping, hanging, item use, combat, restart, pause, menu navigation, and language selection once implemented. The list SHALL be generated from localized string IDs and SHALL show the actual implemented bindings.

Confirm or Back SHALL return to the previous state (Title or Pause) without changing gameplay state. Opening Controls from Pause SHALL leave the game paused and the timer frozen.

### REQ-UI-005 — In-game status strip (HUD)

During Gameplay the bottom 10 scanlines of the 256×256 screen SHALL remain the status strip; rooms occupy the top 246 scanlines. The strip SHALL preserve the existing layout and semantics:

- Three health markers at the left of the strip for the Prince and three at the right for the guard.
- Filled/spent marker states reflecting remaining hit points; guard markers SHALL be hidden when no guard is present in the room.
- The remaining global time as two 3×5 digits in whole minutes, centered in the strip, using the existing digit size and position (compatible with the baseline layout in `src/world_objects.inc`).

The strip SHALL NOT add numeric health, labels, or other elements that cover the room area. Health and time SHALL remain readable over the palette in use. After returning from Pause, Controls, defeat/time-up, level-complete or loading a room, the strip SHALL be fully redrawn with no missing or stale markers or digits.

### REQ-UI-006 — Health and global timer semantics

Health SHALL use the Apple II/port three-point health model: each hit removes one point, zero points kills the Prince, health never wraps, and healing restores points according to the campaign rules. Health display SHALL match the stored hit points in every tested state.

The global timer SHALL start at 60 timer minutes for a new campaign. One timer minute SHALL equal 725 committed gameplay poses, matching Apple II `SPECIALK.S` and the existing 25×29 counter structure in `src/world_objects.inc`. The timer SHALL decrement only on committed gameplay poses during active Gameplay:

- It SHALL NOT decrement during Title, Controls, Pause, Defeat, Time Up, Level Complete, Cinematic/Ending/Credits states, save/load, menus, or disk-reading pauses.
- It SHALL carry across levels for the whole campaign; entering a new level SHALL NOT reset it.
- Restarting the current level (`Ctrl+Down` or Pause/Defeat menu) SHALL preserve the current remaining timer value; it SHALL NOT refill it.
- New Game SHALL reset the timer to 60:00-style starting state (60 minutes displayed as `60`).
- Loading a save and selecting Continue SHALL restore the saved timer state (`saves.md`).
- Stages 1–12: reaching zero ends the attempt in that update. Stage 13: a living player may finish at `00`; stop counting once the exit opens. Stage 14: freeze the clock on entry. Death at zero always loses and no zero-time retry is permitted. A valid forward handoff at zero is not a retry. See `campaign.md` REQ-CAM-007.

### REQ-UI-007 — Pause screen and state preservation

A dedicated Pause input, documented in `README.md` and the Controls screen, SHALL open Pause from active Gameplay in any room and any player state (standing, moving, airborne, hanging, combat, dead animation finished is Defeat instead). The Pause key SHALL NOT trigger jump, crouch, item pickup, sword action, or any other gameplay action.

Opening Pause SHALL immediately stop simulation: physics, actors, hazards, gates, plates, spikes, combat timers, timer decrement, and active VI53 effects (silenced); AY music, when implemented, SHALL be suspended (`audio.md`). The Pause menu SHALL offer:

1. **Resume** (default): returns to Gameplay with the exact paused state (positions, facing, animation phase, room objects, health, timer counters, combat state, RNG state) and fresh input edges.
2. **Restart Level**: asks for explicit confirmation, then executes REQ-UI-008.
3. **Controls**: opens the Controls screen and returns to Pause.
4. **Main Menu**: asks for explicit confirmation, discards the in-memory attempt, and returns to Title without writing a save.

No disk read or write SHALL be required to open Pause or resume. Resuming SHALL NOT consume timer poses or advance any animation. Entering Pause SHALL cleanly cover or replace the gameplay image; leaving Pause SHALL restore the complete room and status strip without redraw artifacts.

### REQ-UI-008 — Restart Level behavior

Restarting the current level SHALL be available from the Pause menu (with confirmation), from the Defeat screen's Retry action when time remains, and from the existing `Ctrl+Down` gameplay shortcut. `Ctrl+Down` SHALL work during active movement, combat, falling, hanging, defeat and after level completion when time remains, without triggering competing crouch/pickup behavior.

A level restart SHALL restore the current level to its initial state: initial room, story, position, facing, guards and guard health, gates, plates, spikes, loose boards, items and object states, and the Prince's starting health and inventory for that level per the campaign rules. It SHALL preserve campaign progress, remaining global time (REQ-UI-006), and persistent campaign state defined by the campaign model; it SHALL NOT write or alter a save. Level data reload SHALL occur only as part of the restart pause, not during the preceding controlled action. After restart, Gameplay SHALL wait for fresh input edges.

### REQ-UI-009 — Defeat and Time Up screens

When the Prince dies with remaining time greater than zero, after the death animation finishes the game SHALL enter the Defeat state with the timer frozen. The Defeat screen SHALL show a localized defeat message and these actions:

1. **Retry Level** (default): equivalent to REQ-UI-008, preserving remaining time.
2. **Continue**: shown only when a valid boundary save exists (`saves.md`); loads the latest valid save.
3. **Main Menu**: discards the in-memory attempt and returns to Title.

When campaign rules signal expiry, enter Time Up with the timer frozen at `00` and a localized message. Offer **Continue** only with an eligible valid checkpoint, **New Game**, and **Main Menu**. Do not offer Retry Level or automatically return to Title. Never infer expiry solely from the displayed digits.

The existing death banner behavior is replaced by this screen. `Ctrl+Down` MAY remain a shortcut for Retry Level in Defeat when time remains. The timer SHALL remain frozen throughout both states.

### REQ-UI-010 — Level Complete screen and progression handoff

After a successful level exit, the game SHALL enter Level Complete with the timer frozen, showing a localized completion message that includes the completed level number and remaining minutes. The screen SHALL offer **Continue** (default) and **Main Menu**; it SHALL NOT offer a level selector.

Confirming Continue SHALL proceed to the campaign flow for the next level, including any interlude defined in `cinematics.md`; after the final level it SHALL hand off to the ending sequence. The between-level save trigger belongs to `saves.md` and SHALL occur at the boundary without charging timer time. Pressing a held Confirm from gameplay SHALL NOT dismiss this screen; a fresh press is required.

### REQ-UI-011 — Ending and credits handoff

On final-level completion the Level Complete flow SHALL hand off to the victory ending and credits described in `cinematics.md`. The interface SHALL NOT add extra player-facing screens or a level selector around the ending. When the ending/credits sequence exits to Title, the Title screen SHALL be cleanly redrawn with the palette and menu focus reset.

### REQ-UI-012 — Shared text renderer and localization-ready strings

All player-visible text on interface screens SHALL be drawn by one shared text renderer from stable string IDs, not from hardcoded pixel glyphs embedded in menu logic. The English catalog is the default; the renderer and layout SHALL support an alternate glyph set (Cyrillic for M7) without changes to screen code.

Text SHALL be readable in the Vector four-color display with consistent line height and alignment. Messages SHALL wrap at word boundaries where needed. Every screen SHALL fit within the 256×256 frame; no text SHALL overlap other text, controls, or the status strip. The existing build-time `caption()` banners SHALL be migrated to this renderer/string layer or replaced by screens using it.

### REQ-UI-013 — Screen redraw and palette integrity

Every state entry and exit SHALL leave a complete, valid image: no leftover menu glyphs, no stale actor/room strips, no wrong palette entry, and no half-drawn frame visible as a resting state. Gameplay palette and room/HUD content SHALL be restored when returning to Gameplay. Palette changes used by screens or transitions SHALL use a beam-safe method verified with visible frames and SHALL restore the gameplay palette before the first resumed gameplay pose.

### REQ-UI-014 — Timing, disk access and responsiveness

Interface transitions SHALL NOT change gameplay physics, collision outcomes, or pose intervals. Menu/screen logic SHALL NOT execute disk reads during controlled gameplay actions; menu and pause resources SHALL be resident or loaded during natural pauses (title, level boundary, pause entry is not an excuse to block resume) without delaying the first resumed pose. Opening and closing Pause and switching screens SHALL be measured on the emulator; no menu action SHALL cause missed pose updates after returning to Gameplay. New screen/menu code and data SHALL fit the audited memory/disk budgets and the build's executable limit.

### REQ-UI-015 — Documented controls

`README.md` SHALL document the final title/pause/menu keys, the Pause key, the restart shortcut and changed timer behavior. The in-game Controls screen SHALL match the README. Any later change to input bindings SHALL update both in the same change.

## Testing Decisions

- **Seam**: built `prince.fdd` booted in `v6emul` with a boot ROM, driven by real scancodes through the emulator IPC, with screen captures and diagnostics reads. Staging may set the initial room/state for a focused scenario; menu and gameplay inputs are real keys.
- **Screen states**: cold-boot to Title; navigate every menu in both directions including wrap; open/close Controls; verify default focus and fresh-edge behavior; capture each screen.
- **Timer**: verify 725 active updates per minute, freeze in non-gameplay states and loads, restart retention and New Game reset. Check expiry on stage 12, continued play at zero and clock stop on stage 13, frozen entry on stage 14, death with positive and zero remaining time, and no zero-time retry.
- **Pause state equivalence**: capture state variables and room image before pause, pause and resume with real keys, compare state and image; verify no gameplay action fires from the pause/cancel key; verify no disk access while opening/resuming.
- **Restart**: compare restarted level state with a reference level entry for rooms/objects/guards/health; verify remaining time and persistent state unchanged; test `Ctrl+Down` from moving, combat, hanging, defeated and completed states.
- **Defeat / Time Up / Level Complete**: force real defeat, timer expiry and level exit; verify options, default focus, absence of invalid Continue entries, frozen timer, correct handoff and no automatic transition.
- **Input isolation**: hold movement/action keys across every state change and confirm no menu activation or skipped screen; confirm fresh press required.
- **Visual and timing evidence**: visible frames for each screen and each return to gameplay; compare sound on/off where relevant; run the repository budget check (`docs/agent-skills/vector-budget-check/SKILL.md`) and existing World tests for regressions.
- **Owner acceptance**: final layout, text wording and key bindings require owner review in the emulator; no physical hardware is available in the current phase.

## Out of Scope

- Save file format, storage and Continue logic (`saves.md`).
- Story scenes, ending and credits content (`cinematics.md`).
- Russian translations and language switch mechanism (`localization.md`), beyond renderer/string readiness.
- Sound effects and music (`audio.md`), beyond pause/resume hooks.
- Attract/demo mode, level select, player-facing extras, scoreboards, joystick/gamepad support, volume settings.
- Campaign level design and room/gameplay behavior changes owned by other specifications.

## Gaps and Open Points

- The exact Vector-06C keyboard matrix keys for Pause, Confirm and Back/Cancel are not mapped or emulator-tested yet; the implementation must choose keys that do not conflict with gameplay and document them.
- Existing `world_reset` resets the timer to 60 minutes on every restart (`src/world_objects.inc`); REQ-UI-006 requires separating New Game reset from level restart, which changes current Level 1 behavior and needs owner verification.
- The reference includes final-minute seconds. The current whole-minute presentation is the baseline; test warning visibility separately from the exact expiry event.
- The Apple II death flow allows continuing after death with the same timer and ends the game when time is exhausted; the exact wording and action labels of the port's Defeat/Time Up screens need owner approval.
- Whether a saved game should exist after completing the final level (completed-campaign marker) is not defined; `saves.md` covers boundaries only.
- Measure screen/menu data placement and any overlay strategy against the selected M0 baseline. The historical #16 limit differs from the later overlay layout; neither is a fixed hardware constraint. No unverified EDD window or extra disk is assumed.
- Physical hardware verification is unavailable; all interface acceptance for now is emulator-based with periodic playable disk builds for owner manual testing.
