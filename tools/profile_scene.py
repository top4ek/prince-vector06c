"""Measure stage boundaries with v6emul's emulated CPU cycle counter.

``root`` is the project root; the assembler runs in ``src/`` with generated
files resolved from ``build/``.  FDD media paths must be absolute.
"""
from concurrent.futures import ThreadPoolExecutor
import re
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path


def _measure(root, placements, media, stages, previous, dx_delta=None, gate_phases=None):
    dx_delta = dx_delta or {}
    src = root / 'src'
    build = root / 'build'
    with TemporaryDirectory(prefix='vector-profile-') as tmp:
        def measure_pose(job):
            case, placement, pose, checkpoints = job
            rom = Path(tmp) / f'{case}-{pose}.rom'
            cycles = []
            for stage in checkpoints:
                prior = previous[pose]
                # The phase before compose is one behind the rendered phase.
                gate = 31 if gate_phases is None else gate_phases[case][pose]
                subprocess.run(['v6asm', '-q', '-I', str(build), '-D', f'POSE={pose}',
                                '-D', f'PREVIOUS_POSE={prior}',
                                '-D', f'BEFORE_PREVIOUS_POSE={previous[prior]}',
                                '-D', f'PROFILE_DX_DELTA={dx_delta.get(pose, 0) & 255}',
                                '-D', f'PROFILE_GATE_PHASE={gate}',
                                '-D', f'PROFILE={stage}', *placement, '-o', str(rom), 'prototype.asm'],
                               cwd=src, check=True, stdout=subprocess.DEVNULL)
                log = subprocess.check_output(['v6emul', '-rom', str(rom), *media, '-speed', 'max',
                                               '--halt-exit', '--dump-cpu'], text=True, timeout=10)
                match = re.search(r'CC=(\d+)', log)
                if not match or int(match[1]) < 100_000:
                    raise RuntimeError(f'No rendering checkpoint: {log}')
                cycles.append(int(match[1]))
            return dict(zip(checkpoints, cycles, strict=True))

        with ThreadPoolExecutor(max_workers=8) as pool:
            return list(pool.map(measure_pose, (
                (case, placement, pose, checkpoints)
                for case, placement in enumerate(placements)
                for pose, checkpoints in stages.items()
            )))


# The next buffer must be ready by the IRQ, not by the ensuing commit.
# Reserve the nominal 208 raster lines before the previous pose's commit.
SHORT_BUDGET = 4 * 59904 - 208 * 192


def measure(root, frame_count, placement, media, strike_start, parry_start, predecessors):
    previous = [(pose - 1) % frame_count for pose in range(frame_count)]
    if parry_start < frame_count:
        previous[parry_start] = strike_start - 1
    for pose, prior in predecessors.items():
        previous[pose] = prior
    samples = _measure(root, [placement], media,
                       dict.fromkeys(range(frame_count), range(1, 6)), previous)
    rows = [(s[2] - s[1], s[4] - s[3], s[5] - s[4], s[5] - s[3]) for s in samples]
    print('pose,prepare,gate_background,sprites,commit')
    for i, row in enumerate(rows):
        print(i, *row, sep=',')
    for label, column in (('preparation', 0), ('commit', 3)):
        worst = max(range(frame_count), key=lambda i: rows[i][column])
        print(f'Worst {label}: pose {worst}, {rows[worst][column]} cycles')
    slack, pose = min((SHORT_BUDGET - row[0] - rows[previous[i]][3], i)
                      for i, row in enumerate(rows))
    print(f'Minimum 4-retrace margin before IRQ/loop overhead: pose {pose}, {slack:+d} cycles')


