# M0-AUD01 — Integration baseline decision record

**Ticket:** #32 (`M0-AUD01`)  
**Requirement:** `storage.md` STOR-03  
**Recorded:** 2026-12-19  
**Decision:** Select **`75dc771`** (disk SHA-256 `8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d`) as the integration baseline. The current published `origin/main` (`cc89790`) carries the same disk, resident ROM and build listing; `a46e1c6` is retained only as the pre-optimization comparison point.

## Environment

- `v6asm` `/usr/bin/v6asm` `2026.12.06-4f1f333`
- `v6emul` `/usr/bin/v6emul` `1.1.0.r0.g5db448a`
- Boot ROM `/usr/share/v6emul/boot/boots.bin` SHA-256 `cb5a7173f4a6abbd34721eba42b13914e653720daa89f370201716983ca97d6c`
- Python 3.14.10, Pillow 13.0.0, msgpack 1.1.2
- Emulator-only evidence, stock timing, one EDD and an isolated disk copy; no physical hardware was tested.

## Disk and build identities

Each snapshot was extracted with `git archive`, the pinned `apple2/` reference was symlinked in, and the default build (`python -m tools.build`) was run. Every rebuilt `prince.fdd` matched its tracked `prince.fdd` byte for byte. All images are 819,200 bytes. Every build used `preload_banks = 4` (131,072 B loaded to EDD banks `E0`–`E3`; upper 128 KiB not loaded).

| Revision | Role | `prince.fdd` SHA-256 | `build/prototype.lst` SHA-256 | Resident ROM (bytes / SHA-256) |
|---|---|---|---|---|
| `a46e1c6` | pre-optimization comparison | `8b02c7a5a9359a6590e0785cc841a199e1f2227c37e9e44705237ec2e6eecafc` | `5b2aeabc3e241daf5deeecd9e103e8ceb5dadf35c4598fab0bdc90530de1b0b0` | 15,178 / `d06011bdb77dc26784f51a907033ecf4f45f81c813ba9466cf332427ce4741b5` |
| `cdc461e` | optimization 1 | `5d0bd66a24e392e65974774c42729206cc5f7cc320e80cd0a32f9e039d3f84a1` | `e1c1c545f50f33997398bb30614ceba1b657b12f8679ac6fe43393a2685af963` | 13,130 / `9053070ffd08ca3f70c56dee7df6c70068c2287255e617e3f4f0bb1341f98ccb` |
| `b13204b` | optimization 2 | `0014ae3faaae05590094d0760ea983a0ddc0cd837f7818d4248502744a53b47a` | `572213137efd866f0917e01ab5f1fa84aed92fac4b7cf2109468036df88b8942` | 12,742 / `6e366dd5cc235250c14881d8fe603aee27d2c2bc3a919722030b7c33ff451062` |
| `75dc771` | selected baseline | `8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d` | `bc1edcee0832fefe2f0d5f5f47bac775f063cbe13f634d30275f2088352f16b4` | 12,673 / `8c02693b36e26c6aed0e79166938044d623cb02625f743343805810a4522f9c1` |
| `cc89790` | current `origin/main` | `8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d` | `bc1edcee0832fefe2f0d5f5f47bac775f063cbe13f634d30275f2088352f16b4` | 12,673 / `8c02693b36e26c6aed0e79166938044d623cb02625f743343805810a4522f9c1` |

`75dc771` and `cc89790` have identical code/asset bytes; the intervening commits only change documentation and skills. The tracked `prince.fdd` is identical on both.

### Optimization effects

| Revision | Change | Establishment effect |
|---|---|---|
| `cdc461e` | Rotate merged sprite columns in place instead of using shift/identity lookup pages | Resident ROM 15,178 → 13,130 B (**−2,048 B** = 8 removed 256 B pages). Workspace print unchanged (`8,448 B at 5E00h`). EDD and FDD occupancy unchanged. |
| `b13204b` | Move room support and indexed object tables into EDD | 404 B of generated tables placed in EDD bank `E1` at `FC76h` (window free 906 → 502 B). Total EDD free per window falls from `[29, 906, 33, 11]` = **979 B** to `[29, 502, 33, 11]` = **575 B**. Resident ROM falls 13,130 → 12,742 B (**−388 B** net). Room cylinders unchanged (113 sectors). |
| `75dc771` | Stream room draw-list code and object graphics from each room’s FDD cylinder into a shared 4 KiB EDD slot | Resident ROM 12,742 → 12,673 B (**−69 B**; 13,153 B linked image split by removing 478 B of per-room draw-list code, 480 B including the trailing link word). EDD room tables become 175 B in `E2` at `F3D0h`; shared overlay slot is 4,096 B in `E3` at `EF00h` (max overlay 4,096 B). EDD free per window becomes `[4608, 7424, 2945, 256]` = **15,233 B** (**+14,658 B** vs `b13204b`). Room cylinders gain 19 per-room overlays totaling 32 sectors: 113 → **145 sectors** allocated (115,712 → 148,480 B, **+32,768 B**). |

