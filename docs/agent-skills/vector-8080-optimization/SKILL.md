---
name: vector-8080-optimization
description: "Optimize KR580VM80A / Intel 8080 assembly for Vector-06C; compare bytes, flags, stack and Vector-specific cycle costs."
x-omp-provenance:
  generator: manage_skill
  created: 2026-12-19T11:25:54.671Z
  updated: 2026-12-19T11:25:54.671Z
  sessions:
    - 01a28d39-e4c1-72fb-a46e-bd4add87520d
  projects:
    - /home/alex/Syncthing/projects/Mine/prince-vector06c
---

# 8080 optimization on Vector-06C

1. Freeze the hot path, workload, caller contract and byte ceiling. Record input/output registers, clobbers, SP delta, live flags (including carry and auxiliary carry), interrupt and mapping assumptions. Work from actual emitted opcodes, not macro source length.
2. Use the correct cost model. Nominal Intel timings in `retro_files/vector06c/takt580/README.md` are not v6emul timings. In [5db448a CPU source](https://github.com/parallelno/v6emul/blob/5db448a/libs/v6core/src/cpu_i8080.cpp) `M_CYCLES[opcode] × 4` gives the base cc table. Selected examples as bytes/cc: NOP 1/4, MOV B,C 1/8, MOV A,M 1/8, MVI A,n 2/8, LXI H,nn 3/12, INR B 1/8, INR M 1/12, ADD B 1/4, ADD M 1/8, LDA/STA 3/16, LHLD/SHLD 3/20, PUSH 1/16, POP 1/12, CALL 3/24, RET 1/12, JMP 3/12. Measure conditional paths separately; do not time HLT waits as compute.
3. Compare removing work, precomputing invariant terms, keeping live values in registers, replacing address recomputation with traversal, and only then unrolling or tables. Include setup, tail, table footprint, bank switches and caller saves. A shared shift table previously saved 1,792 B but cost 9,196 extra worst-case cycles in one probe; that is a caution, not a universal result.
4. Check equivalence over 00h, 01h, 7Fh, 80h, FFh, both carry states where live, page crossings and the longest branch. INR/DCR preserve carry; replacing a load of zero with XRA A changes flags. Check SP balance on all returns, including interrupts. Code that modifies operands needs writable storage, safe re-entry and no interrupt observing a partial update. Do not borrow SP while an interrupt or call can use it without a proven restoration strategy.
5. Compare observed output and counter deltas on matched complete paths per `vector-performance`. Retain byte and worst-case cycle deltas, rejected alternatives and reason. A faster kernel that misses a visible deadline or violates the memory budget is not a win.
