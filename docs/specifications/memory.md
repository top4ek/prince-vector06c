# Prince of Persia for Vector-06C — memory and EDD layout

## Purpose and scope

This specification defines the 64 KiB CPU address map, the use of the 256 KiB EDD, RAM/stack budgets, bank-switching rules and overlay policy for the stock Vector-06C configuration: KR580VM80A (8080-compatible CPU), 64 KiB RAM, one 256 KiB EDD and one floppy drive. It covers the memory consequences of the audited current engine and the obligations for future extensions. Disk cylinder allocation is detailed in `storage.md`; timing and cadence in `performance.md`; system boundaries in `architecture.md`.

## Audited baseline (2026-12-19)

Audited tree: commit `75dc771`, tracked `prince.fdd` SHA-256 `8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d`, ROM image 12,673 bytes (`build/prototype.rom`).

### CPU address space

The `8000h`–`FFFFh` range is a single 32 KiB window: normally VRAM, or one selected 32 KiB EDD bank when the bank register is written. The EDD banks are not eight simultaneously visible address ranges.

| Address range | Size | Owner / contents | Lifetime and access |
|---|---:|---|---|
| `0000`–`0037` | 56 B | Low-memory/system area | System/reserved; not game data |
| `0038`–`003F` | 8 B | IRQ vector to `on_retrace` | Installed at game start; persistent |
| `0040`–`0047` | 8 B | Gap before resident loader | Reserved |
| `0048`–`00FF` | 184 B max | Resident FDD loader from `src/boot.asm` / `src/fdd.inc` | Used at cold boot and room loads |
| `0100`–`3280` | 12,673 B | Resident game executable, tables and variables (`program_end = 3281h`) | Persistent; hot paths stay in RAM |
| `3281`–`3C7B` | 2,555 B | Executable headroom up to build-enforced limit | Currently unused; not a hardware limit |
| `3C7C`–`3CFF` | 132 B | Persistent world object state (`world_guard_state = world_mask - world_object_bytes`) | Reset on new attempt; persists across rooms in one attempt |
| `3D00`–`5CFF` | 8,192 B | `world_mask`: decoded coverage (32 columns × 256 rows) | Clear and decode on entry; update for gates and read during clipping |
| `5D00`–`5EFF` | 512 B | Dirty/copy workspace reserved by the build (`dirty_now = scratch - 512`) | Per pose/commit; reset as needed |
| `5F00`–`7EFF` | 8,192 B | `scratch`: staged background and coverage streams, then two-plane composition strip | Reuse for composition only after both streams have been consumed |
| `7F00`–`7FFF` | 256 B | Stack reserve; `SP` initialized to `8000h` and grows downward | Whole run; build leaves 256 B |
| `8000`–`FFFF` | 32,768 B | Memory-mapped window: VRAM (default) or one selected EDD bank | Switched per access; restore VRAM before returning to normal rendering |

Within the 512 B dirty workspace, current labels use 192 B: `dirty_now` (64 B), `dirty_previous` (64 B) and `copy_spans` (64 B) for 32 byte columns; 320 B remain unaddressed inside the conservative reservation. The executable limit is computed by `tools/build.py` as `size + 0x100 <= scratch - reserved`, where for WORLD `reserved = 0x2000 + 512 + 132 = 8,836 B`; therefore maximum executable size is 15,228 B and current headroom is **2,555 B**. This is a current-layout limit, not a hardware limit.

