# Prince of Persia for Vector-06C — timing, budgets and diagnostics

## Purpose and scope

This specification defines how timing, pacing, input latency, room-load pauses and resource budgets are measured and accepted for the Vector-06C port. It also defines the diagnostic tooling required in `tools/`. It does not set physics or animation content (see the gameplay/domain specifications); it defines the envelope in which those rules must run: stock KR580VM80A (8080-compatible CPU), 64 KiB RAM, one 256 KiB EDD and one floppy drive, with no mandatory extra hardware for Gate 1 (emulator only until hardware is available).

## Audited timing model and current baseline (2026-12-19)

Audited tree: commit `75dc771`, tracked `prince.fdd` SHA-256 `8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d`.

### Frame and pacing model

- One retrace/frame is 312 raster lines × 192 T = **59,904 cycles**; the IRQ enters at line 0. At the nominal 50 Hz display this is ~20 ms per retrace.
- The main loop paces poses with `remainder += 6` against a denominator of 11, yielding **4 or 5 retraces per pose**, nominally ~11 poses/s. A scheduled hold may intentionally repeat a pose; that is not a missed update.
- Rendering is split between preparation in RAM and a beam-timed commit. During scanout the background/object patches, dirty region and composed actor strips are written to VRAM; the dirty-area commit waits until the beam has passed the dirty rows and leaves a guard of two lines.
- The short-interval deadline used by the probe profiler is derived as `4 × 59,904 − 208 × 192 = 199,680 cycles` for the next buffer to be ready before the previous pose's commit window; this is a reference calculation **before IRQ and main-loop overhead**, not a complete in-game budget.
- The retrace handler increments `retraces` and latches inputs; its cycles and the main-loop transitions must be counted in real-game measurements. `tools/profile_scene.py` measures isolated stage boundaries using `PROFILE` assembly modes and intentionally excludes IRQ/loop overhead from its margins, so probe margins cannot be transferred directly to the game.

### Current measured evidence and gaps

1. **Build-time structural checks exist; whole-game budget checks do not.** `tools/build.py` rejects executable/workspace overlap, EDD fit failures and room-cylinder overflow and prints ROM/workspace/EDD sizes. There is no automated check for worst-case stack, per-bank EDD manifest, visible pose intervals, worst interval, input-to-screen latency or room-pause stages.
2. **Current transition observation (single case).** In the room 21 → 5 transition with real input (after an overlay-loading change), visible frame changes occurred at frames 6, 11, 16, 22, 28, 34, 40 and 46 on both compared builds, and the black palette pause changed from 43 to 49 frames. This is recorded evidence for one transition only; it is not a general room-pause or cadence baseline.
3. **Historical probe evidence (not current world-game evidence).** On earlier combat-probe builds:
   - `--hybrid-strike` / `--guard-drill` profiling covered whole-frame preparation/commit sequences and reported positive calculated margins under the four-retrace formula over independent X matrices; these margins excluded IRQ and main-loop overhead.
   - A later real `PROFILE=0` probe trace (50 transitions, 20 runs) found no transition missed its 4/5-retrace target but measured **5,160–5,912 extra cycles per transition** beyond nominal wait/commit/prepare (852–1,136 cycles over 3–4 IRQs, 4,308–4,776 elsewhere, including 3,776–4,284 between commit end and next preparation). Input-to-end-of-first-write was 270,144–271,920 cycles (~90–91 ms), not first-pixel latency.
   These numbers show why isolated margins are insufficient; they must not be presented as measurements of the current world game or as hardware validation.
4. **Test coverage exists for behavior, not automatic cadence budgets.** The 16 `tests/test_world_*` modules drive the built disk in `v6emul` with real keys, frames and memory reads for diagnostics, but they do not yet produce a unified report of visible pose intervals, worst intervals, missed updates, cycle margins or room-pause stages.

## Requirements

### PERF-01 — Observable cadence and input latency
Every timing report must state the scenario, image SHA-256, boot ROM, emulator version, starting state, real input sequence with press/release timings, and the resulting visible changes per retrace. For normal gameplay it must report the intended pose schedule (currently 4/5 retraces per pose, unless a deliberate hold or transition applies), observed intervals between visible pose changes, worst interval, number of missed scheduled updates and input-to-first-visible-action latency. Intentional holds, skips caused by room transitions and slow input sampling must be distinguished from missed rendering deadlines.

### PERF-02 — Full-path cycle accounting and safety margin
Timing changes must be measured on the complete game path: input handling, main loop, IRQ handler, preparation, background restoration, patch/object drawing, plane writes/commit and EDD bank switching. Isolated preparation or commit measurements from probe ROMs may diagnose a cause but cannot establish in-game safety. Reports must give worst-case preparation and commit plus remaining margin against the actual deadline, including IRQ and loop overhead. The nominal short-interval reference is four retraces minus the 208-line commit guard (`199,680` cycles at 59,904 cycles/retrace), with all measured overhead subtracted; lack of margin is a failure even if an average frame rate looks acceptable.

