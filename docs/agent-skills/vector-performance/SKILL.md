---
name: vector-performance
description: "Measure Vector-06C emulated cycles, per-retrace visible cadence, input latency and load pauses across matched builds."
x-omp-provenance:
  generator: manage_skill
  created: 2026-12-19T11:26:39.719Z
  updated: 2026-12-19T11:26:39.719Z
  sessions:
    - 01a28d39-e4c1-72fb-a46e-bd4add87520d
  projects:
    - /home/alex/Syncthing/projects/Mine/prince-vector06c
---

# Comparable Vector measurements

1. Freeze revisions, binaries, ROM/media hashes, mode, initial state, key edges and lengths. Use one emulator build. Compare one variable. Distinguish isolated kernel, instrumented path and unmodified production replay.
2. Use `vector-emulator-debug` for counter and frame capture. Take cc and frameNum at equivalent boundaries, reject samples across reset. For the standard 59,904 cc/retrace model confirm the rate with several frame boundaries; a command may return partway through an instruction. Host wall time and maximum emulator speed are not CPU cost.
3. Collect per retrace: index, cc, input edge, logical state, visible pose or frame region, active mapping, and load state. Restrict visual comparisons to the target region; exclude unrelated counters, palette animations and blinking. Distinguish a deliberate held pose from a missed visible commit. Check adjacent captured frames manually.
4. Report successive visible change intervals, longest interval and its exact scene, key edge to first eligible visible response, and active-path worst cc including IRQ, mapping, restoration and output. Record last source frame → first usable destination and blank frames separately. Do not hide a load behind an average FPS figure.
5. Sweep the relevant orientations, shifts, branch extremes and heaviest simultaneous work. Re-run the same short trace on the baseline and candidate. Report bytes as well as time and name any paths not exercised. A faster isolated loop is insufficient when full-frame deadlines regress.