**M1-RES10 (#85) supersedes the audited RAM addresses above.** Keep one page for the three 64-byte tables at `5E00`, `5E40`, `5E80`. The final 64 bytes preserve page alignment for coverage addressing. Coverage now occupies `[3E00,5E00)` and attempt state `[3D7C,3E00)`. The resident ceiling rises to 15,484 bytes (+256); the 12,673-byte image leaves 2,811 bytes. Staging, the full stack reserve and bank assignments do not move. The resource report reads the assembled addresses so historical comparisons retain their original ceilings.

### Current EDD usage

One 256 KiB EDD provides four ordinary 32 KiB windows and four stack-only 32 KiB windows on the audited emulator. The current disk initializes only `E0`–`E3` (131,072 B). The [window decision](#m0-res05--edd-window-decision) separates device capacity from product headroom.

| Bank | Contents (current default world build) | Used bytes | Free bytes |
|---|---|---:|---:|
| `E0` | Phase 0 payload (27,916 B, padded to 256 B) at `8000h` | 28,160 (payload) | 4,608 |
| `E1` | Phase 1 payload (25,203 B, padded) at `8000h` | 25,344 (payload) | 7,424 |
| `E2` | Phase 2 payload (28,686 B, padded) at `8000h`; `LEVEL1` terrain 720 B at `F100h`; overlap/support tables 175 B at `F3D0h` | 29,823 | 2,945 |
| `E3` | Phase 3 payload (28,336 B, padded) at `8000h`; shared room-overlay slot 4,096 B at `EF00h`–`FEFFh` | 32,512 | 256 |
| Total used | | 115,839 | **15,233** |

Notes:
- Free bytes are fragmented per bank; they are not one contiguous allocation pool. Bank `E3` has only 256 B free and its 4 KiB overlay slot is reserved for one room overlay at a time, not simultaneous per-room storage.
- The shared slot is loaded at room entry from the room's FDD cylinder. Room 5 currently has the largest overlay: 3,590 nonzero bytes across 4 sectors, which is why the slot is 4,096 B. Current room overlay code is executed from this EDD slot; hot rendering and input paths remain in RAM.
- The current EDD preload is filled at build time; uninitialized tails must not be relied on. Build prints per-source placement and free bytes per bank, but no checked-in machine-readable manifest exists yet.

### Current stack and interrupt context

- The build reserves 256 B at `7F00h`–`7FFFh`; the measured high-water mark for the replayed cold boot, room 21 → 5 transfer, repeated hanging and guard encounter is 28 B (`SP = 7FE4h`), leaving 228 B above the reserve floor, with steady return `SP = 8000h` ([M0-AUD03](../audits/M0-AUD03-stack-high-water.md)). The reserve is an allocation confirmed for those measured paths, not a proof for unexecuted paths.
- `world_load_mask` clears the coverage mask by temporarily moving `SP` to the end of the mask (`world_mask + 8192`), then restoring it; `world_stage_room` disables interrupts while staging the room. The stack relocation is therefore only safe while interrupts are disabled and no call is active; this must remain an explicit invariant.
- FDD room staging and overlay loading occur only at room transitions, with interrupts disabled during staging; game control returns only after background, coverage, objects and overlay are ready.

## Requirements

### MEM-01 — Authoritative memory map
A build-derived or checked-in memory map must enumerate every region from `0000h` to `FFFFh` and every EDD bank with owner, address range, size, lifetime and initialization rule. The map must distinguish resident code, generated tables, persistent state, staging/mask, composition, dirty tracking, stack, VRAM/EDD window and overlay slot. Values must be checkable against the listing, build metadata and disk image rather than maintained only in prose.

### MEM-02 — Automated memory budget enforcement
The normal build and budget tooling must reject executable/workspace overlap and any region exceeding its declared capacity. The report must state executable size, current layout limit and headroom, stack reserve, each EDD bank's used/free bytes (or explicit unverified status), and any change relative to the chosen baseline. Passing the build must never depend on an outdated hard-coded figure; the limit must come from the active layout.

### MEM-03 — Measured stack budget
The 256 B stack reserve is a budget until measured. Representative and worst-case gameplay scenarios must measure maximum stack depth (minimum SP) with a documented method and margin. Stack growth must not overlap the composition scratch or VRAM/EDD window. Any routine that temporarily relocates SP must run with interrupts disabled, perform no calls while relocated, and restore SP before returning.

### MEM-04 — EDD mapping contract and interrupt safety
Each EDD bank switch must be traced to an owner scope. Routines must restore the mapping expected by their caller and by the main render path before returning; code executing from an EDD bank must not unmap itself or be unmapped by an interrupt. The retrace handler must not depend on the caller's selected bank or change it without restoring it. Every switch and every execute-from-EDD/data-read path used by gameplay must be included in the timing budget.

#### M0-RES05 — EDD window decision

On v6emul `1.1.0.r0.g5db448a`, stock timing, one EDD, accept **131,072 B ordinary** and **131,072 B for interrupt-disabled stack transfers only**. These are disjoint halves of four pages, not eight ordinary banks. Physical hardware remains unverified. Addresses, selectors and tags below are hexadecimal; the tag is the first word of each window.

| Window | Page | Port 10h | CPU range | Tag | Accepted access | Word round trip (cc) | Six-byte call (cc) |
|---|---:|---|---|---|---|---:|---|
| E0 | 0 | E0 | 8000–FFFF | A050 | Ordinary | 76 | 100 direct / 220 copied |
| E1 | 1 | E1 | 8000–FFFF | A151 | Ordinary | 76 | 100 direct / 220 copied |
| E2 | 2 | E2 | 8000–FFFF | A252 | Ordinary | 76 | 100 direct / 220 copied |
| E3 | 3 | E3 | 8000–FFFF | A353 | Ordinary | 76 | 100 direct / 220 copied |
| E4 | 0 | 10 | 0000–7FFF | A454 | Stack, DI only | 88 | 220 copied only |
| E5 | 1 | 14 | 0000–7FFF | A555 | Stack, DI only | 88 | 220 copied only |
| E6 | 2 | 18 | 0000–7FFF | A656 | Stack, DI only | 88 | 220 copied only |
| E7 | 3 | 1C | 0000–7FFF | A757 | Stack, DI only | 88 | 220 copied only |

- [Independence](../audits/M0-AUD07-edd-windows.md): five words per window survived reverse and shuffled reads (80/80), including both ends. No alias in 28 pairs; all other device bytes unchanged. This samples address lines, not an exhaustive hardware test.
- [Interrupts](../audits/M0-AUD08-edd-irq.md): from mapping 00 and SP 8000, select/restore cost 20/16 cc. SHLD/LHLD cost 20/20; PUSH/POP cost 16/12 plus 24 for SP changes. DI and EI cost 4 each outside the totals. Ordinary data survived retrace. **Exclude interruptible stack access**: despite correct reads, IRQ saves changed 3FFC–3FFF on every stack page. Disable interrupts before selection, make no calls, restore mapping and real SP before restoring interrupt policy.
- [Execution](../audits/M0-AUD09-edd-execution.md): under DI, all twelve calls returned correctly. **Exclude direct execution from E4–E7**: fetch at 4000 followed RAM. Copy first, restore, then call. The six-byte copy needs a separate live RAM destination; the probe's 5000 overlaps the WORLD mask. Neither the leaf costs nor the data IRQ test qualify interruptible execution or long transfers.

[Current ownership](../audits/M0-AUD06-edd.md) remains 115,839 B allocated plus 15,233 B fragmented tails (largest 7,424 B in E1). E4–E7 have no product owner or initialization; treat contents as undefined at boot and restart. Require an explicit writer, lifetime and measured interrupt-off interval before assigning data. Credit **zero additional product RAM, executable space, disk savings or preload** to the [campaign projection](../audits/M0-AUD12-capacity.md).

### MEM-05 — Full 256 KiB EDD verification before use
Before any upper-half EDD capacity (banks `E4`–`E7`, 128 KiB) is counted as available, its access mechanism must be verified for all banks: distinct read/write data, no unintended mirroring, retention across switches, bank-select cost, data-read cost, instruction-execution behavior and interrupt compatibility. Emulator results must be recorded with method and version; physical hardware remains unverified until tested. If a bank or mode is not proven, it remains uncounted and unavailable for planning headroom.

### MEM-06 — Overlay and FDD access policy
Hot gameplay paths, input handling and interrupt-sensitive code remain in RAM. Code or data moved to an FDD-loaded overlay or EDD slot may be entered only at a natural pause (cold start, room transition, explicit menu/ending pause, restart) and never during a controlled movement, jump, fall, combat action or visible object animation. Overlay entry/exit must restore mappings and initialize state so cold boot, room revisit, room change and restart work without residual data. Any code overlay (including future end-screen/interlude candidates) must be measured in its real context; future code is not counted as current executable-headroom gain.

### MEM-07 — Layout revision after audit
After the M0 audit, implement the lowest-risk memory/EDD layout revision needed to provide measurable executable-code headroom and/or validated overlay capacity. Before/after reports must give exact addresses, sizes, headroom, stack high-water, EDD occupancy and disk regions. Candidate changes include reclaiming measured waste, relocating cold code/data to a verified overlay or EDD slot, or tightening conservative reservations; rejected alternatives must record the measurement or hardware restriction that rejected them. A layout change must preserve cold boot from one disk, one EDD, no in-action FDD reads and Level 1 regressions.

### MEM-08 — Lifetime and reuse correctness
Memory may be reused only when the previous lifetime has ended and the new user initializes it. Draw the background before decoding coverage into the separate mask. Keep staged coverage intact until decoding finishes. Reset dirty bounds and composition scratch per pose/room as required; invalidate and reinitialize room-local object and patch caches on entry and Ctrl+Down restart. Never assume the overlay belongs to the new room before loading it or verifying absence. See the [working-set audit](../audits/M0-AUD04-working-sets.md).

### MEM-09 — Budget evidence for every memory-affecting change
Every PR that changes executable size, tables, stack usage, EDD contents, overlay slot size or RAM buffers must include before/after bytes and addresses, build limit/headroom, affected lifetimes, and the comparable ROM/EDD/FDD report. A reduction in one region cannot hide an overflow or new alias in another. Report the actual `prince.fdd` SHA-256 when the playable image changes.

## M0 assessment versus contingent changes

**M0 — audit, measurement and tooling (no gameplay or layout behavior change):**
- Produce the complete map and manifest, audit the active regions and stack usage, and add the layout checker (M0-RES04).
- Verify full EDD access, switch/execute/copy costs and interrupt behavior (M0-RES05).
- Audit the existing shared room-overlay lifecycle, execution from EDD, cold boot/restart and bank restores (M0-RES06).

**Contingent — implementation only after evidence:**
- Reclaim/relocate/reorganize layout regions, tighten reservations, move cold code to an overlay, or adopt a future code-overlay mechanism only where the audit shows a measurable gain within one-disk/one-EDD and cadence constraints (M1-RES10; later implementation issues). Keeping the current layout is acceptable if measured headroom and overlay capacity meet the requirements.
- Do not use the upper EDD half in the product before MEM-05 is satisfied; do not add a second EDD or floppy as a memory workaround without explicit owner approval and storage evidence (`storage.md` STOR-07).

## Out of scope

Choosing gameplay/visual behavior, defining disk compression algorithms or FDD cylinder layout changes (owned by `storage.md` and storage issues), setting frame-rate targets or animation timing (owned by `performance.md`), publication/backlog policy, and real-hardware validation.

## Verification

- Build and generated listing/disk metadata are compared against the memory map, including exact addresses and sizes; the build fails on artificial overlap/overflow.
- Representative emulator scenarios measure stack high-water and EDD/FDD access paths; cold boot, room entry/revisit and restart are exercised from the built disk.
- Every memory-affecting PR supplies before/after bytes, SHA-256, stack/EDD/FDD budget output and affected tests. Hardware-only claims are marked unverified.
