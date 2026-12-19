---
name: vector-rendering
description: "Diagnose Vector-06C bitplanes, screen addressing, scroll, palette timing and sprite composition."
x-omp-provenance:
  generator: manage_skill
  created: 2026-12-19T11:26:39.719Z
  updated: 2026-12-19T11:26:39.719Z
  sessions:
    - 01a28d39-e4c1-72fb-a46e-bd4add87520d
  projects:
    - /home/alex/Syncthing/projects/Mine/prince-vector06c
---

# Vector display

1. Record display mode, scroll latch, physical plane contents, palette and capture mode. For 256×256 unscrolled pixels use byte offset `(x >> 3) * 256 + (255 - y)`. For a different scroll start use `(start - y) & 255` for the low byte. Plane weights 1, 2, 4, 8 correspond to E000h, C000h, A000h, 8000h. Check x=7→8, y=0→255 and partial bytes. Do not apply this color formula to 512×256: even and odd pixels use separate plane pairs.
2. Test an isolated bit in each plane. Compare physical memory, logical color index and final pixel separately. A CPU window mapped over screen addresses need not change the displayed RAM. Capture both border and playfield when diagnosing raster or palette timing.
3. For stale pixels compare background-only, before overlap, maximum overlap and after departure. Track changed bounds of both the old and new object; check opacity separately from color zero. Exercise all eight horizontal alignments, clipped edges, mirrored assets and simultaneous foreground changes. A debug buffer is not proof of final display.
4. Check palette writes against the actual scan position, restore prior palette after effects and compare consecutive frames. Benchmark whole redraw and changed regions on identical input. Report bytes touched, worst update interval and visible differences. Keep original artwork and masks as source, generated planes as outputs.

References: `retro_files/vector06c/vector_06c_to/README.md` (raster and plane tables) and https://github.com/top4ek/retro_files/tree/main/vector06c/fast_pal_prog (palette timing example, not a universal hardware guarantee).
