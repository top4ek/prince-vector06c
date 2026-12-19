---
name: vector-memory
description: "Audit Vector-06C RAM, stack, EDD bank mappings, aliases, overlays and interrupt-safe switching."
x-omp-provenance:
  generator: manage_skill
  created: 2026-12-19T11:25:54.671Z
  updated: 2026-12-19T11:25:54.671Z
  sessions:
    - 01a28d39-e4c1-72fb-a46e-bd4add87520d
  projects:
    - /home/alex/Syncthing/projects/Mine/prince-vector06c
---

# Vector memory audit

1. Build an interval map `[start,end)` from the listing and actual generated sizes. Record owner, read/write/execute, bank, lifetime and simultaneous consumers. Separate main RAM, screen planes, mapped storage and disk sectors; loading an overlay does not create permanent free bytes. Report largest usable interval as well as total slack. A compile limit is not physical capacity.
2. Distinguish CPU fetch/data, stack, display and debugger global addresses. In [v6emul 5db448a memory.cpp](https://github.com/parallelno/v6emul/blob/5db448a/libs/v6core/src/memory.cpp), ordinary windows cover 8000–9FFF, A000–DFFF and E000–FFFF when enabled. Stack mode can select a different page first; otherwise a stack operation can still hit ordinary mapping. Video fetch reads physical RAM. IPC 20 records mapping/ramdiskIdx, 22 translates a normal address, 93 reads global data. A debugger dump of base RAM alone cannot prove bank contents.
3. On a disposable image only, use distinct signatures at beginning, interior and end of each candidate window; reread all previously written windows in reverse and shuffled order. Exercise banks sharing address ranges. Check adjacent sentinels, interrupt entry/return, reset behavior and repeated switches. State physical device count separately from page count. Eight 32 KiB logical windows are a hypothesis, not proof of eight independently accessible windows or eight devices.
4. For overlays compare execute-in-place and copy costs including mapping restoration, return PC, stack and IRQ vector accessibility. Track the last user of the old overlay and first valid instruction/data of the new one. Reject a return into replaced code. Measure the deepest observed SP and guard region during interrupts, calls and repeated cycles; report coverage rather than claiming a proven maximum from one run.
5. Reconcile observed capacity against build records. Count only independent safe bytes; mark aliases and untested regions explicitly. Report before/after intervals, peak live sets, worst transition latency and whether evidence is emulator-only.
