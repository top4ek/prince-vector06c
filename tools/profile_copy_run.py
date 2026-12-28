"""Compare playable disks on a cold-start or REG07 replay (default: run).

Use a new output directory. Reports and PNGs survive a comparison failure;
exit 1 from compare_replays signals a divergent pair, not a passing trial.
"""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from .paths import ROOT
from .profile_copy import kernels

SCENES = {
    'run': 'reg07_run',
    'stand': 'reg07_stand',
    'step': 'reg07_step',
    'cold_start_right': 'cold_start_right',
    'cold_start_reversal': 'cold_start_reversal',
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--scene', choices=SCENES, default='run')
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True)
    scenario = ROOT / f'tests/scenarios/{SCENES[args.scene]}.json'
    variants = kernels()
    with TemporaryDirectory() as directory:
        probe = Path(directory)
        for name in ('assets', 'apple2'):
            (probe / name).symlink_to(ROOT / name)
        for name in ('tools', 'src'):
            shutil.copytree(ROOT / name, probe / name, ignore=shutil.ignore_patterns('__pycache__'))
        source = probe / 'src/prototype.asm'
        # v6asm resolves shift.inc even in the inactive non-world branch.
        (probe / 'build').mkdir()
        (probe / 'build/shift.inc').touch()
        original = source.read_text()
        for name in ('baseline', 'specialized'):
            if name == 'specialized':
                source.write_text(original.replace(variants['baseline'], variants[name], 1))
            flags = ['--profile-copy-layout'] if name == 'baseline' else []
            subprocess.run([sys.executable, '-m', 'tools.build', *flags], cwd=probe, check=True)
            subprocess.run([sys.executable, '-m', 'tools.replay', '--scenario', scenario,
                            '--vram', '--artifacts', output / name,
                            '--output', output / f'{name}.json'], cwd=probe, check=True)
    result = subprocess.run([sys.executable, '-m', 'tools.compare_replays',
                             output / 'baseline.json', output / 'specialized.json',
                             '--identity', '--intervals', '--windows'])
    raise SystemExit(result.returncode)


if __name__ == '__main__':
    main()
