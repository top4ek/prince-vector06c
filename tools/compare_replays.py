"""Compare two tools.replay --vram reports for exact renderer parity."""

import argparse
import json
from pathlib import Path
import re

from tools.replay import (PLANE_SIZE, SCHEMA_VERSION, VRAM_BASE, VRAM_PLANES,
                          VRAM_SIZE, _vram_snapshot)


PLANES = tuple(weight for weight, _ in VRAM_PLANES)


def digest(value):
    if not re.fullmatch('[0-9a-f]{64}', value):
        raise ValueError('invalid SHA-256')
    return value


def _staging_key(write):
    address = write['address']
    data = write['data']
    symbol = write['symbol']
    if not isinstance(data, list) or not data or any(
            type(byte) is not int or not 0 <= byte <= 255 for byte in data):
        raise ValueError('invalid staging bytes')
    if type(address) is not int or not 0 <= address <= 0x10000 - len(data):
        raise ValueError('invalid staging address range')
    # Only named targets can relocate between builds.
    if symbol is None:
        return address, data
    if not isinstance(symbol, str) or not symbol:
        raise ValueError('invalid staging symbol')
    return symbol, data


def conditions(report):
    if report['schema'] != SCHEMA_VERSION or report['capture']['vram'] is not True:
        raise ValueError('expected a current tools.replay --vram report')
    provenance = report['provenance']
    emulator = provenance['emulator']
    if not emulator['version']:
        raise ValueError('missing emulator version')
    # Compare flags (including extra arguments), not paths in separate worktrees.
    args = provenance['emulator_argv'][1:]
    for flag, source in (('--boot-rom', 'boot_rom'), ('-fdd', 'disk')):
        path = provenance[source]['path']
        if not isinstance(path, str) or not path or args.count(flag) != 1:
            raise ValueError(f'expected one {flag} with a recorded path')
        index = args.index(flag) + 1
        if index == len(args) or args[index] != path:
            raise ValueError(f'{flag} does not match recorded {source} path')
        args[index] = None
    # List equality alone treats false and 0.0 as retrace zero.
    previous = 0
    last = len(report['frames'])
    for index, edge in enumerate(report['inputs']):
        if not isinstance(edge, dict) or type(edge.get('retrace')) is not int:
            raise ValueError(f'expected integer retrace for input {index}')
        if not previous <= edge['retrace'] <= last:
            raise ValueError(f'out-of-range or unordered retrace for input {index}')
        scancode = edge.get('scancode')
        if type(scancode) is not int or not 0 <= scancode <= 255:
            raise ValueError(f'expected byte scancode for input {index}')
        if edge.get('action') not in ('down', 'up'):
            raise ValueError(f'expected down or up for input {index}')
        previous = edge['retrace']
    frame = report['initial']['frame']
    for axis in ('width', 'height'):
        value = frame[axis]
        if type(value) is not int or value <= 0:
            raise ValueError(f'expected positive integer frame {axis}')
    return {
        'scenario': digest(report['scenario']['sha256']),
        'boot ROM': digest(provenance['boot_rom']['sha256']),
        'emulator': (emulator['version'], emulator['protocol_version'], args),
        'boot': report['boot'],
        'staging': [_staging_key(s) for s in report['staging']],
        'inputs': report['inputs'],
        'capture': report['capture'],
        'dimensions': (frame['width'], frame['height']),
    }


def samples(report):
    frames = report['frames']
    count = report['scenario']['frames']
    if type(count) is not int or not frames or len(frames) != count:
        raise ValueError('incomplete replay')
    for index in range(len(frames) + 1):
        if index == 0:
            entry = report['initial']
            visible = entry['frame']['sha256']
        else:
            entry = frames[index - 1]
            if type(entry['retrace']) is not int or entry['retrace'] != index:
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


def _interval_stats():
    return {'interval_counts': {}, 'worst': None, 'worst_pairs': []}