### PERF-03 — Required scene coverage
Timing evidence must cover, on the same built image and input, at least: free movement at all eight horizontal phases/directions; combat actions and guard actions; moving/active gates, spikes, loose floors, objects and patched foreground details; room seams and door transitions; restarts and death/restart flows; and representative worst-case combinations of active objects/actors. Reports must identify the worst interval and negative-margin cases. A total time or average FPS is not a substitute for interval/worst-case data.

### PERF-04 — Room-transition pause budget
Room transitions/loading pauses must be measured separately from gameplay cadence. The measurement must break the pause into at least: FDD read time, background RLE decode, coverage-mask decode, object/patch drawing, and palette fade/reveal. Every pause optimization must compare the same scene and inputs before/after, preserve visible correctness and never introduce FDD reads during controlled actions. Optimization work is prioritized below gameplay correctness, physics and animation stability; when no safe improvement exists within one disk/one EDD, record the measured limit instead of hiding the pause in gameplay.

### PERF-05 — No unapproved regression and comparable evidence
A change must be compared with a baseline built from a comparable revision using the same emulator version, configuration, input sequence and scene setup. It must not add missed pose deadlines, lost scheduled updates, intermediate clearing artefacts, or input latency relative to that baseline. A deliberate timing change must be compared with the Apple II reference behavior rather than with an old instantaneous switch, and must be explicitly recorded. Dropping an insignificant phase or changing action/transition timing requires owner approval; dropping actions, transitions or physics solely for performance is not permitted.

### PERF-06 — Automated budget checks per game-affecting change
A repeatable budget gate must track memory/ROM/workspace, EDD/FDD occupancy, timing intervals, worst intervals and room pauses for relevant changes. It must report deltas against the chosen baseline and fail on budget overrun or unapproved timing regression; an approved regression must be recorded explicitly with rationale and owner decision rather than silently ignored. The build's existing ROM/workspace/EDD/FDD checks must be included in this gate, and the gate must be run for every game-affecting PR (or the recorded reason it is not applicable). Evidence must include commands and the resulting report.

### PERF-07 — Diagnostic tooling in `tools/`
Repository tooling must provide reusable, deterministic diagnostics: (a) timed real-key replay with press/release durations and capture of per-retrace visible frames, VRAM/plane snapshots and read-only state traces; (b) actual-game cycle/retrace profiling of preparation, commit, IRQ, loop and room-pause stages; (c) a release/resource report for the built image. Tools must operate on the unmodified built disk/boot ROM, stage initial state only through a documented initial-state hook where required, and never write the result state under test. Outputs must include enough metadata (image SHA, emulator version, scenario, commands) to reproduce a result; tests should reuse this tooling instead of duplicating emulator boilerplate.

### PERF-08 — Reporting validity and limitations
Reports must distinguish measured game behavior from isolated probe measurements, include distributions and worst cases, and state which overheads are included or excluded. A synthetic profile, a warm cache/probe build, or an average FPS must not be presented as a full-game result. Emulator measurements must be labeled as emulator measurements; physical hardware remains unverified until tested. Uncovered scenes/actions must be listed as gaps rather than assumed to pass.

### PERF-09 — Level 1 budget acceptance gate
Before Level 1 is accepted, one final playable image must have a reviewed budget report covering A22/A23-relevant movements and active objects, all affected rooms/transitions, all eight X-alignment phases, input latency, worst intervals, room-load pauses and resource limits. There must be no known missed scheduled update or unapproved timing regression in the acceptance scenarios; any accepted compromise must be listed with explicit owner approval and its reason. Visible frames must be reviewed alongside measurements, and the final `prince.fdd` SHA-256 must match the distributed image.

## M0 assessment versus contingent changes

**M0 — measurement and diagnostic tooling first (no gameplay timing changes):**
- Add the reusable replay/capture harness (M0-RES02) and actual-game timing/room-pause profiler (M0-RES03).
- Produce the resource/disk manifest and checker (M0-RES04), verify EDD/overlay paths (M0-RES05, M0-RES06) and evaluate compression (M0-RES07).
- Record a baseline envelope for defined Level 1 scenarios, clearly separating emulator observations from historical probe data. M0 does not tune gameplay or claim a final budget pass.

**Contingent — M1 budget enforcement and optimization:**
- Turn the tools into the per-change budget gate (M1-RES08) and run the full Level 1 acceptance report on one final image (M1-RES09).
- Implement memory/layout revisions (M1-RES10) and room-pause improvements (M1-RES11) only when M0 measurements show they are needed and safe; keep the existing implementation when no measurable benefit is proven.

## Out of scope

Gameplay physics rules, input mapping decisions, visual design, campaign/story content, music/AY policy, hardware purchase/validation, and publication/backlog policy. Those are owned by their domain specifications; this document defines how their performance is measured and gated.

## Verification

- Every timing claim must be reproducible from a committed command/scenario and the recorded image/emulator version; a second identical run must reproduce the report.
- Full-path measurements include IRQ and main-loop overhead; synthetic probe numbers may appear only as labeled diagnostic history.
- A final Level 1 acceptance report must include worst-case intervals, negative-margin findings (or none), room-pause stages, resource occupancy, reviewed visible frames and SHA-256; owner approval is required for any accepted exception.
