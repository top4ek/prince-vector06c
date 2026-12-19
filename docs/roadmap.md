# Delivery roadmap

This orders outcomes, not ticket numbers. A milestone ends with evidence, not merely an empty issue list. [GitHub Issues](https://github.com/top4ek/prince-vector06c/issues) identifies dependencies and independent work. The scope is the existing Vector-06C port. Owner approval is required at Gate 1 and release.

| Gate | Outcome | Exit evidence | What it unlocks |
|---|---|---|---|
| M0 Engine Audit | Two identifiable baselines, diagnostics, measured memory and rendering limits | Reproducible scenario set, verified EDD windows or explicit exclusions, RAM lifetimes, disk inventory, decompression tradeoff and recorded architecture disposition | M1 work on the selected baseline |
| M1 Level 1 Fidelity | All Level 1 interactions and complete applicable animation and combat | One accepted disk, every A01–A23 row and added encounter/transition checks, owner play-through | All expansion work |
| M2 Core Presentation | Interface and VI53 effects | Cold boot, play, pause, failure, restart and gameplay cadence with effects; no AY dependency | Stable user-facing session contract |
| M3 Campaign Foundation | Data-driven progression and later-only actions | Data validation, cross-level carry and reset, styles and new action inventory verified before use | Stage integration |
| M4 Full Campaign | Each playable stage and its special events | Per-stage entry, branches, exits, failure/retry and uninterrupted campaign proof | Final story integration |
| M5 Cinematics | Opening, interludes, ending and credits | Watched and skipped playback yield equivalent handoffs, including timeout paths | Complete playable narrative |
| M6 Persistence | Resume across boots | Same level-entry state after reboot, interrupted or invalid data handled safely | Durable progress |
| M7 Localization | Switchable English and Russian | English default, both fonts, every player string and fixed-width layout checked | Content freeze |
| M8 Music | AY score, VI53-only on base hardware | All cues, transitions and stops, AY absent/present, unchanged gameplay timing | Final feature freeze |
| M9 Release | Reproducible, playable distribution | Candidate identity, complete campaign, regression matrix, owner approval, known hardware limitations | Release decision only |

## Planning rules

1. M0 is investigation, not a second gameplay gate. Capture baseline before optimizing. A rewrite is allowed if a measured alternative wins; isolate it, keep the old playable image, and require equivalence of already accepted behavior. Choose a measured disposition, not a rewrite quota. An inconclusive investigation can close with a report but cannot authorize use of an unverified resource.
2. In M1 work in parallel on independent evidence or changes. Serialize modifications to the same contact rules, actor state, renderer, bank layout or resident budget. Keep the existing interface and timer working while deferring their expansion. Do not equate old closed issues with a passing integrated disk. #12 measures the integrated image; #13 records the final decision. If the hash changes, recheck affected proofs and repeat the integrated route on the final hash.
3. After M1, separate level-independent behavior from per-level verification. A feature shared by two levels gets one implementation and two scenarios. Develop independently after prerequisites; accept in play order. Neither a data-only record nor a diagnostic entry point counts as a new stage. No production feature for arbitrary level selection.
4. Persistence and language switching are late. Reserve identifiers and separate English strings earlier without requiring a working save or translator before its milestone. Test resume with text selection independent of gameplay. Do not make a menu command visible while it has no working target. Music follows all levels, scenes, persistence and localization. M9 is verification and release handling, not a feature bucket.

## Candidate protocol

Produce `prince.fdd` with the project build from the exact integration candidate. The original boot procedure is drive A, boot ROM, then start from RAM; use `v6emul` with the project's FDD autoboot method, not a ROM substitute. For each manual delivery record build identity, short scenario, controls, expected observation and outstanding limitations. Report the owner's result separately from automated evidence. A failed manual check returns to a small regression issue, not a relaxed gate.

## Change control

One independently reviewable result per issue, branch, worktree and PR from current published main. A parent has no implementation PR, cannot substitute for its children and closes only on aggregate evidence. Do not add a schedule dependency just because two tasks share a milestone. On a moving base rerun affected checks after integration. Changes that alter executable layout and behavior require separate PRs. Any new evidence against an accepted gate reopens its acceptance decision through a linked regression; historical issues retain their record.
