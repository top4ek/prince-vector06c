# Prince of Persia for Vector-06C — architecture

## Purpose and scope

This specification defines the system structure, build/runtime boundaries, data ownership and extension seams for the existing Vector-06C port. It is an architecture specification, not a gameplay rulebook. Physics, contacts, input meanings, presentation and campaign content are specified elsewhere; this document defines how those rules are hosted, generated, loaded and observed.

The requirements apply to the full game. The current implementation is a Level 1 implementation with 24 rooms and is the starting point, not a claim that the architecture is finished. A full rewrite is permitted only when measurement justifies it; incremental changes are the default.

## Audited baseline (2026-12-19)

Audited tree: commit `75dc771` (`Stream room drawing code and object graphics from FDD into a shared EDD slot`) and tracked `prince.fdd` SHA-256 `8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d`.

### Offline build path

```
apple2 reference sources + assets/*.png
        │
        ├── tools/level1.py      LEVEL1 map, room records, support spans, object patches
        ├── tools/art_source.py  editable PNG → planar artwork
        ├── tools/room_codec.py  background RLE/compressed screen stream
        │
        └── tools/build.py
              ├── build/scene.inc         runtime constants, pose tables, EDD metadata
              ├── build/room_code.inc     room overlay call sequences (split onto room cylinders)
              ├── build/shift.inc         precomputed shift tables when required
              ├── build/background.bin    non-world/probe background
              ├── build/gate.bin          probe gate artwork
              ├── build/health.bin        HUD markers
              ├── build/prototype.rom     assembled by v6asm from src/prototype.asm
              ├── build/prototype.lst     symbol/listing source for tests and audits
              └── prince.fdd              raw 819,200-byte boot disk
```

`tools/export_art.py` is an auditing/export helper and is not called by the normal build. `tools/measure_asset_banks.py` and `tools/measure_strike_refill.py` are measurement tools for specific asset/cache models, not build steps.

### Runtime structure

- `src/boot.asm` and `src/fdd.inc`: raw sector bootstrap, resident FDD reader copied below `0100h`, and cold-start loader. Cylinder 0 carries the system record and loader; the game executable starts at cylinder 1.
- `src/prototype.asm`: entry point, main loop and pose pacing, input sampling through the retrace IRQ, palette handling, room transition reveal, composition buffers, background commit and `copy_pose` scanout path.
- `src/prototype.asm` includes the world modules and generated tables:
  - `world_motion.inc`: player motion state, geometry queries and pose selection.
  - `world_objects.inc`: persistent object/combat state, guard state, patches and per-room state.
  - `world_patches.inc`: streaming object patch drawing and overlap corrections.
  - `world_loose.inc`: loose-floor state machine and frame contract.
  - `world_gate_mask.inc`, `world_seam.inc`, `world_patches_early.inc`: gate occlusion, seam handling and early patch support.
  - `world_room_io.inc`: FDD room staging, coverage-mask decode and shared room-overlay loading.
  - `fdd.inc`: raw sector commands and error halt.
- `build/room_code.inc` is linked with resident symbol addresses so room overlay code can call resident routines, then split from the image and stored on each room cylinder. At runtime it is executed from the shared EDD slot.

### Runtime data flow

1. Cold start: the boot loader reads the resident executable from cylinder 1 and the generated EDD preload from cylinder 4 into EDD banks `E0`–`E3`; the default game uses four 32 KiB banks (`preload_banks = 4`).
2. The main loop samples input at the retrace IRQ, decides the next pose, prepares the next scanout plan in RAM and waits for the selected 4- or 5-retrace slot.
3. During scanout, background/objects are restored/updated, the composed actor strips are copied to VRAM (`copy_pose`), and the previous dirty region is tracked. Rendering reads prepared EDD data by switching the `8000h`–`FFFFh` mapping and restoring VRAM when finished.
4. Room transition: palette is faded to black, background RLE and coverage for the room are read from its FDD cylinder into the staging area, the optional overlay (`room code + object patch graphics`) is read into one shared EDD slot, room objects are drawn and the palette is revealed.
5. Room overlay execution: `world_draw_objects` maps `world_overlay_bank`, calls the room's `world_overlay` routine in the shared slot, and restores VRAM mapping on return. `world_draw_patch_entry` and `world_patch_asset` temporarily switch between VRAM and overlay banks while streaming patch bytes.

### Known architectural seams and current limits

- The runtime is a single resident image plus generated tables and per-room overlays; there is no separate engine library or runtime loader framework.
- Current room overlay is already a measured code-overlay mechanism: drawing/object code is executed directly from the shared EDD slot, while hot paths remain in RAM. Its lifecycle and cost are audited by the M0 overlay issue, not assumed to be free on hardware.
- Memory and storage capacities are enforced in part by `tools/build.py` (ROM/workspace overlap, EDD fit, room cylinder fit, link size check); stack high-water and full per-region manifests are not automated yet.
- Some generated constants are duplicated or manually synchronized between build and assembly (for example overlay instruction-size validation in `tools/build.py`); each such boundary must be checked or replaced when layout changes.
- The default build uses Level 1 room data from `tools/level1.py` and `assets/`; later campaign content must use the same generation path and shared rules rather than room-number special cases.

