---
name: vector-fdd
description: "Inspect Vector-06C boot floppy geometry, disk packing, room overlays, loading delays and LZU5 tradeoffs."
x-omp-provenance:
  generator: manage_skill
  created: 2026-12-19T11:26:39.719Z
  updated: 2026-12-19T11:26:39.719Z
  sessions:
    - 01a28d39-e4c1-72fb-a46e-bd4add87520d
  projects:
    - /home/alex/Syncthing/projects/Mine/prince-vector06c
---

# Vector floppy workflow

1. Identify the actual layout from the builder and loader: raw or filesystem, cylinders, sides, sector numbering, interleave, sector size and reserved ranges. Do not infer CP/M from `.fdd` or choose a formatter from file length alone. Record hash and size; work on a disposable copy. Use `vector-toolchain` for the distinction between ROM entry and disk boot.
2. Map each block from loader coordinates to image offsets and destination RAM/EDD. Reconcile boot area, code, payload, indexes, padding and slack. Verify first/last sector, head and cylinder boundaries, absent entry and oversized group. Compare exact loaded bytes before first use. Check cold boot, revisit, restart, and stale overlay tails with a smaller replacement.
3. For compression compare raw, grouped and individually addressable streams. Include decoder, probability tables, position indices, temporary buffers, alignment, decompression destination and any writable-code requirements. For LZU5 record the precise packer revision, verify host round-trip and compare target output independently. An archival compression ratio is not a loader benchmark.
4. Measure seeking, read, unpack, transfer, first visible frame and first accepted input separately. Trace reads during active interaction and compare against project policy. For write tests use a fresh copy; verify neighboring sectors, interrupted writes, write protection and persistence after a new process. Verify the source hash again. Report usable capacity and worst pause, not just free sectors.

Reference cases: `retro_files/vector06c/bootloaders/`, `testdisk/` and `bad_sector_finder/` under the same archive. Do not run write diagnostics against a valuable image.
