# M0-AUD03 — Measured stack high-water mark

**Ticket:** #34 (`M0-AUD03`)  
**Requirement:** [memory.md](../specifications/memory.md) MEM-03  
**Recorded:** 2026-12-19  
**Decision:** Retain the existing 256-byte stack reserve. In the four replayed scenarios the lowest normal `SP` is `7FE4h` (28 bytes below the `8000h` stack top), leaving **228 bytes** above the `7F00h` reserve floor and 0 bytes of drift at the steady return to the main-loop `HLT`. The temporary stack relocation in `world_load_mask` reaches `3D00h`, exactly the bottom of `world_mask`, with interrupts disabled and no nested call, then restores the caller's `SP`. No production layout or gameplay code changed in this ticket.

## Audited baseline and environment

- Audited tree: `d8a5ca1d896cbdd462e4cf50bfb6937f9ca8b0eed29c698e14fd249489cbc431` (`origin/main`, identical game/disk bytes to the `75dc771` / `cc89790` baseline selected in [M0-AUD01](M0-AUD01-integration-baseline.md)).
- Disk: `prince.fdd`, 819,200 bytes, SHA-256 `8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d`.
- Listing: `build/prototype.lst`, SHA-256 `bc1edcee0832fefe2f0d5f5f47bac775f063cbe13f634d30275f2088352f16b4`; resident ROM SHA-256 `8c02693b36e26c6aed0e79166938044d623cb02625f743343805810a4522f9c1`.
- Emulator: `v6emul` `1.1.0.r0.g5db448a`; boot ROM `/usr/share/v6emul/boot/boots.bin`, SHA-256 `cb5a7173f4a6abbd34721eba42b13914e653720daa89f370201716983ca97d6c`.
- Stock timing, one EDD, one isolated disk copy, emulator-only evidence; physical hardware remains unverified.
- Layout constants from the paired listing/specification: stack top `8000h`, stack reserve `7F00h`–`7FFFh` (256 B), `world_mask` `3D00h`–`5CFFh` (`world_mask_size = 8192`), relocation region `3D00h`–`5D00h`, relocation code `world_load_mask` `3230h`–`world_decode_mask_col` `3262h`.

## Method

[`tools/measure_stack.py`](../../tools/measure_stack.py) launches the unmodified built disk in `v6emul` and attaches the debugger before resetting the machine. A Lua script is scheduled on every instruction while the emulator executes measured frames through IPC command `8` (`EXECUTE_FRAME`, which runs the debug callback). After each instruction the script reads `GetSP` and `GetPC` and keeps the lowest values in two buckets:

- **Normal stack:** every observed `SP` from `0001h` to `8000h` except the relocation bucket.
- **Relocation:** `PC` inside the `world_load_mask` code range and `SP <= 5D00h` (the mask end). This separates the intentional `world_load_mask` relocation from the real stack.

The minimum is published as a retained overlay after each change and read only at the end of a measured scenario. A second inactive Lua script resets the minima between scenarios without touching emulated state. The observer records post-instruction `SP`; every 8080 stack-changing instruction (`PUSH`, `CALL`, interrupt/RST entry, `LXI SP`, `XTHL`) is visible at the following instruction boundary, including the retrace interrupt handler.

After each scenario the emulator steps to the main-loop `HLT` (`pace_wait + 1`) and reads `GET_REGS`; this gives the steady return `SP` to compare against the peak depth. Staging writes only the initial room/row/position/facing inputs used by the existing acceptance drivers; movement, hanging, doorway crossing and guard actions are driven by real key edges. Frames without the observer (the 400-frame startup boot for later scenarios) use command `50` (`RUN_HEADLESS`) and therefore do not contribute Lua samples.

The measured scenarios are:

1. **`cold_boot`** — reset through the boot ROM, 140 loader frames, RESTART, 400 startup frames.
2. **`room_transition`** — the existing `tests/room_entry.py` room 21 → 5 crossing, including the room load, `world_load_mask` relocation and landing.
3. **`repeated_hang`** — sustained Shift-held hang at the room 2 → 6 seam, release to fall, then three grab / pull-up cycles on the same seam (the same paths used by `tests/test_world_stack.py`).
4. **`guard_encounter`** — the room 3 guard encounter from `tests/test_world_hazards.py`: enter the guard room through the doorway, approach, and take the first guard strike.

## Results

All values are hexadecimal `SP`; depth is `8000h − SP`. Margin is `SP − 7F00h` (bytes remaining above the reserve floor).

| Scenario | Measured frames | Normal min `SP` | Depth (B) | Margin (B) | Relocation min `SP` | Steady `SP` at `HLT` | Drift (B) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `cold_boot` | 540 | `7FE8` | 24 | 232 | `3D00` | `8000` | 0 |
| `room_transition` | 248 | `7FE4` | 28 | 228 | `3D00` | `8000` | 0 |
| `repeated_hang` | 827 | `7FE4` | 28 | 228 | `3D00` | `8000` | 0 |
| `guard_encounter` | 135 | `7FE4` | 28 | 228 | `3D00` | `8000` | 0 |

- Worst normal stack use: **28 bytes** (`SP = 7FE4h`), **228 bytes** of unused reserve remain above the `7F00h` floor.
- The deepest recorded normal contexts include the retrace interrupt handler (`PC 0339h`, immediately after `on_retrace`'s `push b`) and the `world_probe_tile` / `world_cell_index` chain (`PC 1F96h`). Both reach `7FE4h`; interrupts are therefore included in the bound, not inferred separately.
- `repeated_hang` returns to `SP = 8000h` after the sustained hang and after each of the three grab/pull-up cycles; there is no accumulating return address or drift.
- The room transfer and guard encounter also end at `SP = 8000h`; the three recorded hang cycles are all `8000h`.
- Relocation reaches `SP = 3D00h` at `PC 324Ch` inside `world_load_mask`. That is exactly `world_mask` start after 4096 word pushes clear the 8192-byte mask. The region used (`3D00h`–`5CFFh`) is the mask itself, not the dirty workspace (`5D00h`–`5EFFh`), composition scratch (`5F00h`–`7EFFh`) or stack reserve (`7F00h`–`7FFFh`). `world_stage_room` enters this state with `DI`; the loop makes no calls while `SP` is relocated and `SPHL` restores the saved caller `SP` before returning. The observer found no normal sample below `7FE4h`, so no relocation leaked into the normal stack bucket.

## Decision and limits

**Decision:** The current 256-byte stack reserve is sufficient for the measured cold boot, heaviest observed room transfer, repeated hanging and guard encounter with **228 bytes of margin**. Keep the layout unchanged; no stack-related production code change is requested by this audit. The 28-byte high-water mark is a measured fact for these paths, not a proof for unexecuted future code; any new high-depth call chain or interrupt-context addition must be re-measured and MEM-03 re-checked. Results are emulator-only and use one stock machine configuration.

## Reproduction

From the repository root, after `python -m tools.build`:

```sh
xvfb-run -a python -m tools.measure_stack --output build/stack.json
# or one scenario:
xvfb-run -a python -m tools.measure_stack --scenario repeated_hang \
  --output build/stack-hang.json
```

The report contains provenance hashes, emulator version, relocation bounds, per-scenario minima (`normal_min_sp`, `normal_pc`, `relocated_min_sp`, `relocated_pc`), depth/margin and steady `SP`. Re-running the same command is deterministic and produces byte-identical JSON for the same disk, listing, boot ROM and emulator.
