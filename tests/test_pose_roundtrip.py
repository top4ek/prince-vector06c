"""Run with xvfb-run -a python -m tests.test_pose_roundtrip."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

from tools.paths import ROOT


class PoseRoundTrip(unittest.TestCase):
    def test_run_colour_and_transparency(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ('assets', 'src', 'tools'):
                shutil.copytree(ROOT / name, root / name, ignore=shutil.ignore_patterns('__pycache__'))
            (root / 'apple2').symlink_to(ROOT / 'apple2', target_is_directory=True)
            (root / 'build').mkdir()
            (root / 'build/shift.inc').touch()
            pose = root / 'assets/actor/walk/1/img_001.png'
            original = pose.read_bytes()
            baseline, before = self.capture(root)
            self.assertEqual(baseline['prince.fdd'], (ROOT / 'prince.fdd').read_bytes())

            # Interior pixels: change the mask and colour without moving the silhouette bounds.
            with Image.open(pose) as image:
                self.assertEqual(image.mode, 'P')
                self.assertEqual([image.getpixel((x, 12)) for x in (7, 8)], [1, 1])
                image.putpixel((7, 12), 0)
                image.putpixel((8, 12), 3)
                image.save(pose)
            edited, during = self.capture(root)
            for name in ('build/phases.fdd', 'prince.fdd'):
                self.assertNotEqual(baseline[name], edited[name], name)
            self.assertEqual(baseline['build/scene.inc'], edited['build/scene.inc'])
            changed = []
            for a, b in zip(before, during, strict=True):
                self.assertEqual(a['state'], b['state'], a['retrace'])
                if a['frame_sha256'] != b['frame_sha256']:
                    changed.append(a['retrace'])
            self.assertEqual(changed, [*range(8, 13), *range(85, 89)])

            pose.write_bytes(original)
            restored, after = self.capture(root)
            for name, data in baseline.items():
                self.assertTrue(data == restored[name], name)
            self.assertEqual(before, after)

    def capture(self, root):
        subprocess.run([sys.executable, '-m', 'tools.build'], cwd=root, check=True)
        report = root / 'replay.json'
        subprocess.run([sys.executable, '-m', 'tools.replay', '--scenario',
                        ROOT / 'tests/scenarios/cold_start_right.json', '--output', report],
                       cwd=root, check=True)
        frames = json.loads(report.read_text())['frames']
        self.assertEqual(len(frames), 160)
        outputs = ('build/phases.fdd', 'build/scene.inc', 'build/prototype.rom', 'prince.fdd')
        return {name: (root / name).read_bytes() for name in outputs}, frames


if __name__ == '__main__':
    unittest.main()
