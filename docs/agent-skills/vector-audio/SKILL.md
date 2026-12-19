---
name: vector-audio
description: "Investigate Vector-06C VI53 timer effects or optional AY playback, chip isolation and nonblocking audio budgets."
x-omp-provenance:
  generator: manage_skill
  created: 2026-12-19T11:26:39.719Z
  updated: 2026-12-19T11:26:39.719Z
  sessions:
    - 01a28d39-e4c1-72fb-a46e-bd4add87520d
  projects:
    - /home/alex/Syncthing/projects/Mine/prince-vector06c
---

# Vector audio checks

1. Establish board and emulator configuration before assuming chip presence. The stock VI53 reference gives a 1.5 MHz input and reversed port order: 0Bh, 0Ah, 09h for counters 0, 1, 2 and 08h for control. Check actual ownership and mode before touching a channel. The technical description notes a scan erratum for the control port.
2. Test one bounded effect, silence and stop independently. Record port, value, cycle and duration; compare audible or captured output with the intended envelope. A write trace alone cannot certify sound. Cover simultaneous events, priority, repeated redraw, interrupted effects and restart. Keep playback nonblocking and measure CPU, IRQ, state bytes and input latency against the muted baseline.
3. For the AY interface used by the Terentyev test, 15h selects a register and 14h transfers data. Do not assume every expansion uses the same wiring or that emulator support proves hardware presence. Compare absent/present configurations, channel state after stop, pause/resume, transition cleanup and coexistence with VI53. Check provenance and permission for music assets independently of format compatibility.
4. Report exact device path and configuration, observed output and worst cadence under load. Distinguish emulator-only evidence and unavailable audio capture from a successful sound test. Follow project policy on absent hardware.

Sources: `retro_files/vector06c/vector_06c_to/README.md` (timer and erratum), `retro_files/vector06c/testay_terentyev/README.md` (AY port convention), `retro_files/vector06c/protracker/` (format and player examples).