def measure_strike_matrix(root, frame_count, placement, media, first_strike, strike_end):
    """Profile every independent X phase for the transitions within a strike."""
    shifts = [(prince, guard) for prince in range(8) for guard in range(-2, 6)]
    placements = [[*placement, '-D', f'SCENE_DX={prince}',
                   '-D', f'GUARD_DX={guard & 255}'] for prince, guard in shifts]
    stages = {first_strike: (3, 5), strike_end - 1: (1, 2)}
    for pose in range(first_strike + 1, strike_end - 1):
        stages[pose] = (1, 2, 3, 5)
    previous = [(pose - 1) % frame_count for pose in range(frame_count)]
    samples = iter(_measure(root, placements, media, stages, previous))
    rows = []
    print('prince_dx,guard_dx,pose,prepare,previous_commit,margin')
    for prince, guard in shifts:
        timings = {pose: next(samples) for pose in stages}
        for pose in range(first_strike + 1, strike_end):
            current, prior = timings[pose], timings[pose - 1]
            prepare = current[2] - current[1]
            commit = prior[5] - prior[3]
            margin = SHORT_BUDGET - prepare - commit
            rows.append((margin, pose, prince, guard))
            print(prince, guard, pose, prepare, commit, margin, sep=',')
    margin, pose, prince, guard = min(rows)
    print(f'Minimum 4-retrace margin before IRQ/loop overhead: pose {pose}, '
          f'prince X {prince:+d}, guard X {guard:+d}, {margin:+d} cycles')
    print(f'Negative margins: {sum(row[0] < 0 for row in rows)}/{len(rows)}')


def measure_step_matrix(root, frame_count, placement, media, stance, steps):
    """Measure footwork with the old X in dirty bounds and the new X on return."""
    shifts = [(prince, guard) for prince in range(-8, 0) for guard in range(-1, 7)]
    placements = [[*placement, '-D', f'SCENE_DX={prince & 255}',
                   '-D', f'GUARD_DX={guard & 255}'] for prince, guard in shifts]
    print('action,prince_dx,guard_dx,from_pose,to_pose,prepare,previous_commit,margin')
    for action, start, end, delta in steps:
        path = [stance, *range(start, end), stance]
        previous = list(range(frame_count))
        for prior, pose in zip(path, path[1:]):
            previous[pose] = prior
        # Stance has two histories: one for entry and one for the return.
        stages = {pose: (1, 2, 3, 5) for pose in path[1:-1]}
        # For preparation of the first step, stance follows itself.
        previous[stance] = stance
        samples = iter(_measure(root, placements, media, stages, previous))
        previous[stance] = path[-2]
        returns = _measure(root, placements, media, {stance: (1, 2)}, previous, {stance: delta})
        rows = []
        for (prince, guard), return_sample in zip(shifts, returns, strict=True):
            timings = {pose: next(samples) for pose in stages}
            entry = timings[start]
            # Input takes the immediate-action path, not the four-retrace path.
            print(action, prince, guard, stance, start, entry[2] - entry[1], '', '', sep=',')
            for prior, pose in zip(path[1:], path[2:]):
                current = return_sample if pose == stance else timings[pose]
                committed = timings[prior]
                prepare = current[2] - current[1]
                commit = committed[5] - committed[3]
                margin = SHORT_BUDGET - prepare - commit
                print(action, prince, guard, prior, pose, prepare, commit, margin, sep=',')
                rows.append((margin, prior, pose, prince, guard))
        margin, prior, pose, prince, guard = min(rows)
        print(f'{action}: minimum continuation/return margin {margin:+d} cycles '
              f'({prior}->{pose}, prince X {prince:+d}, guard X {guard:+d}); '
              f'negative margins: {sum(row[0] < 0 for row in rows)}/{len(rows)}')


def measure_gate_step(root, frame_count, placement, media, final_advance):
    """Measure consecutive gate phases on the last internal advance transition."""
    prior = final_advance - 1
    previous = [(pose - 1) % frame_count for pose in range(frame_count)]
    phases = [{prior: (gate - 1) % 32, final_advance: gate} for gate in range(32)]
    stages = {prior: (3, 5), final_advance: (1, 2)}
    samples = iter(_measure(root, [placement] * len(phases), media, stages, previous,
                            gate_phases=phases))
    margins = []
    print('previous_gate_phase,next_gate_phase,prepare,previous_commit,margin')
    for gate in range(32):
        commit, prepare = next(samples), next(samples)
        commit_cycles = commit[5] - commit[3]
        prepare_cycles = prepare[2] - prepare[1]
        margin = SHORT_BUDGET - commit_cycles - prepare_cycles
        margins.append((margin, gate))
        print(gate, (gate + 1) % 32, prepare_cycles, commit_cycles, margin, sep=',')
    margin, gate = min(margins)
    print(f'Minimum 4-retrace margin before IRQ/loop overhead: '
          f'gate {gate} → {(gate + 1) % 32}, {margin:+d} cycles')