In `a46e1c6` and `b13204b` the room cylinders hold only background RLE + coverage (4–5 sectors per room, 113 sectors total); in `75dc771` each room cylinder also holds its overlay code + patch data (19 rooms, 32 extra sectors; room 5 is largest at 5+4 = 9 sectors).

## Cold boot and room 21 → 5 comparison

The comparison script `tools/compare_baseline.py` verifies that each tested disk, `build/prototype.rom` and `build/prototype.lst` are paired:

- `build/prototype.rom` equals the disk code bytes at cylinder 1.
- Every addressed listing byte line matches `build/prototype.rom` (for `a46e1c6`: 6,438 lines / 13,319 bytes; for `75dc771` and `cc89790`: 6,223 lines / 12,571 bytes; zero mismatches).
- It copies the disk to a temporary isolated directory before launching `v6emul` and runs with the same boot ROM and frame mode.

Frame observations below are emulator-only and deterministic under this tooling. `tests.test_world_start` (stock cold boot plus held RIGHT to the visible platform edge) passed on `a46e1c6`, `75dc771` and `cc89790`. The room 21 → 5 scenario invokes the unchanged candidate seam staging `tests/room_entry.py::enter_room_5` against each build’s paired listing; it stages only the documented reset starting coordinates, then drives real keys and asserts room 5 settles with `world_life == 3`. A direct batched `frames()` run of `enter_room_5` also passed on all three disks.

### Cold boot measurements (400 frames after the boot prelude restart)

| Disk | Final state (room / life / state) | Initial visible frame SHA-256 | Visible changes | Last visible-change frame (relative to restart) |
|---|---|---|---|---|
| `a46e1c6` | 1 / 3 / 0 | `8d1426964f63e08afd706f2c448e907575cf48c9e7f72f392c6d1e490b8e2c8a` | 27 | 339 |
| `75dc771` | 1 / 3 / 0 | `8d1426964f63e08afd706f2c448e907575cf48c9e7f72f392c6d1e490b8e2c8a` | 28 | 337 |
| `cc89790` | 1 / 3 / 0 | `8d1426964f63e08afd706f2c448e907575cf48c9e7f72f392c6d1e490b8e2c8a` | 28 | 337 |

Both disks reach the same initial room-1 visible frame and state. The `cc89790` JSON report is byte-identical to `75dc771`.

### Room 21 → 5 measurements

Frames are numbered from 1 at the start of the captured `enter_room_5` run (after the boot prelude), captured one frame at a time. A frame is “black” when every RGB byte in the 512×256 captured frame is zero. The two black runs are (1) the restart staging into room 21 and (2) the actual room 21 → 5 transition.

| Disk | Room-pointer changes (frame) | Restart blackout | Room 21 → 5 blackout | First visible room 5 (frame / SHA-256) | Final frame (frame / SHA-256) | Final state |
|---|---|---|---|---|---|---|
| `a46e1c6` | 1→21 at 3; 21→5 at 98 | 4–46 = **43 frames** | 99–142 = **44 frames** | 143 / `132467417d9fd9aadf647937c0bae525a77dfcd1dca3ff030e3c5530f723c584` | 245 / `bd508f3deca9639c3a651bb155f7d97460b32656c43b77957036027cb2859b24` | room 5 / life 3 / state 0 |
| `75dc771` | 1→21 at 1; 21→5 at 95 | 2–43 = **42 frames** | 96–144 = **49 frames** | 145 / `132467417d9fd9aadf647937c0bae525a77dfcd1dca3ff030e3c5530f723c584` | 248 / `bd508f3deca9639c3a651bb155f7d97460b32656c43b77957036027cb2859b24` | room 5 / life 3 / state 0 |
| `cc89790` | same as `75dc771` | 2–43 = **42 frames** | 96–144 = **49 frames** | 145 / same SHA-256 | 248 / same SHA-256 | room 5 / life 3 / state 0 |

