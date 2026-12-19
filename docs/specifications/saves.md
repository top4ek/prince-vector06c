# Persistent Progress and Between-Level Saves

**Decision boundary:** persistence between levels, integrity protection, recovery of time and player state, and late delivery are agreed. Automatic checkpointing and two alternating records below are proposed defaults for review, contingent on writable-media evidence. They are not prior owner decisions.

## Problem Statement

The current port has no persistent progress: progress, health and timer exist only in RAM and are lost on reset/power-off. The Apple II reference saves a small record between levels and loads it to resume at the start of the saved level with saved strength and timer. The port must provide portable between-level saves on a stock Vector-06C with one floppy, without corrupting game data or consuming timer time, and must reject damaged or incompatible save data safely. Implementing saves is explicitly scheduled at the end of implementation, after the full game works.

## Solution

Define a small versioned, checksummed save record containing the campaign level identifier, exact remaining global timer state, player health and persistent campaign state. Store two alternating slots in a reserved area of the same writable game disk so an interrupted write leaves the previous valid save intact. Validate everything before applying any state; treat absent, corrupt or unsupported saves as unavailable with a clear message. Integrate automatic saves at between-level boundaries and a Continue entry on the Title/Defeat/Time Up screens. No mid-level save, no volatile-only persistence, no second disk and no emulator/library dependence outside the Vector hardware.

## Requirements

### REQ-SV-001 — Scope and implementation timing

Persistent progress SHALL be saved automatically at between-level boundaries only; saving mid-level (position, room/guard/object state, transient room flags) is NOT required. Saving SHALL persist across power-off and cold boot on the same disk medium. Implementation belongs to the late persistence milestone (M6) after the campaign works; no save functionality is required for Gate 1 or the core presentation milestone.

### REQ-SV-002 — Save record fields and format

The save record SHALL be a documented binary structure with at least:

- a format magic/identifier and format version,
- a generation/sequence counter for selecting the newest valid slot,
- a payload length or fixed record size with reserved zero bytes,
- the saved campaign boundary level identifier/index, validated against the campaign's known level set,
- the remaining global timer state with exact precision equivalent to the Apple II `FrameCount` / current 60×725-frame counter structure (16-bit remaining frames or equivalent documented fields), validated within the legal range for an alive attempt,
- the Prince's health/hit points (and max strength if the campaign model tracks it), validated to the legal range,
- persistent campaign state required across levels (persistent flags, inventory/sword possession or other fields defined by the campaign state model; transient room/guard/object state is excluded),
- a checksum (for example CRC-16, documented polynomial/coverage) over the protected bytes.

All multi-byte fields SHALL have a documented byte order. The record SHALL include only deterministic state; on load a level starts from its initial state with saved health/inventory/timer/persistent flags applied. The build/tooling SHALL document the exact byte layout and update the disk map.

### REQ-SV-003 — Validation and corruption handling

Before applying any save state, the loader SHALL validate magic, version, length, checksum, level range, timer range, health range and reserved/flag constraints. A record failing any check SHALL be rejected as a whole; no partial fields SHALL be loaded into gameplay state.

An unsupported/newer version SHALL be reported as unsupported (not silently treated as the current version) and SHALL NOT be overwritten automatically. Corrupt data SHALL NOT crash, hang or corrupt game state. If no valid slot exists, Continue SHALL be unavailable and the Title/game flow SHALL still work; if corruption is discovered on load, the game SHALL show a localized message and return to the Title/Defeat/Time Up flow with no state change.

### REQ-SV-004 — Persistent two-slot storage and atomic update

The game SHALL reserve two save slots in a fixed, documented area of the game floppy outside all game code, EDD preload, room and overlay data. Updating a save SHALL write the next generation into the alternate slot, read it back and verify its bytes/checksum, and only then treat it as the newest valid save. If writing or verification fails (write-protect, missing disk, I/O error, power loss simulation), the previously valid slot SHALL remain intact and loadable.

Disk write/read routines SHALL have bounded retries/timeouts and a failure return; they SHALL NOT hang in an infinite loop or overwrite game sectors. Saving and loading SHALL occur only at natural pauses (level boundary, Title/Startup, Defeat/Time Up menu, Pause menu for Continue) and SHALL NOT occur during controlled gameplay actions. The save/load operation SHALL NOT decrement the global timer, and its measured duration SHALL be reported.

### REQ-SV-005 — Floppy write feasibility and no unauthorized alternatives

Before relying on persistent storage, the implementation SHALL verify the Vector-06C floppy controller write capability in the emulator (the current `src/fdd.inc` has read/seek only; no write routine exists). The issue SHALL either produce a verified sector write/readback path on the single disk image or record a measured negative result and escalate for a decision. Volatile EDD/RAM SHALL NOT be presented as persistent saving; extra disks are not approved without explicit owner approval; alternative storage requires approval.

### REQ-SV-006 — Save points, autosave and New Game rules

On successful completion of any non-final level, the game SHALL write a boundary save representing entry into the next level (with the current remaining global timer, current health as carried by campaign rules, and persistent campaign state) at the natural pause between levels, before any next-level interlude/gameplay. Final-level completion, defeat, Time Up, Pause Main Menu, Restart Level and in-level activity SHALL NOT write a save.

If a boundary save write fails, the game SHALL inform the player, keep the old valid save intact, and continue to the next level without hanging. New Game SHALL start a fresh attempt in memory without immediately deleting or overwriting the existing save; the existing save remains available to Continue until the first successful boundary save of the new run overwrites it. Restart Level SHALL NOT modify the save.

