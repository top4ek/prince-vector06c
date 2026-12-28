# Deterministic replay and capture

`tools/replay.py` (issue #33, PERF-07) is the shared host-side driver for
deterministic `v6emul` replay. It launches an unmodified built disk or boot
ROM, sends timed real-key press/release edges in retraces, captures the visible
frame at every measured retrace, optionally snapshots the physical VRAM planes,
and records read-only state from the paired assembler listing. It writes a
deterministic JSON report with image/ROM/listing hashes, emulator identity,
scenario provenance, the input log, per-retrace hashes and series digests.

The tool never edits game code, mechanics or the disk image. Initial-state
staging (below) is its only memory-write path.

## Quick start

Build the playable disk and listing as described in the top-level
[README](../README.md), then from the repository root:

```sh
xvfb-run -a python -m tools.replay \
  --scenario tests/scenarios/cold_start_right.json \
  --output build/replay-a.json
xvfb-run -a python -m tools.replay \
  --scenario tests/scenarios/cold_start_right.json \
  --output build/replay-b.json
cmp build/replay-a.json build/replay-b.json
```

The report defaults to the tracked `prince.fdd`, `build/prototype.lst`,
`/usr/share/v6emul/boot/boots.bin` and the `v6emul` found on `PATH`. Override
them with `--disk`, `--listing`, `--boot-rom` and `--emulator`.

Use `--vram` to capture physical VRAM plane hashes every retrace and
`--artifacts DIR` to write `frame-0000.png` … `frame-NNNN.png` plus
`vram-0000.bin` … `vram-NNNN.bin` when VRAM capture is active. Retrace 0 is
the initial visible frame before any scripted key edge; retraces 1–N are the
measured frames. Saved frame hashes/series are unaffected by whether artifacts
are written.

```sh
xvfb-run -a python -m tools.replay \
  --scenario tests/scenarios/cold_start_right.json \
  --vram --artifacts build/replay-artifacts \
  --output build/replay-vram.json
```

For renderer comparisons, run the `--vram` command in both worktrees with
the same scenario, emulator and boot ROM. From the baseline checkout run:

```sh
python -m tools.compare_replays build/replay-vram.json ../candidate/build/replay-vram.json
```

Exit 0 means the visible frame and physical VRAM hashes match at every
retrace, including 0. Exit 1 identifies the first difference and affected
plane weights; inspect the corresponding artifacts in both directories.
Exit 2 means the captures are incomplete or not comparable. Disk and listing
identity may differ. Both reports must give matching positive integers for
frame width and height. This checks output parity, not timing or game state.

Add `--identity` to include a path-free `identity` object in JSON output,
alone or alongside metrics such as `--intervals`. It labels the baseline
and candidate disk SHA-256s separately (equal for a same-image control),
with the shared scenario and boot ROM SHA-256s, emulator and protocol
versions and retrace count excluding snapshot 0. Hashes come from the
reports, not a fresh disk read. A mismatch still emits JSON and exits 1;
missing or malformed disk hashes with this option give exit 2.

`tests/test_world_start.py` uses this same module and scenario; it is the
cold-boot RIGHT-run regression. Unit tests for scenario validation, listing
symbols, staging enforcement, input timing, failure cleanup and artifacts run
without the emulator:

```sh
python -m unittest -v tests.test_replay
```

## Scenario JSON

A scenario is a JSON object with `schema: 1` (optional), `name`, `frames`,
and optional `description`, `boot`, `settle_frames`, `staging`, `inputs`,
`state` and `capture`. Unknown fields are rejected. `tests/scenarios/cold_start_right.json`
is the reference example.

| Field | Meaning |
| --- | --- |
| `frames` | Number of measured retraces, captured one by one. |
| `boot.stop` | Send `STOP` before boot/startup frames (default `true`). |
| `boot.loader_frames` | Uncaptured frames for the boot-loader milestone (default `140`). |
| `boot.restart` | Send `RESTART` to disable the boot ROM and start RAM (default `true`). |
| `boot.startup_frames` | Uncaptured frames for game start/settle (default `400`). |
| `settle_frames` | Optional uncaptured frames after staging and before measurement (default `0`). |
| `staging` | Initial-only memory writes; see below (default `[]`). |
| `inputs` | Scripted real-key edges; see below (default `[]`). |
| `state` | Read-only listing-symbol trace; see below (default `[]`). |
| `capture.vram` | Capture physical VRAM plane snapshots every retrace (default `false`). |
| `capture.frame_mode` | `full`, `bordered` (default) or `borderless`. |
| `capture.color_format` | `abgr` (default) or `argb`; raw emulator frame bytes. |

Order of operations: `boot.stop` → `loader_frames` → `boot.restart` →
`startup_frames` → `staging` → `settle_frames` → measurement start → initial
state/frame(/VRAM) at retrace 0 → events scheduled at frame 0 → for each
retrace 1..N: run one frame, capture frame/state(/VRAM), then apply events
scheduled at that retrace. Events at frame `N` occur after N measured frames;
events at frame `0` occur before the first measured frame. `frames` must be
non-negative and every input `frame` must be between `0` and `frames`.

### Inputs

Each input is `{"frame": int, "scancode": int, "action": "down"|"up"}`;
`action` also accepts `1`/`0`. `scancode` is the v6emul key code (for example
`39` is Right). Inputs are sorted by frame, preserving listed order when
several edges share a frame. A key must be down before it is released and
cannot be pressed twice while held. Release edges get `held_retraces` in the
report. If a run fails or ends with a key still held, the tool sends and logs
a cleanup release (`"cleanup": true`); every edge is recorded.

Real key edges are the only way the scenario drives gameplay. The tool does
not substitute state writes for input.

### State trace

`state` is a list of entries (or a shorthand object) describing read-only
values read with `GET_MEM` (command 93) after every capture:

```json
[
  {"name": "world_life", "symbol": "world_life", "size": 1},
  {"name": "walk_room", "symbol": "walk_room", "size": 2},
  {"name": "room", "pointer": "walk_room", "offset": 18, "size": 1}
]
```

- `symbol` reads `size` bytes (1, 2 or 4; little-endian) at the listing label.
- `pointer` reads the 16-bit little-endian pointer at the listing label,
  adds `offset`, and reads `size` bytes there (for example the room number at
  offset 18 in the room record).
- Shorthand: `{"world_life": 1}` means a one-byte symbol with that name.

The listing parser also resolves source-only labels and immediate equate
operands (`mvi`, `lxi`, `lda`/`sta`/`lhld`/`shld` and immediate ALU ops).
Values are recorded under `initial.state` and each `frames[].state`, with
per-entry `state_sha256` and an overall `hashes.state_trace_sha256`.

### Initial-only staging

Staging exists for tests that must start from a staged initial position or
scene. It is applied exactly once, after boot/startup and before settle
frames/measurement, and the report lists every write under `staging`:

```json
[
  {"symbol": "world_row", "value": 1, "size": 1, "comment": "initial row"},
  {"symbol": "placement_dx", "value": 157, "size": 1},
  {"address": 4848, "data": [1], "comment": "raw bytes"}
]
```

- Symbol writes take `value` and optional `size` (1, 2, 4 or 8), encoded
  little-endian. `address` writes take a 0–65535 address and a non-empty byte
  list.
- `comment` is optional and preserved in the report.
- The hook uses `SET_MEM` (command 42) only during this initial phase. Once
  measurement starts, staging is rejected even if no frame has run yet; no
  write command is issued during the measured action, and the tool never sets
  the result state under test. Any later scene/action outcome must come from
  real key replays, not from staging.
- Report entries include the resolved `address`, `address_hex`, byte list,
  size and comment.

## Capture and report details

- **Frames.** Every captured frame is the emulator's `GET_FRAME` response
  (`width`, `height`, raw pixel bytes). `frame_sha256` is SHA-256 of
  `uint32_le(width) || uint32_le(height) || pixels`; `changed` compares the
  raw pixels with the previous captured frame (retrace 0 for retrace 1).
  Dimensions must stay constant during a replay. Saved PNGs convert `abgr`
  bytes `[R,G,B,A]` directly to RGBA; `argb` bytes `[B,G,R,A]` are swapped.
- **VRAM.** With `--vram` or `capture.vram`, each snapshot reads global memory
  0x8000–0xFFFF with `GET_MEM` (physical VRAM, independent of the CPU's EDD
  mapping), records `GET_MEMORY_MAPPING` (`mapping`, `ramdisk_idx`), and
  hashes each 8 KiB plane weight: `8` at 0x8000, `4` at 0xA000, `2` at 0xC000
  and `1` at 0xE000, plus the combined 32 KiB snapshot. `vram_changed` compares
  combined hashes. `vram-NNNN.bin` is the raw 32 KiB snapshot in address order.
- **Series hashes.** `hashes.frame_series_sha256` is SHA-256 of lines
  `0:<initial frame sha>` and `<retrace>:<frame sha>` joined by newlines.
  `hashes.vram_trace_sha256` uses the same line format with combined VRAM
  hashes. `hashes.state_trace_sha256` is SHA-256 of canonical JSON
  (`sort_keys=True`, compact separators) of
  `{"initial": initial_state, "frames": [{"retrace": N, "state": {...}}]}`.
- **Provenance.** `provenance` records disk, boot ROM and listing paths/sizes/
  SHA-256, the `v6emul` binary version output and `GET_SERVER_INFO`
  (`emulatorVersion`, `protocolVersion`, advertised commands/capabilities),
  the launch argv with `<free>` in place of the ephemeral port, and a
  reproducible CLI command template. `scenario` records the scenario name,
  description, source path and SHA-256. The report itself contains no wall-
  clock times or ephemeral ports, so two identical runs produce identical
  bytes.
- **Artifacts.** Artifact names are deterministic and not embedded in the
  report. Use `--artifacts` to inspect pixels; the JSON report remains the
  primary reviewable evidence.

## Locating persistent differences

Run `python -m tools.compare_replays baseline.json candidate.json --windows`
on two `--vram` captures. JSON `windows` lists only channels that differ
(`visible frame`, `VRAM`, and individual planes such as `plane 2`). Each run
spans `start` through `end` inclusive, with 0 denoting the initial snapshot.
`recovered_at` is the next matching retrace for that channel, or `null` if
the capture ended before recovery. A match produces an empty `windows` object.
Combine with `--intervals` or `--response`. Differences still exit 1 and
print the first mismatch on stderr; incomparable reports exit 2 without JSON.

## Comparing visible intervals

Run `python -m tools.compare_replays baseline.json candidate.json --intervals`
on two comparable `--vram` reports. JSON on stdout lists the retraces where
the visible frame changed, counts by interval length and the longest interval
in retraces. Each build's `worst_pairs` lists all `[start, end]` retraces
where visible changes bracket that longest interval. For example, `[5, 8]`
means the image at 5 stayed unchanged through 7 and changed at 8.
`worst_delta` is candidate minus baseline. Fewer than two changes
leave `worst_pairs` empty and the worst interval and its delta `null`.
Unchanged retraces before the first and after the last change are separate;
a static run counts only as leading.
Any pixel change counts, including scenery. This does not measure pose deadlines
or input latency. Exit status remains 0 for parity, 1 for a visible or VRAM
difference (first mismatch on stderr), 2 for incomparable inputs.

## Comparing reviewed input responses

Inspect adjacent PNGs in each capture to identify the first visible action
caused by the selected key, ignoring unrelated animation. For example, if
`inputs[0]` was sent after retrace 3 and the action first appears at 8 and 9:

```sh
python -m tools.compare_replays baseline.json candidate.json --response 0 8 9
```

`responses` reports the logged edge and delays of 5 and 6 retraces (`delta`
+1, candidate minus baseline). Repeat `--response` for more edges or combine
with `--intervals`. The zero-based index distinguishes simultaneous keys.
With at least one selection, `response_summary` gives each disk's `worst`
delay in retraces and all tied input `indices` in selection order, without
duplicates. `worst_delta` subtracts the baseline maximum from the candidate
maximum, even when different keys caused them. It is not the largest per-key delta.
Check `regressed_indices` for keys that became slower even if the maximum
improved. Each input index appears once, in order of its first slowdown.
`largest_increase` gives the biggest slowdown in retraces, or zero when
`regressed_indices` is empty.

Only changed frames after the edge qualify; cleanup releases are excluded.
The tool checks for a pixel change, not attribution or earliest response.
Parity exit codes still apply, even when the response delays match.

## Comparing reviewed pose deadlines

Use the intended pose schedule, not the baseline's actual change times.
Review adjacent frames in both captures for the first appearance of each
scheduled pose. For example, for a 4/5-retrace sequence:

```sh
echo '[[4,4,6],[9,"hold"],[13,null,13],[18,18,null],[22,"transition"]]' > build/due.json
python -m tools.compare_replays baseline.json candidate.json --deadlines build/due.json
```

Rows are `[deadline, baseline arrival, candidate arrival]` in retraces from
the same capture origin. Use `null` for a pose not seen by capture end;
omit unreviewed deadlines. Mark planned holds and room transitions as shown.
Deadlines and each build's observed arrivals must independently increase
within 1 through the last captured retrace. Only changed frames qualify;
the reviewer must distinguish poses from unrelated changes.

Here the candidate misses deadlines 4 (two retraces late) and 18 (missing),
but recovers deadline 13. `new_misses` and `recovered` compare against the
other build at the same deadline. `worst_lateness` counts observed poses
only (zero for early/on-time, `null` if none observed). Missing and late
both count towards `misses`. Exclusions are listed separately. Parity exit
codes still apply; the schedule is evidence, not an automatic release gate.

`lost_poses` lists deadlines where only the baseline showed the pose;
`restored_poses` lists those where only the candidate did (18 and 13,
respectively, above). A late pose still counts as visible: `[4,6,null]`
reports a loss at 4 but no new miss, since both builds missed the deadline.

`regressed_deadlines` lists deadlines where both poses appeared but the
candidate was further behind schedule. `largest_lateness_increase` is the
largest such increase in retraces, or zero if none. For example, `[7,8,11]`
adds deadline 7 and an increase of 3 even though both builds missed it.
Early arrivals count as on time, so `[14,12,15]` adds only 1 retrace.

Each disk's `pose_intervals` measures retraces between consecutive reviewed
arrivals, not every screen change as in `--intervals`. `interval_counts`
counts each gap length, `worst` gives the longest gap, and `worst_pairs`
lists all tied `[start, end]` arrival retraces. Holds and transitions break
the sequence for both disks; a missing pose breaks it only for that disk.
Without a complete pair the counts and pairs are empty and `worst` is `null`.

`longer_pose_intervals` compares the same two consecutive deadlines on both
disks. For example, `{"deadlines": [1, 6], "baseline": 4, "candidate": 5}`
marks a gap that grew by one retrace, even if both poses arrived on time.
Holds, transitions and missing arrivals on either disk break the comparison.
`largest_interval_increase` is zero if no matched gap grew. Review increases
alongside the schedule: a longer gap alone does not imply a missed deadline.

## Scope and limitations

This tool provides replay/capture diagnostics for M0-RES02 and PERF-07(a). It
does not implement a cadence budget gate, isolated probe profiling
(`tools/profile_scene.py` covers probe stage boundaries), hardware timing
claims, or automated physical-hardware verification. Emulator observations
must still be labeled as emulator evidence, and reported coverage gaps must be
listed rather than inferred as passed.