def _record_interval(stats, start, end):
    gap = end - start
    counts = stats['interval_counts']
    counts[gap] = counts.get(gap, 0) + 1
    if stats['worst'] is None or gap > stats['worst']:
        stats['worst'] = gap
        stats['worst_pairs'].clear()
    if gap == stats['worst']:
        stats['worst_pairs'].append([start, end])


def visible_intervals(report):
    """Count complete change-to-change gaps in a validated replay."""
    previous = report['initial']['frame']['sha256']
    changes = []
    stats = _interval_stats()
    for frame in report['frames']:
        current = frame['frame_sha256']
        if current == previous:
            continue
        index = frame['retrace']
        if changes:
            _record_interval(stats, changes[-1], index)
        changes.append(index)
        previous = current
    count = len(report['frames'])
    return {
        'changes': changes,
        **stats,
        'leading_unchanged': changes[0] - 1 if changes else count,
        'trailing_unchanged': count - changes[-1] if changes else 0,
    }


def _require_change(report, name, end):
    frames = report['frames']
    previous = (frames[end - 2]['frame_sha256'] if end > 1
                else report['initial']['frame']['sha256'])
    if frames[end - 1]['frame_sha256'] == previous:
        raise ValueError(f'{name}: no visible change at retrace {end}')


def reviewed_deadlines(baseline, candidate, schedule):
    """Compare reviewed pose arrivals, not arbitrary full-screen changes."""
    if not isinstance(schedule, list) or not schedule:
        raise ValueError('expected a nonempty deadline list')
    names = ('baseline', 'candidate')
    result = {name: {'late': [], 'missing': [], 'worst_lateness': None,
                     'pose_intervals': _interval_stats()}
              for name in names}
    result.update(excluded=[], new_misses=[], recovered=[], lost_poses=[], restored_poses=[])
    result.update(regressed_deadlines=[], largest_lateness_increase=0)
    result.update(longer_pose_intervals=[], largest_interval_increase=0)
    previous_due = 0
    previous = dict.fromkeys(names, 0)
    adjacent = {}
    for row in schedule:
        if not isinstance(row, list) or len(row) not in (2, 3):
            raise ValueError('expected [due, baseline, candidate] or [due, reason]')
        due = row[0]
        if type(due) is not int or not previous_due < due <= len(baseline['frames']):
            raise ValueError(f'invalid or unordered deadline: {due}')
        start_due, previous_due = previous_due, due
        if len(row) == 2:
            if row[1] not in ('hold', 'transition'):
                raise ValueError('expected hold or transition')
            result['excluded'].append(row)
            adjacent.clear()
            continue
        missed = []
        baseline_delay = None
        baseline_gap = None
        for name, report, arrival in zip(names, (baseline, candidate), row[1:]):
            stats = result[name]
            if arrival is None:
                stats['missing'].append(due)
                adjacent.pop(name, None)
                missed.append(True)
                continue
            if type(arrival) is not int or not previous[name] < arrival <= len(report['frames']):
                raise ValueError(f'{name}: invalid or unordered arrival at deadline {due}')
            _require_change(report, name, arrival)
            if name in adjacent:
                _record_interval(stats['pose_intervals'], adjacent[name], arrival)
                gap = arrival - adjacent[name]
                if name == 'baseline':
                    baseline_gap = gap
                elif baseline_gap is not None and gap > baseline_gap:
                    result['longer_pose_intervals'].append({
                        'deadlines': [start_due, due], 'baseline': baseline_gap, 'candidate': gap,
                    })
                    result['largest_interval_increase'] = max(
                        result['largest_interval_increase'], gap - baseline_gap)
            adjacent[name] = arrival
            previous[name] = arrival
            delay = max(0, arrival - due)
            if name == 'baseline':
                baseline_delay = delay
            elif baseline_delay is not None and delay > baseline_delay:
                result['regressed_deadlines'].append(due)
                result['largest_lateness_increase'] = max(
                    result['largest_lateness_increase'], delay - baseline_delay)
            stats['worst_lateness'] = max(stats['worst_lateness'] or 0, delay)
            if delay:
                stats['late'].append({'due': due, 'arrival': arrival, 'delay': delay})
            missed.append(delay > 0)
        if missed[0] != missed[1]:
            result['new_misses' if missed[1] else 'recovered'].append(due)
        if row[1] is not None and row[2] is None:
            result['lost_poses'].append(due)
        elif row[1] is None and row[2] is not None:
            result['restored_poses'].append(due)
    for name in names:
        stats = result[name]
        stats['misses'] = len(stats['late']) + len(stats['missing'])
    return result


