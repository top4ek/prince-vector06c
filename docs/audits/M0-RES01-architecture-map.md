# M0-RES01 — Level 1 architecture map

[#35](https://github.com/top4ek/prince-vector06c/issues/35) · [ARCH-01](../architecture.md#arch-01--authoritative-source-and-generated-artifacts) · [baseline decision](M0-AUD01-integration-baseline.md)

## What was audited

Default `python -m tools.build`, not a walk or combat probe. Source locations below are relative to `6905aacd8e50f211ed60e96c26b9172b567940514dabdea0a605b09a4152632e`. `git diff --stat 75dc771 HEAD -- src tools assets prince.fdd` shows only three added tools (comparison, stack measurement and replay). The runtime and artwork trees are unchanged. Git tree IDs for `src`, `assets` and `tools`, respectively (`git ls-tree HEAD src assets tools`):

```
26390e1ea0d76e8197b5431524b4e2839eb333dba533e7813a043b02c7909ddf
a9b86852c1a5ff21977e6fd27aca35025459c8e1ac25b04e13db9ccbb53a8449
9015020d820b630eb9ea95d046efc9352b59d6a72e5ff21cfe642b2acc981b79
```

Local `sha256sum build/prototype.{lst,rom} prince.fdd` matched all three published #32 values for `75dc771`; `git show HEAD:prince.fdd | sha256sum` matched the last row. Only the disk is tracked. These are static traces, not new emulator runs, hardware observations or timing results.

| Output | SHA-256 |
|---|---|
| Listing | `bc1edcee0832fefe2f0d5f5f47bac775f063cbe13f634d30275f2088352f16b4` |
| Resident | `8c02693b36e26c6aed0e79166938044d623cb02625f743343805810a4522f9c1` |
| Disk | `8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d` |

## Build ownership

`tools/build.py:1456–1494` combines Apple II LEVEL1 geometry, links and start state with `tools/level1.py` room assets. `generate` (line 202) builds actor phases and action records from sequence data and editable artwork via `tools/art_source.py`. `_prepare_world_overlaps` resolves interacting patches before `_world_metadata` allocates addresses. Edit those inputs, not the following products. Paths are under `build/` unless noted.

| Product | Producer → consumer | Lifetime |
|---|---|---|
| `scene.inc` | `generate` + `_world_metadata` → `prototype.asm:3814` | Assembly input; room records and phase directory resident, equates identify data in EDD |
| `room_code.inc` | `_world_metadata:1321–1339` → `prototype.asm:3874` | Link tail only; per-room instructions survive on disk, not in resident ROM |
| `health.bin` | `health_markers` → `prototype.asm:705` | Embedded HUD art for the session |
| `background.bin`, `gate.bin` | `generate:917–924` → conditional `prototype.asm:3815–3822` | Probe inputs also emitted here; neither supplies WORLD room art |
| `shift.inc` | Non-WORLD table generation `build.py:895–916` → `prototype.asm:3860–3862` | Probe only; a leftover file is not evidence of linked tables |
| `phases.fdd` | `generate:862–873` → `build:1558–1559` | Padded staging disk; only its first 131,072 bytes become the preload |
| `prototype.lst` | `v6asm -l` → audit/debug tools | Host-only record of the full link; blank address columns include excluded branches |
| `prototype.rom` | `v6asm` → `build:1533–1547` → `write_boot_disk` | Initially resident + concatenated code + little-endian `program_end`; split at `program_end - 0100h`, discard sentinel, retain 12,673 bytes |
| Temporary `boot.bin` | Two assemblies of `boot.asm` → `write_boot_disk:1343–1369` | Reader then relocation stub; temporary file removed, both embedded in cylinder 0 |
| Root `prince.fdd` | `write_boot_disk` → boot ROM, resident loader, room reader | Persistent 819,200-byte image, needed again on room changes |

## Cold boot to room 1

1. `src/boot.asm:1–41`: sector payload at disk byte 128 runs at 0100h, disables interrupts, sets SP=8000h, clears port 10h and relocates the reader from 0180h (disk byte 256) to 0048h. The reader starts at cylinder 1, reads the sector count at 0103h (`prototype.asm:4`, 13 sectors including padding), then jumps to 0100h. Cylinders 1–3 are reserved, not three cylinders of live code.
2. `prototype.asm:67–73,3828–3853`: `game_start` calls `load_phase_cache`. Starting at cylinder 4, `fdd_read` fills 8000h–FFFFh four times. H wrapping to zero advances E0h through E3h; `load_finished` writes zero. The drive stays selected. `game_start` installs `on_retrace` at vector 0038h and initializes display and world state.
3. `walk_room` initially points to `walk_room_1` (`prototype.asm:3778`, `scene.inc:1514`). `stage_walk_background` jumps to `world_stage_room` (`prototype.asm:1730–1732`, `world_room_io.inc:3–49`). With interrupts off, seek directly using the controller's existing track state. Read five 1 KiB sectors from cylinder 18 into scratch, advance once, then read one sector directly into E3h:EF00h. Restore mapping zero and return DE=scratch. Zero extra sectors skip both the advance and mapping.
4. `prototype.asm:120–143` draws the background before `load_walk_coverage` jumps to `world_load_mask` (1771). Clear actor planes, run `world_room_drawn`, initialize the palette. Later `show_walk_room:1697–1718` blacks the palette, erases the pose, repeats staging and decoding, resets the workspace and defers reveal until the actor commit. Never retain a pointer into the previous overlay.

### Resident room ABI

`tools/build.py:1312–1338` emits 24 records; `src/prototype.asm:33–44` names offsets. Words are little-endian. Room 1 values come from `build/scene.inc:1344–1350`.

| Byte offset | Meaning | Room 1 |
|---|---|---|
| 0 | EDD tile pointer, 30 tiles per room | `level1_tiles + 0` |
| 2, 4 | Resident left/right record pointers, zero if absent | room 5, null |
| 6, 7, 8 | Art sector count, cylinder, overlay sector count (bytes) | 5, 18, 1 |
| 9, 11 | Compressed background and coverage lengths (words) | 4,453 and 293 |
| 13 | Exit X or zero (byte) | 0 |
| 14, 16 | Up/down record pointers | null, room 2 |
| 18 | One-based room number (byte) | 1 |

Cylinder `18 + number - 1` holds `background | coverage | sector padding | code | patch streams | unused space`. No padding between background and coverage or code and streams. `build.py:1302–1320` rounds the largest overlay to sectors for one contiguous slot and bounds staged art and total cylinder use (ten sectors). Each room transfers only its own counts.

## Room 1 artwork to screen

`assets/rooms/1.png` and `1-foreground.png` → `tools/level1.py:376–381,1125–1144,1213–1214` (`_room_tiles`, `build_room_asset`). Remove dynamic artwork such as intact loose boards from the static raster; `tools/room_codec.py:pack_room` encodes two planes, `_packed_mask` encodes coverage separately. `build.py:1539–1545` joins them. On entry `draw_background` expands packets starting at 8000h. `world_room_io.inc:52–114` temporarily redirects SP to clear the mask, restores SP, then decodes column runs from `scratch + 4453`, not the next sector. Coverage controls actor visibility; it is not a third background plane. `compose_pose`, `place_actor`, `build_copy_spans` and `copy_pose` (`prototype.asm:2165,2378,3279,3437`) compose in RAM and transfer dirty spans to the actor planes. `set_palette:214` determines the displayed colors.

### RAM and bank ownership

Half-open hexadecimal intervals; `build.py:27–30,1548–1552`, `prototype.asm:26–31,3806–3813`, `world_objects.inc:1070`. The label ROM denotes a loaded program in writable RAM.

| Range | Writer → reader; validity |
|---|---|
| `[0100,3281)` | Boot reader → resident code, tables and mutable globals until reload |
| `[3281,3C7C)` | Unassigned by the resident/workspace bound; not a measured stack margin |
| `[3C7C,3D00)` | 132-byte object reservation; reset/updates → gameplay and drawing across room visits |
| `[3D00,5D00)` | Room decoder and gate updates → actor coverage until next room |
| `[5D00,5F00)` | Renderer dirty bounds and copy spans → current/previous pose commits |
| `[5F00,7F00)` | Disk staging → decoders, then composition → span copy; staging destroys the previous composition |
| `[7F00,8000)` | Stack allowance, not a hardware guard; see [stack audit](M0-AUD03-stack-high-water.md) |
| `[8000,10000)` | Port 10h=0: two background planes then two actor planes, 8 KiB each. E0h–E3h: selected 32 KiB EDD window instead; preload persists except the shared overlay slot |

### Runtime modules and port 10h contract

All locations below are in `src/`. Included code is resident unless stated otherwise. The listing's emitted `D3 10` instructions distinguish active switches from probe-only source.

| Module | Producer → consumer and lifetime |
|---|---|
| `boot.asm`, `fdd.inc` | Stub → low reader at boot; separate game copy of `fdd_begin`, `fdd_seek`, `fdd_next`, `fdd_read` serves preload and room requests. `fdd_error:80–86` clears mapping and loops, not a retry |
| `prototype.asm` | Input/retrace → simulation and pose presentation each update. `read_terrain_id:999–1007` maps `level1_edd` for one read. `place_actor:2461` selects a phase slot; composition clears mapping at 2249 before screen work |
| `world_motion.inc` | Motion and support queries → current actor position/contact; `world_floor_room:1927` maps table bank E2h, `world_floor_return:1965` restores zero |
| `world_seam.inc` | Facing and lane boundary → horizontal transfer decision for the current step |
| `world_objects.inc` | Reset and combat/object updates → persistent room-indexed state, actor poses and HUD. `world_prince_pose:184` and `world_actor_record:206` select action bank E2h/E3h by facing; callers must not assume VRAM on return. `world_draw_time:954` explicitly selects VRAM |
| `world_room_io.inc` | FDD → transient art and current overlay; `world_stage_room:34,38` maps/unmaps the slot; `world_load_mask` produces room coverage |
| `world_loose.inc` | Committed poses → per-board phase/countdown → support and loose patch frames across visits |
| `world_patches_early.inc` | Selector helpers and patch scratch in alignment space → patch decoder, valid during a draw |
| `world_patches.inc` | Object state and shown-frame cache → changed patches on screen; invalidate cache on room redraw. Mapping protocol below |
| `world_gate_mask.inc` | `world_patch_gate_mask` consumes gate coverage after the two plane streams → RAM mask until gate or room changes |

`world_draw_objects` (`world_patches.inc:33–46`) skips empty overlays; otherwise it maps E3h and calls EF00h (`scene.inc:1342–1343`). Generated code passes A=selector, HL=stream, DE=shown-frame cursor to `world_draw_patch_entry`, increments DE per entry and returns. Unchanged frames return without switching. For changed frames the resident decoder exposes VRAM for writes and remaps EDD for reads (148,168); after gate coverage it clears the mapping (195). Overlap trailers use E2h for the offset table then E3h for data (204,213). **The resident entry must restore E3h before RET to overlay code** (67); only the outer caller clears it after the overlay returns (45). The same CPU address cannot simultaneously fetch overlay instructions and address VRAM.

## Remaining seams

- The record schema is positional Python plus assembler equates; `world_load_mask` uses literal 9. Sector size appears in `build.py:22` and `prototype.asm:4`; boot placement is shared by `write_boot_disk` and `boot.asm`. No single generated ABI checks all of these together.
- `WORLD_BACKGROUND_BYTES` and `world_mask_size` both encode 8192; the 512-byte dirty reservation is repeated. In contrast `scratch`, `world_object_bytes`, `preload_banks`, slot bank/base and room lengths are generated. Recompute them for each build, not from this snapshot.
- The audited allocator placed 720 tile bytes at E2h:F100h, 175 table bytes at E2h:F3D0h and the 4,096-byte overlay at E3h:[EF00h,FF00h). Free tails in E0h–E3h were 4,608, 7,424, 2,945 and 256 bytes. They are separate ranges, not a contiguous pool for a larger overlay.
- Overlay length accounting checks the aggregate link tail, not instruction semantics. Direct seeks depend on retained controller state. Static inspection does not prove interrupt safety at every mapping change, media recovery, or visible deadlines. No upper EDD banks, additional levels or new timing measurements are established here.
