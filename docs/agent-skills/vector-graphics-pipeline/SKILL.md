---
name: vector-graphics-pipeline
description: Change editable room layers, actor poses, palette indices or object masks and verify the resulting Vector disk.
---

# Editable artwork to visible frame

1. Identify the affected PNGs and their build consumer using [artwork rules](../../../README.md#edit-the-artwork). Keep pixel sources in `assets/`; frame positioning and sequence data are separate. Do not run `tools.export_art` over edited sources. Use a disposable worktree for export experiments.
2. Check index order before and after the edit, not just RGB appearance. Sprite zero is transparent; background zero is opaque. Update the foreground mask with the room geometry, including opaque black. If the canvas changes, check positioning and the actual contact point independently. Use the [rendering contract](../../specifications/rendering.md) for occlusion and seams.
3. Run `python -m tools.build` from the repository root. Compare the affected generated data and `prince.fdd` against the baseline. For packing changes run `python -m tools.measure_asset_banks` and the [budget check](../vector-budget-check/SKILL.md). Never patch the generated disk by hand.
4. Use [emulator reproduction](../vector-emulator-repro/SKILL.md) with the actual room loaded. Compare the empty area, approach, maximum overlap and departure. Inspect both facings, relevant byte shifts, adjacent tiles, the strip across the seam and the HUD. A room pointer change alone does not load a mask. Require clean restoration and stable physical contacts. Report affected source paths and candidate disk hash.