def response_latency(baseline, candidate, index, left, right):
    """Measure a reviewed action after a matched key edge, in retraces."""
    if not 0 <= index < len(baseline['inputs']):
        raise ValueError('input index outside replay')
    edge = baseline['inputs'][index]
    start = edge['retrace']
    if edge.get('cleanup') or not 0 <= start < len(baseline['frames']):
        raise ValueError('expected a measured input edge')
    for name, report, end in (('baseline', baseline, left), ('candidate', candidate, right)):
        # JSON true and 1.0 compare equal to 1, even inside matched input lists.
        if type(report['inputs'][index]['retrace']) is not int:
            raise ValueError(f'{name}: expected integer retrace for input {index}')
        if end is None:
            continue
        frames = report['frames']
        if not start < end <= len(frames):
            raise ValueError(f'{name}: select a captured retrace after the input')
        _require_change(report, name, end)
    return {'index': index, 'edge': edge,
            'baseline': None if left is None else left - start,
            'candidate': None if right is None else right - start,
            'delta': None if left is None or right is None else right - left}


def _response_summary(responses):
    reviewed = {}
    for row in responses:
        index = row['index']
        if reviewed.setdefault(index, row) != row:
            raise ValueError(f'conflicting first responses for input {index}')
    responses = reviewed.values()
    summary = {}
    if any(row['delta'] is None for row in responses):
        groups = {'lost_indices': {}, 'restored_indices': {}, 'missing_both_indices': {}}
        paired = []
        for row in responses:
            if row['delta'] is not None:
                paired.append(row)
            elif row['baseline'] is not None:
                groups['lost_indices'][row['index']] = None
            elif row['candidate'] is not None:
                groups['restored_indices'][row['index']] = None
            else:
                groups['missing_both_indices'][row['index']] = None
        summary.update({key: list(indices) for key, indices in groups.items()})
        responses = paired
    for side in ('baseline', 'candidate'):
        worst = max((row[side] for row in responses), default=None)
        indices = dict.fromkeys(row['index'] for row in responses if row[side] == worst)
        summary[side] = {'worst': worst, 'indices': list(indices)}
    summary['worst_delta'] = (summary['candidate']['worst'] - summary['baseline']['worst']
                              if responses else None)
    slower = {}
    for row in responses:
        if row['delta'] > 0:
            index = row['index']
            slower[index] = max(slower.get(index, 0), row['delta'])
    summary['regressed_indices'] = list(slower)
    summary['largest_increase'] = max(slower.values(), default=0 if responses else None)
    return summary


def _verified_dump(report, directory, retrace):
    if not 0 <= retrace <= len(report['frames']):
        raise ValueError(f'retrace {retrace} outside capture')
    entry = report['initial'] if retrace == 0 else report['frames'][retrace - 1]
    path = Path(directory) / f'vram-{retrace:04d}.bin'
    raw = path.read_bytes()
    if len(raw) != VRAM_SIZE:
        raise ValueError(f'{path}: expected {VRAM_SIZE} bytes')
    snapshot = _vram_snapshot(raw, 0, 0)
    for field in ('sha256', 'planes'):
        if snapshot[field] != entry['vram'][field]:
            raise ValueError(f'{path}: {field} mismatch')
    return raw


def _pixel_bounds(mask):
    count = 0
    left = top = 256
    right = bottom = -1
    for offset, bits in enumerate(mask):
        if not bits:
            continue
        x = (offset >> 8) * 8
        y = 255 - (offset & 255)
        count += bits.bit_count()
        left = min(left, x + 8 - bits.bit_length())
        right = max(right, x + 8 - (bits & -bits).bit_length())
        top = min(top, y)
        bottom = max(bottom, y)
    return {'count': count, 'bounds': [left, top, right, bottom] if count else None}


