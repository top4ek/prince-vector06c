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


def compare(baseline, candidate, *, windows=None):
    """Return the first difference; optionally collect all runs by channel."""
    left, right = conditions(baseline), conditions(candidate)
    for field in left:
        if left[field] != right[field]:
            raise ValueError(f'different {field}')
    first = None
    # Validate the tail even if a difference was found early.
    pairs = zip(samples(baseline), samples(candidate), strict=True)
    for index, (a, b) in enumerate(pairs):
        if a == b or (first is not None and windows is None):
            continue
        changes = []
        if a[0] != b[0]:
            changes.append('visible frame')
        if a[1] != b[1]:
            changes.append('VRAM')
        for weight, x, y in zip(PLANES, a[2], b[2]):
            if x != y:
                changes.append(f'plane {weight}')
        if first is None:
            first = f"retrace {index}: {', '.join(changes)}"
        if windows is not None:
            for channel in changes:
                runs = windows.get(channel)
                if runs is None:
                    runs = windows[channel] = []
                if runs and runs[-1]['end'] == index - 1:
                    runs[-1]['end'] = index
                else:
                    runs.append({'start': index, 'end': index})
    if windows is not None:
        last = len(baseline['frames'])
        for runs in windows.values():
            for run in runs:
                run['recovered_at'] = run['end'] + 1 if run['end'] < last else None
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


def response_latency(baseline, candidate, index, left, right):
    """Measure a reviewed action after a matched key edge, in retraces."""
    if not 0 <= index < len(baseline['inputs']):
        raise ValueError('input index outside replay')
    edge = baseline['inputs'][index]
    start = edge['retrace']
    if edge.get('cleanup') or not 0 <= start < len(baseline['frames']):
        raise ValueError('expected a measured input edge')
    for name, report, end in (('baseline', baseline, left), ('candidate', candidate, right)):
        frames = report['frames']
        if not start < end <= len(frames):
            raise ValueError(f'{name}: select a captured retrace after the input')
        previous = (frames[end - 2]['frame_sha256'] if end > 1
                    else report['initial']['frame']['sha256'])
        if frames[end - 1]['frame_sha256'] == previous:
            raise ValueError(f'{name}: no visible change at retrace {end}')
    return {'index': index, 'edge': edge, 'baseline': left - start,
            'candidate': right - start, 'delta': right - left}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--windows', action='store_true',
                        help='print mismatch ranges and recovery retraces by channel as JSON')
    parser.add_argument('--intervals', action='store_true',
                        help='print visible change intervals as JSON on stdout')
    parser.add_argument('--response', nargs=3, type=int, action='append',
                        metavar=('INPUT_INDEX', 'BASE_FRAME', 'CAND_FRAME'),
                        help='compare reviewed action retraces for a zero-based input index')
    result = {}
    args = parser.parse_args()
    try:
        baseline = json.loads(args.baseline.read_text())
        candidate = json.loads(args.candidate.read_text())
        if args.windows:
            result['windows'] = {}
        difference = compare(baseline, candidate, windows=result.get('windows'))
        if args.response:
            result['responses'] = [response_latency(baseline, candidate, *selection)
                                   for selection in args.response]
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        parser.error(f'incomparable reports: {exc}')
    if args.intervals:
        left = visible_intervals(baseline)
        right = visible_intervals(candidate)
        delta = None
        if left['worst'] is not None and right['worst'] is not None:
            delta = right['worst'] - left['worst']
        result.update(baseline=left, candidate=right, worst_delta=delta)
    if result:
        print(json.dumps(result))
    if difference:
        parser.exit(1, difference + '\n')
    if not result:
        print(f"Visible frames and VRAM match at retraces 0–{len(baseline['frames'])}")


if __name__ == '__main__':
    main()
