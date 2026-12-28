import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.compare_replays import compare, response_latency, reviewed_deadlines, visible_intervals
from tools.replay import _vram_snapshot


def report(disk):
    def snapshot():
        return {'sha256': 'a' * 64, 'planes': {p: 'b' * 64 for p in '1248'}}

    return {
        'schema': 1, 'scenario': {'sha256': 'c' * 64, 'frames': 2},
        'provenance': {
            'disk': {'path': disk}, 'boot_rom': {'path': 'boot', 'sha256': 'd' * 64},
            'emulator': {'version': '1', 'protocol_version': 2},
            'emulator_argv': ['v6emul', '--boot-rom', 'boot', '-fdd', disk],
        },
        'capture': {'vram': True}, 'inputs': [], 'boot': {}, 'staging': [],
        'initial': {'frame': {'width': 1, 'height': 1, 'sha256': 'e' * 64},
                    'vram': snapshot()},
        'frames': [{'retrace': i, 'frame_sha256': 'e' * 64, 'vram': snapshot()}
                   for i in (1, 2)],
    }


class CompareReplays(unittest.TestCase):
    def setUp(self):
        self.a = report('baseline.fdd')
        self.b = report('candidate.fdd')

    def test_pixel_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = [root / name for name in ('base.json', 'candidate.json')]
            raw = bytearray(32768)
            for path, capture in zip(paths, (self.a, self.b)):
                path.with_suffix('').mkdir()
                capture['initial']['vram'] = _vram_snapshot(raw, 0, 0)
                (path.with_suffix('') / 'vram-0000.bin').write_bytes(raw)
                path.write_text(json.dumps(capture))

            def run(index, status):
                result = subprocess.run(
                    [sys.executable, '-m', 'tools.compare_replays', *paths, '--pixels',
                     str(index), *(p.with_suffix('') for p in paths)],
                    capture_output=True, text=True)
                self.assertEqual(result.returncode, status, result.stderr)
                if status != 2:
                    return json.loads(result.stdout)['pixels']
                self.assertIn('incomparable reports', result.stderr)

            initial = run(0, 0)
            self.assertEqual(initial['union'], {'count': 0, 'bounds': None})
            self.assertEqual(initial['index_changes'], [])
            run(-1, 2)
            run(3, 2)
            run(2, 2)  # missing files
            dump = root / 'candidate/vram-0002.bin'
            (root / 'base/vram-0002.bin').write_bytes(raw)
            self.a['frames'][1]['vram'] = _vram_snapshot(raw, 0, 0)
            paths[0].write_text(json.dumps(self.a))
            dump.write_bytes(b'bad')
            run(2, 2)
            dump.write_bytes(raw)
            raw[255] = 0x81
            raw[8192 + 255] = 1
            raw[8192 + 511] = 128
            raw[3 * 8192 + 31 * 256] = 1
            self.b['frames'][1]['vram'] = _vram_snapshot(raw, 0, 0)
            paths[1].write_text(json.dumps(self.b))
            run(2, 2)  # stale dump
            dump.write_bytes(raw)
            pixels = run(2, 1)
            self.assertEqual(pixels['union'], {'count': 4, 'bounds': [0, 0, 255, 255]})
            self.assertEqual(pixels['planes']['4'], {'count': 2, 'bounds': [7, 0, 8, 0]})
            self.assertEqual(pixels['planes']['1']['bounds'], [255, 255, 255, 255])
            self.assertIsNone(pixels['planes']['2']['bounds'])
            self.assertEqual(pixels['index_changes'], [
                {'baseline': 0, 'candidate': index, 'count': 1}
                for index in (1, 4, 8, 12)])

            # Keep the high bit at x=7 and change both low planes at x=7,8.
            base = bytearray(32768)
            base[255] = 1
            base[2 * 8192 + 255] = 1
            base[2 * 8192 + 511] = 128
            base[3 * 8192] = 3
            (root / 'base/vram-0002.bin').write_bytes(base)
            self.a['frames'][1]['vram'] = _vram_snapshot(base, 0, 0)
            paths[0].write_text(json.dumps(self.a))
            changes = [(0, 1, 1), (0, 8, 1), (1, 0, 2), (2, 4, 1), (10, 12, 1)]
            for expected in (changes, sorted((b, a, n) for a, b, n in changes)):
                pixels = run(2, 1)
                self.assertEqual(pixels['union']['count'], 6)
                self.assertEqual(pixels['index_changes'], [
                    {'baseline': a, 'candidate': b, 'count': n} for a, b, n in expected])
                paths.reverse()

    def identity(self, status, *options):
        with tempfile.TemporaryDirectory() as directory:
            paths = [Path(directory) / name for name in ('base.json', 'candidate.json')]
            for path, capture in zip(paths, (self.a, self.b)):
                path.write_text(json.dumps(capture))
            run = subprocess.run([sys.executable, '-m', 'tools.compare_replays',
                                  *paths, '--identity', '--intervals', *options],
                                 capture_output=True, text=True)
        self.assertEqual(run.returncode, status, run.stderr)
        return run.stdout

    def test_launch_paths_must_match_each_reports_own_files(self):
        for capture in (self.a, self.b):
            capture['provenance']['disk']['sha256'] = '1' * 64
        candidate = self.b['provenance']
        candidate['boot_rom']['path'] = candidate['emulator_argv'][2] = 'other/boot'
        self.identity(0)
        for capture in (self.a, self.b):
            provenance = capture['provenance']
            args = provenance['emulator_argv']
            for flag, source in (('--boot-rom', 'boot_rom'), ('-fdd', 'disk')):
                with self.subTest(source=source, disk=provenance['disk']['path']):
                    index = args.index(flag) + 1
                    path = args[index]
                    args[index] = 'wrong'
                    self.assertEqual(self.identity(2), '')
                    args[index] = provenance[source]['path'] = ''
                    self.assertEqual(self.identity(2), '')
                    args[index] = provenance[source]['path'] = path
                    args.extend([flag, path])
                    self.assertEqual(self.identity(2), '')
                    del args[-2:]

    def test_frame_dimensions_must_be_positive_integers(self):
        for capture in (self.a, self.b):
            capture['provenance']['disk']['sha256'] = '1' * 64
        self.identity(0)
        a, b = self.a['initial']['frame'], self.b['initial']['frame']
        for axis in ('width', 'height'):
            for left, right in ((True, 1), (1, 1.0), (0, 0), (-1, -1), (1, 2)):
                with self.subTest(axis=axis, left=left, right=right):
                    a[axis], b[axis] = left, right
                    self.assertEqual(self.identity(2), '')
            a[axis] = b[axis] = 1

    def test_matching_inputs_must_follow_replay_timeline(self):
        for capture in (self.a, self.b):
            capture['provenance']['disk']['sha256'] = '1' * 64
            capture['inputs'] = [
                {'retrace': 0, 'scancode': 79, 'action': 'down'},
                {'retrace': 0, 'scancode': 225, 'action': 'down'},
                {'retrace': 2, 'scancode': 79, 'action': 'up'},
            ]
        self.assertIsNone(compare(self.a, self.b))
        for times in ((-1, 0, 2), (0, 0, 3), (1, 0, 2)):
            with self.subTest(times=times):
                for capture in (self.a, self.b):
                    for edge, retrace in zip(capture['inputs'], times):
                        edge['retrace'] = retrace
                self.assertEqual(self.identity(2), '')

    def test_keyboard_edges_must_be_valid_before_pairing(self):
        for capture in (self.a, self.b):
            capture['inputs'] = [
                {'retrace': 0, 'scancode': 255, 'action': 'down'},
                {'retrace': 1, 'scancode': 0, 'action': 'down'},
                {'retrace': 2, 'scancode': 0, 'action': 'up'},
            ]
        self.assertIsNone(compare(self.a, self.b))
        for capture in (self.a, self.b):
            edge = capture['inputs'][1]
            for invalid in (False, 0.0):
                edge['scancode'] = invalid
                with self.assertRaisesRegex(ValueError, 'scancode'):
                    compare(self.a, self.b)
            edge['scancode'] = 0
        valid = self.a['inputs'][1]
        for key, values in [('scancode', (-1, 256, '0', None)),
                            ('action', ('press', 1, False, None))]:
            for value in values:
                with self.subTest(key=key, value=value):
                    edge = {**valid, key: value}
                    if value is None:
                        del edge[key]
                    self.a['inputs'][1] = self.b['inputs'][1] = edge
                    with self.assertRaisesRegex(ValueError, 'input 1'):
                        compare(self.a, self.b)

    def test_unreviewed_input_retraces_must_be_integers(self):
        for capture in (self.a, self.b):
            capture['provenance']['disk']['sha256'] = '1' * 64
            capture['inputs'] = [{'retrace': 0, 'scancode': key, 'action': 'down'}
                                 for key in (79, 225)]
            capture['frames'][0]['frame_sha256'] = 'f' * 64
        self.assertIsNone(compare(self.a, self.b))
        for capture in (self.a, self.b):
            edge = capture['inputs'][1]
            for invalid in (False, 0.0):
                edge['retrace'] = invalid
                self.assertEqual(self.identity(2), '')
                self.assertEqual(self.identity(2, '--response', '0', '1', '1'), '')
            edge['retrace'] = 0

    def test_integer_timeline_required_on_both_disks(self):
        for capture in (self.a, self.b):
            capture['provenance']['disk']['sha256'] = '1' * 64
            capture['inputs'] = [{'retrace': 0, 'scancode': 79, 'action': 'down'}]
            capture['frames'][0]['frame_sha256'] = 'f' * 64
        review = ('--response', '0', '1', '1')
        for capture in (self.a, self.b):
            for record, key, invalid in (
                    (capture['scenario'], 'frames', 2.0),
                    (capture['frames'][0], 'retrace', True),
                    (capture['frames'][0], 'retrace', 1.0),
                    (capture['inputs'][0], 'retrace', False),
                    (capture['inputs'][0], 'retrace', 0.0)):
                with self.subTest(disk=capture['provenance']['disk']['path'], value=invalid):
                    original = record[key]
                    record[key] = invalid
                    self.assertEqual(self.identity(2, *review), '')
                    record[key] = original
        self.assertEqual(json.loads(self.identity(0, *review))['responses'][0]['baseline'], 1)
        for capture in (self.a, self.b):
            capture['inputs'][0]['retrace'] = 0.5
        self.assertEqual(self.identity(2, *review), '')

    def test_identity_survives_parity_failure(self):
        self.a['provenance']['disk']['sha256'] = '1' * 64
        self.b['provenance']['disk']['sha256'] = '2' * 64
        self.b['frames'][1]['frame_sha256'] = 'f' * 64
        self.a['frames'][0]['frame_sha256'] = 'f' * 64
        result = json.loads(self.identity(1))
        self.assertNotIn('response_summary', result)
        self.assertEqual(result['candidate']['changes'], [2])
        self.assertEqual(result['baseline']['worst_pairs'], [[1, 2]])
        self.assertEqual(result['candidate']['worst_pairs'], [])
        self.assertEqual(result['identity'], {
            'baseline_disk_sha256': '1' * 64, 'candidate_disk_sha256': '2' * 64,
            'scenario_sha256': 'c' * 64, 'boot_rom_sha256': 'd' * 64,
            'emulator_version': '1', 'protocol_version': 2, 'retraces': 2,
        })

    def test_identity_requires_valid_disks_but_allows_same_image(self):
        self.a['provenance']['disk']['sha256'] = '1' * 64
        self.assertEqual(self.identity(2), '')
        self.b['provenance']['disk']['sha256'] = '1' * 64
        self.assertEqual(json.loads(self.identity(0))['identity']['candidate_disk_sha256'],
                         '1' * 64)
        self.a['provenance']['disk']['sha256'] = 'x' * 64
        self.assertEqual(self.identity(2), '')

    def test_deadlines_distinguish_late_missing_and_excluded(self):
        for capture in (self.a, self.b):
            capture['frames'] = [{'frame_sha256': str(i) * 64} for i in range(7)]
        result = reviewed_deadlines(self.a, self.b, [
            [1, 1, 3], [2, 'hold'], [4, None, 4], [5, 'transition'],
            [6, 6, None], [7, 7, 7],
        ])
        self.assertEqual(result['excluded'], [[2, 'hold'], [5, 'transition']])
        self.assertEqual(result['new_misses'], [1, 6])
        self.assertEqual(result['regressed_deadlines'], [1])
        self.assertEqual(result['largest_lateness_increase'], 2)
        self.assertEqual(result['recovered'], [4])
        self.assertEqual(result['lost_poses'], [6])
        self.assertEqual(result['restored_poses'], [4])
        self.assertEqual(result['baseline']['worst_lateness'], 0)
        self.assertEqual(result['candidate'], {
            'late': [{'due': 1, 'arrival': 3, 'delay': 2}],
            'missing': [6], 'worst_lateness': 2, 'misses': 2,
            'pose_intervals': {'interval_counts': {}, 'worst': None, 'worst_pairs': []},
        })

    def test_pose_intervals_ignore_background_changes_and_break_at_exclusions(self):
        for capture in (self.a, self.b):
            capture['frames'] = [{'frame_sha256': str(i)} for i in range(30)]
        result = reviewed_deadlines(self.a, self.b, [
            [1, 1, 1], [3, 3, 4], [7, 7, None], [11, 11, 12],
            [12, 'hold'], [18, 18, 18], [19, 'transition'], [26, 26, 26],
            [30, 30, 29],
        ])
        self.assertEqual(result['baseline']['pose_intervals'], {
            'interval_counts': {2: 1, 4: 3}, 'worst': 4,
            'worst_pairs': [[3, 7], [7, 11], [26, 30]],
        })
        self.assertEqual(result['candidate']['pose_intervals'], {
            'interval_counts': {3: 2}, 'worst': 3,
            'worst_pairs': [[1, 4], [26, 29]],
        })
        self.assertEqual(result['longer_pose_intervals'], [
            {'deadlines': [1, 3], 'baseline': 2, 'candidate': 3},
        ])

    def test_equal_histograms_can_hide_longer_on_time_intervals(self):
        for capture in (self.a, self.b):
            capture['frames'] = [{'frame_sha256': str(i)} for i in range(25)]
        result = reviewed_deadlines(self.a, self.b, [
            [1, 1, 1], [6, 5, 6], [10, 10, 10], [12, 'hold'],
            [15, 15, 15], [21, 19, 21], [25, 25, 25],
        ])
        self.assertEqual(result['regressed_deadlines'], [])
        self.assertEqual(result['longer_pose_intervals'], [
            {'deadlines': [1, 6], 'baseline': 4, 'candidate': 5},
            {'deadlines': [15, 21], 'baseline': 4, 'candidate': 6},
        ])
        self.assertEqual(result['largest_interval_increase'], 2)

    def test_late_pose_can_disappear_or_return_without_changing_misses(self):
        for capture in (self.a, self.b):
            capture['frames'][1]['frame_sha256'] = 'f' * 64
        for left, right, lost, restored in ((2, None, [1], []), (None, 2, [], [1])):
            result = reviewed_deadlines(self.a, self.b, [[1, left, right]])
            self.assertEqual(result['new_misses'], [])
            self.assertEqual(result['recovered'], [])
            self.assertEqual(result['lost_poses'], lost)
            self.assertEqual(result['restored_poses'], restored)

    def test_lateness_can_regress_even_when_the_worst_improves(self):
        for capture in (self.a, self.b):
            capture['frames'] = [{'frame_sha256': str(i)} for i in range(18)]
        result = reviewed_deadlines(self.a, self.b, [
            [1, 6, 2], [7, 8, 11], [14, 12, 15], [18, 16, 17],
        ])
        self.assertEqual(result['baseline']['worst_lateness'], 5)
        self.assertEqual(result['candidate']['worst_lateness'], 4)
        self.assertEqual(result['new_misses'], [14])
        self.assertEqual(result['regressed_deadlines'], [7, 14])
        self.assertEqual(result['largest_lateness_increase'], 3)

    def test_no_increase_for_early_or_unpaired_arrivals(self):
        for capture in (self.a, self.b):
            capture['frames'] = [{'frame_sha256': str(i)} for i in range(8)]
        result = reviewed_deadlines(self.a, self.b, [
            [2, 1, 2], [3, None, 5], [4, 6, None], [7, 8, 8],
        ])
        self.assertEqual(result['regressed_deadlines'], [])
        self.assertEqual(result['largest_lateness_increase'], 0)
        self.assertEqual(result['longer_pose_intervals'], [])
        self.assertEqual(result['largest_interval_increase'], 0)

    def test_missing_is_not_zero_delay(self):
        result = reviewed_deadlines(self.a, self.b, [[1, None, None]])
        self.assertIsNone(result['baseline']['worst_lateness'])
        self.assertEqual(result['new_misses'], [])
        self.assertEqual(result['lost_poses'], [])
        self.assertEqual(result['restored_poses'], [])
        self.assertEqual(result['baseline']['misses'], 1)

    def test_invalid_deadlines(self):
        self.a['frames'][0]['frame_sha256'] = 'a' * 64
        for rows in ([], {}, [1], [[1, 'pause']], [[True, None, None]],
                     [[0, None, None]], [[3, None, None]], [[1, False, None]],
                     [[1, 3, None]], [[1, None, 2]], [[2, 'hold'], [1, 'hold']],
                     [[1, 2, None], [2, 1, None]], [[1, 1, None], [2, 1, None]]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                reviewed_deadlines(self.a, self.b, rows)

    def test_worst_responses_follow_each_disk_on_parity_failure(self):
        for capture, digest in ((self.a, '1'), (self.b, '2')):
            capture['provenance']['disk']['sha256'] = digest * 64
            capture['inputs'] = [{'retrace': 0, 'scancode': key, 'action': 'down'}
                                 for key in (42, 79, 80)]
            capture['frames'][0]['frame_sha256'] = digest * 64
            capture['frames'].append(dict(capture['frames'][0], retrace=3))
            capture['scenario']['frames'] = 3
        options = ('--response', '2', '3', '1', '--response', '0', '1', '2',
                   '--response', '1', '3', '1', '--response', '2', '3', '1')
        result = json.loads(self.identity(1, *options))
        self.assertEqual([row['delta'] for row in result['responses']], [-2, 1, -2, -2])
        self.assertEqual(result['response_summary'], {
            'baseline': {'worst': 3, 'indices': [2, 1]},
            'candidate': {'worst': 2, 'indices': [0]},
            'worst_delta': -1,
            'regressed_indices': [0], 'largest_increase': 1,
        })
        mixed = json.loads(self.identity(1, '--response', '1', '1', '3',
                                         '--response', '0', '1', '2',
                                         '--response', '1', '1', '3'))
        self.assertEqual(mixed['response_summary']['regressed_indices'], [1, 0])
        self.assertEqual(mixed['response_summary']['largest_increase'], 2)
        faster = json.loads(self.identity(1, '--response', '1', '3', '1',
                                          '--response', '0', '2', '2'))
        self.assertEqual(faster['response_summary']['regressed_indices'], [])
        self.assertEqual(faster['response_summary']['largest_increase'], 0)
        self.assertEqual(self.identity(2, *options, '--response', '0', '1', '4'), '')
        for left, right in (('2', '2'), ('1', '3'), ('missing', '2'), ('1', 'missing')):
            with self.subTest(left=left, right=right):
                self.assertEqual(self.identity(2, *options, '--response', '0', left, right), '')

    def test_missing_actions_do_not_distort_paired_latency(self):
        for capture, digest in ((self.a, '1'), (self.b, '2')):
            capture['provenance']['disk']['sha256'] = digest * 64
            capture['inputs'] = [{'retrace': 0, 'scancode': key, 'action': 'down'}
                                 for key in (42, 79, 80, 81)]
            capture['frames'][0]['frame_sha256'] = digest * 64
        options = ('--response', '0', '2', 'missing', '--response', '1', 'missing', '2',
                   '--response', '2', 'missing', 'missing')
        result = json.loads(self.identity(1, *options))
        summary = result['response_summary']
        self.assertEqual(summary['lost_indices'], [0])
        self.assertEqual(summary['restored_indices'], [1])
        self.assertEqual(summary['missing_both_indices'], [2])
        self.assertIsNone(summary['worst_delta'])
        self.assertIsNone(summary['largest_increase'])
        self.assertEqual(summary['candidate'], {'worst': None, 'indices': []})
        self.assertEqual(result['responses'][0]['baseline'], 2)
        self.assertIsNone(result['responses'][0]['delta'])
        mixed = json.loads(self.identity(1, *options, '--response', '3', '1', '2'))
        self.assertEqual(mixed['response_summary']['baseline'], {'worst': 1, 'indices': [3]})
        self.assertEqual(mixed['response_summary']['regressed_indices'], [3])
        self.assertEqual(self.identity(2, '--response', '0', 'missing', '3'), '')
        self.assertEqual(self.identity(2, *options, '--response', '0', 'missing', '2'), '')
        repeated = json.loads(self.identity(1, *options, '--response', '0', '2', 'missing'))
        self.assertEqual(repeated['response_summary'], summary)

    def test_reviewed_response_skips_unrelated_change(self):
        for capture in (self.a, self.b):
            capture['inputs'] = [{'retrace': 0, 'scancode': key, 'action': 'down'}
                                 for key in (42, 79)]
            capture['frames'][0]['frame_sha256'] = 'f' * 64
        self.assertEqual(response_latency(self.a, self.b, 1, 2, 1), {
            'index': 1, 'edge': {'retrace': 0, 'scancode': 79, 'action': 'down'},
            'baseline': 2, 'candidate': 1, 'delta': -1,
        })

    def test_response_requires_change_after_measured_edge(self):
        for capture in (self.a, self.b):
            capture['inputs'] = [{'retrace': 1, 'scancode': 79, 'action': 'up'},
                                 {'retrace': 2, 'cleanup': True}]
            capture['frames'][0]['frame_sha256'] = 'f' * 64
        self.assertEqual(response_latency(self.a, self.b, 0, 2, 2)['baseline'], 1)
        for selection in [(-1, 2, 2), (2, 2, 2), (1, 2, 2), (0, 1, 2),
                          (0, 0, 2), (0, 2, 3)]:
            with self.subTest(selection=selection), self.assertRaises(ValueError):
                response_latency(self.a, self.b, *selection)
        self.b['frames'][1]['frame_sha256'] = 'f' * 64
        with self.assertRaisesRegex(ValueError, 'candidate: no visible change'):
            response_latency(self.a, self.b, 0, 2, 2)

    def test_static_and_single_change(self):
        self.assertEqual(visible_intervals(self.a), {
            'changes': [], 'interval_counts': {}, 'worst': None,
            'worst_pairs': [],
            'leading_unchanged': 2, 'trailing_unchanged': 0,
        })
        self.a['frames'][-1]['frame_sha256'] = 'f' * 64
        self.assertEqual(visible_intervals(self.a), {
            'changes': [2], 'interval_counts': {}, 'worst': None,
            'worst_pairs': [],
            'leading_unchanged': 1, 'trailing_unchanged': 0,
        })

    def test_return_to_initial_pixels_and_partial_holds(self):
        self.a['frames'] = [
            {'retrace': i, 'frame_sha256': pixel * 64}
            for i, pixel in enumerate('ffeedddfffeeeee', 1)
        ]
        self.assertEqual(visible_intervals(self.a), {
            'changes': [1, 3, 5, 8, 11], 'interval_counts': {2: 2, 3: 2},
            'worst': 3, 'worst_pairs': [[5, 8], [8, 11]],
            'leading_unchanged': 0, 'trailing_unchanged': 4,
        })

    def test_build_paths_and_symbol_relocation(self):
        for address, capture in enumerate((self.a, self.b)):
            capture['staging'] = [{'symbol': 'room', 'address': address, 'data': [5]}]
        self.assertIsNone(compare(self.a, self.b))

    def test_absolute_staging_requires_the_same_target(self):
        for capture in (self.a, self.b):
            capture['staging'] = [dict(symbol=None, address=0, data=[0, 255])]
        self.assertIsNone(compare(self.a, self.b))
        self.b['staging'][0]['address'] = 1
        with self.assertRaisesRegex(ValueError, 'different staging'):
            compare(self.a, self.b)

    def test_invalid_staging_on_either_disk(self):
        valid = dict(symbol=None, address=65535, data=[0])
        self.a['staging'] = self.b['staging'] = [valid]
        self.assertIsNone(compare(self.a, self.b))
        for capture in (self.a, self.b):
            for field, values in [('address', [-1, 65536, False, 65535.0]),
                                  ('data', [[], [0, 1], [False], [0.0], [-1], [256], '0']),
                                  ('symbol', ['', 0])]:
                for value in values:
                    with self.subTest(field=field, value=value):
                        capture['staging'] = [{**valid, field: value}]
                        with self.assertRaisesRegex(ValueError, 'invalid staging'):
                            compare(self.a, self.b)
            capture['staging'] = [valid]

    def test_initial_visible_difference_precedes_final_plane_difference(self):
        self.b['frames'][-1]['vram']['planes']['8'] = 'f' * 64
        self.assertEqual(compare(self.a, self.b), 'retrace 2: plane 8')
        self.b['initial']['frame']['sha256'] = 'f' * 64
        self.assertEqual(compare(self.a, self.b), 'retrace 0: visible frame')

    def test_transient_hidden_difference(self):
        vram = self.b['frames'][0]['vram']
        vram['sha256'] = vram['planes']['2'] = 'f' * 64
        self.assertEqual(compare(self.a, self.b), 'retrace 1: VRAM, plane 2')

    def test_independent_recovery_and_unresolved_tail(self):
        windows = {}
        self.assertIsNone(compare(self.a, self.b, windows=windows))
        self.assertEqual(windows, {})
        self.b['initial']['frame']['sha256'] = 'f' * 64
        self.b['frames'][1]['frame_sha256'] = 'f' * 64
        for plane, frame in zip('28', self.b['frames']):
            frame['vram']['sha256'] = frame['vram']['planes'][plane] = 'f' * 64
        self.assertEqual(compare(self.a, self.b, windows=windows), 'retrace 0: visible frame')
        self.assertEqual(windows, {
            'visible frame': [{'start': 0, 'end': 0, 'recovered_at': 1},
                              {'start': 2, 'end': 2, 'recovered_at': None}],
            'VRAM': [{'start': 1, 'end': 2, 'recovered_at': None}],
            'plane 2': [{'start': 1, 'end': 1, 'recovered_at': 2}],
            'plane 8': [{'start': 2, 'end': 2, 'recovered_at': None}],
        })

    def test_invalid_tail_after_visible_mismatch(self):
        self.b['initial']['frame']['sha256'] = 'f' * 64
        self.b['frames'][-1]['vram']['sha256'] = ''
        with self.assertRaisesRegex(ValueError, 'invalid SHA-256'):
            compare(self.a, self.b, windows={})

    def test_incomparable(self):
        for change in (
            lambda b: b['frames'].pop(),
            lambda b: b['frames'][1].update(retrace=1),
            lambda b: b['inputs'].append({'frame': 1}),
            lambda b: b['provenance']['emulator_argv'].append('--extra'),
            lambda b: b['provenance']['emulator'].update(version='2'),
            lambda b: b['provenance']['boot_rom'].update(sha256='f' * 64),
            lambda b: b['scenario'].update(sha256='f' * 64),
            lambda b: b['frames'][1]['vram']['planes'].update({'1': ''}),
        ):
            candidate = report('other.fdd')
            change(candidate)
            with self.assertRaises(ValueError):
                compare(self.a, candidate)
