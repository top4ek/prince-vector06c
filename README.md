# Prince of Persia for Vector-06C

**This port is in active development and is not the full game.**
The current playable image, [`prince.fdd`](prince.fdd), includes all 24 rooms from the Apple II `LEVEL1` map, from the starting cell to the staircase exit.
Levels 2 and later are not included.
Gameplay and visuals are still being refined. See the [full-game specification](docs/specification.md), [roadmap](docs/roadmap.md), [Level 1 acceptance criteria](docs/acceptance/level-1.md) and [open issues](https://github.com/top4ek/prince-vector06c/issues).

## Build and run

You need Python 3, Pillow (`python -m pip install Pillow`), and `v6asm`.
For emulator testing, you also need `v6emul` and a boot ROM (`boots.bin` or `boot.bin`).

Clone the Apple II source reference into `apple2/`, then run the build from the repository root:

```sh
git clone https://github.com/jmechner/Prince-of-Persia-Apple-II.git apple2
git -C apple2 switch --detach 25243550b6e1d035d7b51b5d7e5114a83ebcb5c0
python -m tools.build
```

The default build creates `prince.fdd` and starts in room 1.
Mount it in drive A and boot from disk.
Once the boot ROM finishes reading, start the program from RAM using Reset + Block (F12 in `v6emul`).
In `v6emul`, use `-fdd prince.fdd --fdd-autoboot`, then `RESTART`; do not pass `-rom`.
The current build uses four 32 KiB windows on a single EDD device.
Leave the disk mounted: entering a room loads its graphics and, where needed, its object drawing code and animation data.
Changing stories within a room does not require a disk read.

### Controls

| Input | Action |
| --- | --- |
| **← / →** | Run. A short press in the opposite direction while standing turns the Prince in place. |
| **Shift + ← / →** | Take a careful step. At a bare edge, the Prince tests the gap once; release and press again to step off deliberately. |
| **↑** | Jump straight up or enter an open doorway. Hold **↑** or **Shift** to catch a reachable ledge during a jump or fall. |
| **← / → + ↑** | Jump sideways, or jump farther if already running. |
| **↓** | Crouch on solid ground; step off a ledge when facing it, or climb down to hang when facing away from a reachable ledge. |
| **Running forward + fresh ↓** | Slide into a crouch. Hold ↓ to stay low; press forward again to crawl one step. |
| **Shift** | Press while standing or crouching on an item or facing it from the adjacent tile to take the sword or drink a potion. You need solid footing. Release and press again for another item. |
| **While hanging** | Hold **Shift** to stay on the ledge, press **↑** to pull up, or release **Shift** or press **↓** again to let go. |
| **In combat** | Use **← / →** to step, **Shift** to strike, **Ctrl** to parry, and **↓** to put away the sword. |
| **Ctrl + ↓** | Restart the level, including after defeat or completion. |

To leave the starting cell, descend to the bottom story and let the loose floor panel fall.
In room 15, press **Shift** to take the sword. The screen flashes white three times before the Prince puts it away.
Fights take place in the rooms with guards, not in a separate arena.
Pressure plates control gates according to the original map.
The upper ledge plate in room 9 opens the exit; stand in front of the open staircase and press **↑** to finish the level.
The status bar starts at 60 minutes and counts down with gameplay.

### Repository layout

| Path | Contents |
| --- | --- |
| `src/` | Assembly source for the game and boot loader |
| `assets/` | Editable PNG artwork |
| `tools/` | Build, asset export, and profiling tools |
| `tests/` | Emulator checks |
| `docs/` | Specification and technical documentation |
| `build/` | Generated tables, listings, ROM images, and probe disks |
| `.ai/`, `.codegraph/` | Local AI materials and code index; not published |

### Emulator checks

After building, install `msgpack` to run the test modules.
Pass a boot ROM path as the first argument if it is not installed at the default location.

```sh
xvfb-run -a python -m tests.test_world_start
xvfb-run -a python -m tests.test_world_careful
```

The first scenario holds **→** from a cold boot and checks the starting platform edge and landing.
The second covers the careful approach, foot probe, deliberate step off, and jumps from the edge.
Run the other modules in [`tests/`](tests/) the same way: `python -m tests.<module_name>`.

### Deterministic replay and capture

[`tools/replay.py`](tools/replay.py) is the shared replay driver for timed real-key input,
per-retrace visible frames, optional VRAM plane snapshots and read-only listing-symbol state.
It records image/ROM/listing hashes, emulator version, scenario/commands and input edges in a
deterministic JSON report, with an initial-state-only staging hook and no game edits:

```sh
xvfb-run -a python -m tools.replay \
  --scenario tests/scenarios/cold_start_right.json \
  --output build/replay.json
```

See [docs/replay.md](docs/replay.md) for the scenario schema, staging contract and artifact
options. The cold-start regression above runs through this same module.

After building, run `xvfb-run -a python -m tools.profile_world > build/world.json`
for the stock disk's cold Right replay, staged 21 → 5 jump and guard encounter.
Inputs are `[retrace, scancode, down]`; samples are `[cc, frameNum, pc]`.
`states` records `[world_state, life, foot_x]`. Input latency is the first retrace
that differs from a matched no-key run (24-frame window). The guard run includes
Ctrl+Down restart. Only the two staged starts use reset-coordinate overrides.
Transitions span successive pose starts; IRQ spans vector 38h through return,
halt covers the wait path to vector entry, and loop includes beam setup beyond
the guard. `held` means unchanged pixels; `missed` means a late scheduled commit.
Visible intervals `[start, duration]` use borderless frame changes outside loads.
Inspect adjacent frames for attribution: an object can change independently of the hero.
Cycle costs include banking and drawing. Margin subtracts active work (including IRQ
and loop) and the 208-line guard from the scheduled retraces. Negative means over budget.

### Per-change WORLD budget

Run `xvfb-run -a python -m tools.budget_gate --baseline b3abd78 > budget.json`
on the committed candidate (`HEAD`). Attach the JSON and command to game PRs.
Both trusted revisions are rebuilt in temporary directories against the same
Apple II checkout. Use a revision with the M0 resource log format and tracked
disk (b3abd78 reproduces the selected 75dc771 image). No working files are built
or replaced. Repeat `--scenario seam --scenario guard` to narrow timing only;
default is all three profiles above. Stack coverage remains the four AUD03 runs.

Exit zero means no overflow or unapproved deterioration, not Level 1 acceptance.
The M0 seam and guard already miss deadlines. Compare retraces, cycle margins,
load stages and visible changes per scene; review the frames separately.
To record a timing exception, pass `--approval decision.json` containing the
exact `baseline_sha256`, `candidate_sha256` and `regressions` from the failed
report plus `owner` (`top4ek`), `decision` (owner approval URL) and `rationale`.
Reviewers must verify authorship and scope at that URL. No approval covers
resource limits, missing evidence or a different result.

## Edit the artwork

Edit the PNGs in [`assets/`](assets/) and rebuild to repack the room layers, sprites, and gates.
The Apple II `FRAMEDEF.S`, `SEQTABLE.S`, and `LEVEL1` files supply frame positioning, animation, and map data rather than pixels.

- [`assets/rooms/`](assets/rooms/) contains a 240×189 background and foreground mask for each room.
  The background palette is `#000000`, `#202040`, `#808080`, and `#406080`; white mask pixels hide the Prince and black pixels leave him visible.
  Update both files when moving foreground geometry.
  Backgrounds and masks are derived from [SDLPoP](https://github.com/NagyD/SDLPoP/tree/f7be2e939375d369d26e1d10bcdd5ca74d3002a2); the mask captures the foreground pass (`draw_wipes(1)`, `draw_table(1)`), including opaque black.
- [`assets/actor/`](assets/actor/), [`assets/sword/`](assets/sword/), [`assets/gate/`](assets/gate/), and [`assets/background/`](assets/background/) contain character frames, sword sprites, gate artwork, and combat probe backgrounds.
  Preserve indexed PNG palette order: sprite index 0 is transparent, indices 1 and 2 enable one bitplane each, and 3 enables both.
  Background index 0 is opaque; gates use only indices 0 and 1.
  If canvas dimensions change, update the corresponding positioning data.
- [`assets/guard/`](assets/guard/) contains guard sprites adapted from MS-DOS `GUARD.DAT` resources 753–784; animation order and sword positioning come from Apple II.
- [`assets/hud/health.png`](assets/hud/health.png) holds four 8×7 health markers: empty and full for the Prince, then empty and full for the guard.
- [`assets/dungeon/loose.png`](assets/dungeon/loose.png) is the editable 24×6 loose floor panel; the build generates fall frames and debris on the floor below, including in a connected room.
- [`assets/dungeon/flask.png`](assets/dungeon/flask.png) is an 8-pixel-wide potion sprite with the same transparency and palette rules as the Prince.
- Spike frames in [`assets/dungeon/`](assets/dungeon/) come from [SDLPoP `data/VDUNGEON`](https://github.com/NagyD/SDLPoP/tree/f7be2e939375d369d26e1d10bcdd5ca74d3002a2/data/VDUNGEON).
  The build combines the rear and front graphics with the [`draw_tile_anim` / `draw_tile_fore` offsets](https://github.com/NagyD/SDLPoP/blob/f7be2e939375d369d26e1d10bcdd5ca74d3002a2/src/seg008.c#L644-L701) and scales them to the room grid.

The 256×256 game frame reserves the bottom 10 lines for the HUD.
Rooms use a grid of ten 24-pixel columns and three 82-pixel stories, with 8-pixel strips showing adjacent rooms rather than adding tiles.
The floor contact lines are at Y=68, 150, and 232; floor support, traps, and plates use a contact point under the Prince's feet rather than the sprite anchor.

[`python -m tools.export_art`](tools/export_art.py) exports Apple II artwork and the legacy combat background.
The normal build does not call it; running the exporter can overwrite edits to those PNGs.
Measure asset banks with `python -m tools.measure_asset_banks`.
To measure cache refills, first run `python -m tools.build --combat-entry --compact-strike`, then `xvfb-run -a python -m tools.measure_strike_refill`.

## Development probes

The standalone walking probe builds `build/prince-walk.fdd`:

```sh
python -m tools.build --walk-probe --room 3 --floor-row 1 --boot-disk
```

The standalone combat probe builds `build/prince-combat.fdd` without overwriting the game disk:

```sh
python -m tools.build --combat-entry --hybrid-strike --guard-drill \
  --room 5 --floor-row 0 --guard-dx -8 --boot-disk
```

Boot the combat probe the same way as the main game.
Use **← / →** to step, **Shift** to strike, **Ctrl** to parry, and **↑** after a defeat to start another bout.
The plate under the guard opens both gates in room 5; the other plates on that story operate only the right gate.
After the first load, the combat probe can restart from its EDD cache without the floppy.

To run an explicit probe build made without `--boot-disk`, use `v6emul -rom build/prototype.rom -fdd build/phases.fdd`.
Do not mix modes: the boot-disk ROM expects assets starting at cylinder 5, while `build/phases.fdd` stores them from cylinder 0.
The profiling flags in `tools.build` select their own media.

Boot disks use Vector-06C CP/M 2.2. Cylinder 0 holds the system record and loader, cylinders 1–3 reserve game code, and cylinder 4 starts the directory.
From the repository root, use cpmtools 2.23 with the supplied `diskdefs`:

```sh
cpmls -f vector06c prince.fdd
cpmcp -f vector06c prince.fdd 0:preload.edd 0:room05.dat .
```

Run `python -m tools.build --verify-cpm` to rebuild `prince.fdd` and compare every
exported file with its original build data, including zero padding to 128-byte records.

`PRELOAD.EDD` contains the EDD banks; `ROOM01.DAT` through `ROOM24.DAT` contain the room transfers.
Browse and copy only: the loader reads fixed sectors, so moving files or defragmenting the disk breaks it.
Room graphics for `prince.fdd` start at cylinder 18 and use compact streams for two bitplanes.
Each room has one cylinder. After the background and mask, the next sector starts the room's object overlay. It replaces the previous room's overlay in a shared 4 KiB EDD slot.
The probes contain only the code and EDD preload.
See the [LZU5 measurements](docs/ROM-COMPRESSION.md) for the earlier single-ROM size investigation.
