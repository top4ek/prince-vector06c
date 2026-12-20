"""Boundary cases for the WORLD gate, independent of emulator availability."""
import unittest
from copy import deepcopy

from tools.budget_gate import compare, resources


class BudgetTests(unittest.TestCase):
    def setUp(self):
        scene = dict(start={'room': 21}, inputs=[[0, 39, 1]], missed=3, input_latency=7,
                     worst_prepare=100, worst_commit=50, minimum_margin=-74808,
                     changes=[1, 5, 11], intervals=[[1, 4], [5, 6]], worst=[5, 6],
                     blank=[12], transitions=[{}, {}], pauses=[dict(total=40, stages={'fdd': 40})])
        self.base = dict(resources={}, timing=dict(emulator='v6', boot_sha256='boot',
                                                   disk_sha256='base', seam=scene))
        self.new = deepcopy(self.base)
        self.new['timing']['disk_sha256'] = 'new'
        self.scene = self.new['timing']['seam']

    def test_overflow_precedes_timing_approval(self):
        with self.assertRaisesRegex(ValueError, 'rom: 15101 bytes, limit 15100, headroom -1'):
            resources(dict(rom=15101, limit=15100), {})
        with self.assertRaisesRegex(ValueError, 'stack: 257 bytes, limit 256'):
            resources(dict(rom=12500, limit=15100, stack_reserve=256),
                      {'guard': {'normal_depth_bytes': 257}})

    def test_slower_interval_even_when_worst_is_unchanged(self):
        self.scene['intervals'][0][1] = 5
        result = compare(self.base, self.new, ['seam'])
        self.assertFalse(result['passed'])
        self.assertEqual(result['regressions'], {'seam.interval.0': [4, 5]})

    def test_exception_is_bound_to_exact_deterioration_and_images(self):
        self.scene['missed'] += 1
        approval = dict(owner='top4ek', decision='https://github.com/top4ek/prince-vector06c/issues/69',
                        rationale='intentional hold', baseline_sha256='base', candidate_sha256='new',
                        regressions={'seam.missed': [3, 4]})
        self.assertTrue(compare(self.base, self.new, ['seam'], approval)['passed'])
        self.scene['pauses'][0]['total'] += 1
        with self.assertRaisesRegex(ValueError, 'owner decision'):
            compare(self.base, self.new, ['seam'], approval)

    def test_incomparable_input(self):
        self.scene['inputs'][0][0] = 1
        with self.assertRaisesRegex(ValueError, 'seam: incomparable inputs'):
            compare(self.base, self.new, ['seam'])