## Requirements

### ARCH-01 — Authoritative source and generated artifacts
There must be one authoritative source for each runtime fact: editable artwork in `assets/`, Apple II reference data through `tools/level1.py`, build configuration in `tools/build.py`, and runtime logic in `src/`. Generated tables, room records, addresses and patch streams must be derived from those sources, not hand-edited independently. A changed source must rebuild all affected artifacts through the normal build.

### ARCH-02 — Reproducible build and layout validation
The normal build must be deterministic for identical inputs and tool versions. It must validate executable/workspace limits, EDD allocation, FDD region/sector bounds and generated overlay sizes before writing the playable image. An artifact that exceeds a declared capacity or disagrees with build-derived metadata must fail the build rather than produce a truncated or overlapping image.

### ARCH-03 — Explicit data ownership and lifetimes
Every runtime region must have an identified owner and lifetime: boot loader, resident code/tables, persistent world state, room staging/mask, composition buffers, dirty tracking, stack, VRAM and EDD banks. Reuse of an address is allowed only when lifetimes are proven disjoint (for example RLE staging followed by decoded coverage) and the region is initialized before use.

### ARCH-04 — Shared rules, data-driven levels, no room hacks
Shared engine mechanics must consume room/level data through the common room-record and event/object schema. Room-specific behavior may exist only as data (map, tile, event, support spans, artwork, generated patch streams), never as branches on a room number in shared mechanics. New rooms and later levels must use the same rules and build path.

### ARCH-05 — EDD mapping discipline and interrupt safety
Every EDD bank selection must have an owner scope. Routines that switch the `8000h`–`FFFFh` mapping must restore the required mapping before returning to a caller or executing code in another bank. The retrace interrupt handler must not depend on, corrupt or silently change the caller's EDD mapping. Code executing from an EDD window must not be unmapped by its own data accesses or by an interrupt. Only banks whose access and independence are proven are counted as usable.

### ARCH-06 — FDD boundary and room-load lifecycle
FDD reads are allowed at cold boot, room entry/exit transitions and other natural pauses, never during a controlled movement, jump, fall, combat action or visible object animation. Loading a room must produce a defined state for background, coverage, object overlays and patch caches before control returns to gameplay. A room revisit, cold start and Ctrl+Down restart must initialize all lifetime-limited state rather than depend on leftovers from the previous room or attempt.

### ARCH-07 — Diagnostic seam without bypassing the game
Tests and diagnostic tools must observe the same built disk, boot path, real input and visible output used by the player. They may read memory and symbols for diagnosis and may stage initial coordinates through the documented test seam, but must not replace the behavior under test by writing its result state. Shared replay, frame capture and timing instrumentation must live under `tools/` and be reusable by tests and future PR checks rather than copied into each test.

### ARCH-08 — Measured evolution and replacement
Architecture changes, optimizations and subsystem replacements (including a partial or full rewrite) must be justified by comparable measurements and acceptance evidence: cold boot from one disk and one EDD, no in-action FDD reads, no new missed pose deadlines, and passing Level 1 regressions. Hot paths remain in RAM unless a measured design proves an EDD/RAM alternative meets the same deadlines. An unmeasured change is not accepted merely because it reduces one size or simplifies one snapshot.

## M0 assessment versus contingent changes

**M0 (audit and diagnostic tooling; no gameplay behavior changes):**
- Produce the source-to-artifact and runtime-to-screen traceability map and confirm the contracts above against the current tree (M0-RES01).
- Build reusable replay/capture and actual-game profiling tools (M0-RES02, M0-RES03).
- Produce the authoritative memory/EDD/FDD manifest and audit current overlay execution and cold-boot/restart lifecycle (M0-RES04, M0-RES06).
- Investigate full EDD access and storage compression feasibility before any capacity claim (M0-RES05, M0-RES07).

**Contingent / implementation changes (only after M0 evidence):**
- Split or extract module/data interfaces, replace duplicated build constants, or reorganize generated tables only where the audit or a measured optimization requires it (M1-RES10 and later implementation issues).
- Keep the current resident + shared-overlay architecture if audits show it meets budgets; a rewrite is not mandatory. No future end-screen or campaign overlay code may be counted as current headroom before it exists and is measured.

## Out of scope

Gameplay rules, input mapping, visual/art direction, campaign content, publication of documents/issues, and hardware validation beyond the agreed emulator stage. Those belong to their domain specifications and milestones.

## Verification

Architecture compliance is reviewed against this document and the audited source tree. Concrete checks are listed in `memory.md`, `storage.md` and `performance.md`; implementation issues cite the relevant requirement IDs and must supply file/symbol references, build/disk hashes and measured evidence where applicable.
