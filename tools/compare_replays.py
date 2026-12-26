"""Compare two tools.replay --vram reports for exact renderer parity."""

import argparse
import json
from pathlib import Path
import re

from tools.replay import SCHEMA_VERSION, VRAM_PLANES


PLANES = tuple(weight for weight, _ in VRAM_PLANES)


def digest(value):
    if not re.fullmatch('[0-9a-f]{64}', value):
        raise ValueError('invalid SHA-256')
    return value


def conditions(report):
    if report['schema'] != SCHEMA_VERSION or report['capture']['vram'] is not True:
        raise ValueError('expected a current tools.replay --vram report')
    provenance = report['provenance']
    emulator = provenance['emulator']
    if not emulator['version']:
        raise ValueError('missing emulator version')
    # Compare flags (including extra arguments), not paths in separate worktrees.
    args = provenance['emulator_argv'][1:]
    for flag in ('--boot-rom', '-fdd'):
        args[args.index(flag) + 1] = None
    frame = report['initial']['frame']
    return {
        'scenario': digest(report['scenario']['sha256']),
        'boot ROM': digest(provenance['boot_rom']['sha256']),
        'emulator': (emulator['version'], emulator['protocol_version'], args),
        'boot': report['boot'],
        'staging': [(s['symbol'], s['data']) for s in report['staging']],
        'inputs': report['inputs'],
        'capture': report['capture'],
        'dimensions': (frame['width'], frame['height']),
    }


def samples(report):
    frames = report['frames']
    if not frames or len(frames) != report['scenario']['frames']:
        raise ValueError('incomplete replay')
    for index in range(len(frames) + 1):
        if index == 0:
            entry = report['initial']
            visible = entry['frame']['sha256']
        else:
            entry = frames[index - 1]
            if entry['retrace'] != index:
                raise ValueError(f'expected retrace {index}')
            visible = entry['frame_sha256']
        vram = entry['vram']
        yield (digest(visible), digest(vram['sha256']),
               tuple(digest(vram['planes'][weight]) for weight in PLANES))


def compare(baseline, candidate):
    left, right = conditions(baseline), conditions(candidate)
    for field in left:
        if left[field] != right[field]:
            raise ValueError(f'different {field}')
    first = None
    # Validate the tail even if a difference was found early.
    pairs = zip(samples(baseline), samples(candidate), strict=True)
    for index, (a, b) in enumerate(pairs):
        if a == b or first is not None:
            continue
        changes = []
        if a[0] != b[0]:
            changes.append('visible frame')
        if a[1] != b[1]:
            changes.append('VRAM')
        for weight, x, y in zip(PLANES, a[2], b[2]):
            if x != y:
                changes.append(f'plane {weight}')
        first = f"retrace {index}: {', '.join(changes)}"
    return first


def visible_intervals(report):
    """Count complete change-to-change gaps in a validated replay."""
    previous = report['initial']['frame']['sha256']
    changes = []
    histogram = {}
    for frame in report['frames']:
        current = frame['frame_sha256']
        if current == previous:
            continue
        index = frame['retrace']
        if changes:
            gap = index - changes[-1]
            histogram[gap] = histogram.get(gap, 0) + 1
        changes.append(index)
        previous = current
    count = len(report['frames'])
    return {
        'changes': changes,
        'interval_counts': histogram,
        'worst': max(histogram, default=None),
        'leading_unchanged': changes[0] - 1 if changes else count,
        'trailing_unchanged': count - changes[-1] if changes else 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--intervals', action='store_true',
                        help='print visible change intervals as JSON on stdout')
    args = parser.parse_args()
    try:
        baseline = json.loads(args.baseline.read_text())
        candidate = json.loads(args.candidate.read_text())
        difference = compare(baseline, candidate)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        parser.error(f'incomparable reports: {exc}')
    if args.intervals:
        left = visible_intervals(baseline)
        right = visible_intervals(candidate)
        delta = None
        if left['worst'] is not None and right['worst'] is not None:
            delta = right['worst'] - left['worst']
        print(json.dumps({'baseline': left, 'candidate': right, 'worst_delta': delta}))
    if difference:
        parser.exit(1, difference + '\n')
    if not args.intervals:
        print(f"Visible frames and VRAM match at retraces 0–{len(baseline['frames'])}")


if __name__ == '__main__':
    main()