def _index_changes(a, b, union):
    """Count directed physical index changes, not palette RGB changes."""
    planes = [(int(weight), address - VRAM_BASE) for weight, address in VRAM_PLANES]
    counts = {}
    for offset, bits in enumerate(union):
        while bits:
            bit = bits & -bits
            bits ^= bit
            before = after = 0
            for weight, start in planes:
                if a[start + offset] & bit:
                    before |= weight
                if b[start + offset] & bit:
                    after |= weight
            pair = before, after
            counts[pair] = counts.get(pair, 0) + 1
    return [{'baseline': old, 'candidate': new, 'count': count}
            for (old, new), count in sorted(counts.items())]


def _pixels(baseline, candidate, retrace, base_dir, candidate_dir):
    a = _verified_dump(baseline, base_dir, retrace)
    b = _verified_dump(candidate, candidate_dir, retrace)
    union = bytearray(PLANE_SIZE)
    mask = bytearray(PLANE_SIZE)
    planes = {}
    for weight, address in VRAM_PLANES:
        start = address - VRAM_BASE
        for i in range(PLANE_SIZE):
            mask[i] = a[start + i] ^ b[start + i]
            union[i] |= mask[i]
        planes[weight] = _pixel_bounds(mask)
    return {'retrace': retrace, 'planes': planes, 'union': _pixel_bounds(union),
            'index_changes': _index_changes(a, b, union)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--pixels', nargs=3, metavar=('RETRACE', 'BASE_DIR', 'CAND_DIR'),
                        help='compare raw replay artifacts (0 = initial); report physical '
                             'index changes (baseline to candidate), counts and inclusive '
                             '[left, top, right, bottom] in unscrolled 256x256 VRAM')
    parser.add_argument('--identity', action='store_true',
                        help='include disk hashes and shared replay identity in JSON')
    parser.add_argument('--windows', action='store_true',
                        help='print mismatch ranges and recovery retraces by channel as JSON')
    parser.add_argument('--intervals', action='store_true',
                        help='print visible change intervals as JSON on stdout')
    parser.add_argument('--deadlines', type=Path,
                        help='compare reviewed pose arrivals from a JSON schedule')
    parser.add_argument('--response', nargs=3, action='append',
                        metavar=('INPUT_INDEX', 'BASE_FRAME', 'CAND_FRAME'),
                        help='compare first action retraces per zero-based input index; '
                             'repeated reviews must agree; '
                             'use missing for absent actions (only pairs count toward latency)')
    result = {}
    args = parser.parse_args()
    try:
        baseline = json.loads(args.baseline.read_text())
        candidate = json.loads(args.candidate.read_text())
        if args.windows:
            result['windows'] = {}
        difference = compare(baseline, candidate, windows=result.get('windows'))
        if args.pixels:
            index, base_dir, candidate_dir = args.pixels
            result['pixels'] = _pixels(baseline, candidate, int(index), base_dir, candidate_dir)
        if args.identity:
            provenance = baseline['provenance']
            emulator = provenance['emulator']
            result['identity'] = {
                'baseline_disk_sha256': digest(provenance['disk']['sha256']),
                'candidate_disk_sha256': digest(candidate['provenance']['disk']['sha256']),
                'scenario_sha256': baseline['scenario']['sha256'],
                'boot_rom_sha256': provenance['boot_rom']['sha256'],
                'emulator_version': emulator['version'],
                'protocol_version': emulator['protocol_version'],
                'retraces': len(baseline['frames']),
            }
        if args.deadlines:
            result['deadlines'] = reviewed_deadlines(
                baseline, candidate, json.loads(args.deadlines.read_text()))
        if args.response:
            result['responses'] = [
                response_latency(baseline, candidate, int(index),
                                 None if left == 'missing' else int(left),
                                 None if right == 'missing' else int(right))
                for index, left, right in args.response]
            result['response_summary'] = _response_summary(result['responses'])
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