### REQ-SV-007 — Continue flow and screen integration

The Title screen (`interface.md`) SHALL show Continue only when at least one valid save slot exists. Selecting Continue SHALL load the newest valid save, restore the saved timer, health and persistent campaign state, and start the saved level from its initial room/object/guard state. Intro and pre-level interludes SHALL NOT replay on Continue (`cinematics.md` REQ-CN-012). Defeat and Time Up screens SHALL offer Continue only when a valid save exists; Continue loads the same latest save.

After a save load error the interface SHALL report the error and disable/withhold Continue until a valid save exists; no partial load SHALL alter the game. Loading SHALL not consume timer time, and `README.md` plus the controls/behavior docs SHALL describe Continue and automatic between-level saving.

### REQ-SV-008 — Timer and state round-trip integrity

Save serialization and load SHALL preserve the exact remaining timer state, including internal sub-minute counters, so that the displayed remaining minutes and the number of remaining committed gameplay poses before Time Up are unchanged across save→load cycles (zero timing drift). Repeated save/load cycles SHALL remain exact. Loading SHALL restore health and persistent flags exactly; level initial state SHALL be deterministic and independent of the save write/load path. Save operations SHALL never advance gameplay or decrement timer frames.

### REQ-SV-009 — Documentation, tooling and evidence

The disk map, save layout, slot locations, checksum definition, validation rules and test/emulator commands SHALL be documented in the repository (`README.md`/`docs/` and build tooling as appropriate). Tests or diagnostics SHALL live under `tests/`/`tools/` with reproducible commands; periodic verified playable disks SHALL include the save-capable build and be refreshed the product contract. No game data sectors or room loads may regress.

## Testing Decisions

- **Seam**: built `prince.fdd` and modified copy images in `v6emul`, booting through the normal boot ROM, with real keys for Continue/New Game/level transitions; diagnostics may inspect memory and disk files. For focused load tests, pre-seed a valid/invalid save record into a copy of the disk image; for save tests, complete or stage the level-complete boundary through real exit flow where feasible.
- **Format/validation tests**: roundtrip every legal boundary state (levels across campaign, timer boundaries including 60 min and 1 minute/sub-minute counters, health values, persistent flags); reject bad magic, bad checksum, wrong/unknown version, truncated length, out-of-range level/time/health, unexpected reserved bytes; confirm no state is mutated on rejection.
- **Disk integrity**: compare all non-save sectors of the game image before/after saves with the baseline image; verify all 24+ room loads still work and no code/EDD/room data blocks overlap the save slots.
- **Persistence and atomicity**: save, cold boot the image in a fresh emulator process, verify Continue restores exact level/health/timer/flags; corrupt/truncate the newest slot and verify fallback to the older valid slot; simulate interrupted write during slot update; test write-protected/missing/faulty disk path returns an error without hanging or corrupting old save.
- **Timer integrity**: compare timer counters before save and immediately after load with zero drift; measure that save/load pauses and menu time do not decrement timer; verify restart after load preserves restored remaining time.
- **Flow**: title Continue hidden with no save/valid save; New Game doesn't delete old save until first boundary overwrite; death/time-up/main-menu don't write saves; Continue from defeat/time-up works; corrupt newest with no valid older hides/disables Continue with visible message.
- **Disk/budget/cadence**: verify saves read/write only at natural pauses (not during controlled actions), measure save/load duration and code/workspace/EDD/FDD cost, run the repository budget check, and ensure existing physics/cadence tests pass.
- **Owner review**: visible Continue/messages and save behavior confirmed in the emulator; physical hardware not available now.

## Out of Scope

- Mid-level save/restore of positions, room/guard/object state, animations or RNG.
- Save management UI (multiple named slots, delete/copy), password/encryption, cloud/external storage, save transfer tooling.
- Persisting language preference or settings in the save record (unless later approved as a versioned extension).
- Saving to volatile EDD/RAM as if persistent, extra disks without approval, or using the host filesystem except as test image manipulation.
- Marking a completed-campaign state after the final level (not defined here); final-level completion does not write a next-level save.
- Changing campaign rules for health/inventory across levels; those fields come from the campaign state model.

## Gaps and Open Points

- Vector-06C FDD write support and `v6emul` write-back emulation are unverified; the current disk code only reads. This is the primary feasibility risk (REQ-SV-005) and must be resolved by measurement before committing to this design.
- A free disk region for two save slots must be confirmed against the final full-campaign disk map (all level/room/overlay/cinematic/audio data); the disk is 819,200 bytes raw with one image, and extra disks are not approved. Slot size/format will depend on the campaign persistent-state model from M3/M4.
- Exact persistent campaign fields (inventory/sword possession, flags, max health/strength) depend on the campaign specification; the save schema needs a versioned extension mechanism once those are fixed.
- Size the record, integrity check and code against the audited layout of the actual M6 candidate. Neither the old #16 executable limit nor the local overlay margin is a guaranteed allowance. No unverified EDD window is assumed.
- The reference stores level, strength, timer frame count and next message. The proposed recovery scheme extends that behavior rather than requiring identical on-disk bytes.
- Behavior after completing the final level (whether a completed marker or cleared save is written) and whether Continue should remain available after winning are undecided.
- Physical hardware testing and real floppy write-protect behavior are unavailable now; emulator tests may need to simulate write failures depending on emulator capabilities.