Both disks render the same first destination room-5 frame and the same final settled frame; the transition succeeds with full health on both. `75dc771` adds **5 frames** to the room 21 → 5 blackout (44 → 49 captured RGB-black frames; earlier notes quote 43 → 49 from a different frame-counting boundary) and shortens the restart staging blackout by 1 frame (43 → 42). The total captured scenario grows from 245 to 248 frames because the crossing happens 3 frames earlier while the destination load takes 5 frames longer. Attribution and reduction of that blackout belong to the M0-AUD13 work (issue #40).

## Decision rationale and limits

- **Selected:** `75dc771` (and the identical disk/build on current `origin/main` `cc89790`). It reproduces the tracked image, carries all three optimizations, frees 2,505 B of resident ROM and 14,658 B of EDD headroom relative to `a46e1c6`, and passes the same cold-boot and 21→5 checks with identical destination frames.
- **Comparison only:** `a46e1c6` is not the integration baseline because later objectives depend on the room-overlay/EDD layout and its EDD has only 979 B free.
- **Known cost:** the room-overlay path trades 32 room-cylinder sectors and a 5-frame room-transition blackout increase for the EDD/ROM savings; this is visible in the measurements above and is recorded for the blackout audit rather than waived.
- **Build caveat (unresolved):** with `v6asm 2026.12.06-4f1f333`, `src/prototype.asm` has an inactive `.include "../build/shift.inc"` branch in `WORLD=1` builds, but the assembler still resolves the include path and fails on a clean tree. Creating an empty `build/shift.inc` (or building a probe first) lets the build finish and reproduces the tracked disk hash exactly. `a46e1c6` generates `shift.inc` itself. This is recorded for follow-up; this ticket does not change production sources.
- Hardware behavior remains unverified; these are emulator-only results for one cold-boot and one transition scenario, not a full budget acceptance.

## Reproduction commands

Run from a checkout with the pinned `apple2/` reference available (symlink it into each temporary snapshot). `git archive` extracts the source snapshot; `build/` is generated.

```sh
# Extract and build the compared revisions (the placeholder is needed for
# revisions after cdc461e with the current v6asm; see build caveat above).
for rev in a46e1c6 cdc461e b13204b 75dc771 cc89790; do
  d="/tmp/m0-$rev"
  rm -rf "$d" && mkdir -p "$d"
  git archive "$rev" | tar -x -C "$d"
  ln -s "$PWD/apple2" "$d/apple2"
done
for rev in cdc461e b13204b 75dc771 cc89790; do
  mkdir -p "/tmp/m0-$rev/build"
  : > "/tmp/m0-$rev/build/shift.inc"
done
for rev in a46e1c6 cdc461e b13204b 75dc771 cc89790; do
  (cd "/tmp/m0-$rev" && python -m tools.build > build.log)
  sha256sum "/tmp/m0-$rev/prince.fdd"
done

# Cold-boot regression on the two compared disks and current main.
for rev in a46e1c6 75dc771 cc89790; do
  (cd "/tmp/m0-$rev" && xvfb-run -a python -m tests.test_world_start)
done

# Paired-listing and transition comparison (script lives in this repo).
for rev in a46e1c6 75dc771 cc89790; do
  xvfb-run -a python -m tools.compare_baseline --root "/tmp/m0-$rev" > "/tmp/$rev.json"
done
diff -u /tmp/75dc771.json /tmp/cc89790.json   # byte-identical

# Optional determinism check on one image.
xvfb-run -a python -m tools.compare_baseline --root /tmp/m0-75dc771 > /tmp/75dc771-rerun.json
diff -u /tmp/75dc771.json /tmp/75dc771-rerun.json
```

`tools/compare_baseline.py` accepts `--scenario cold|room|all` (default `all`) and `--boot <path>`; it emits JSON with disk/listing/ROM/boot hashes, emulator version, pairing counts and scenario observations. Run it under `xvfb-run -a` (or another X display).
