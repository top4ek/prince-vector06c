"""Compare committed WORLD builds with the same stock-disk observers."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from . import measure_stack, profile_world, resource_bounds
from .paths import ROOT
from .resource_bounds import require


def resources(audit, stack):
    metrics = {}

    def budget(name, used, limit):
        require(0 <= used <= limit, f'{name}: {used} bytes, limit {limit}, headroom {limit-used}')
        metrics.update({name: used, name+'.limit': limit, name+'.headroom': limit-used})

    budget('rom', audit['rom'], audit['limit'])
    reserve = audit['stack_reserve']
    require(reserve == 256, f'stack reserve: {reserve}, required 256')
    budget('stack', max(s['normal_depth_bytes'] for s in stack.values()), reserve)
    workspace = sum(r['size'] for r in audit['ram'] if r['owner'] in (
        'world objects', 'coverage', 'dirty/copy reservation', 'staging then composition'))
    budget('workspace', workspace, 0x8000 - reserve - 0x100 - audit['rom'])
    for i in range(4):
        bank = f'E{i}'
        budget(bank, audit['edd'][bank]['used'], 32768)
    budget('fdd', audit['transferred'], 819200)
    metrics['fdd.sectors'] = audit['transferred'] // audit['sector_bytes']
    metrics['fdd.padding'] = sum(r['size'] for r in audit['fdd'] if r['owner'] == 'padding')
    return metrics


def measure(ref, scenarios):
    revision = subprocess.check_output(['git', 'rev-parse', '--verify', '--end-of-options',
                                        ref+'^{commit}'], cwd=ROOT, text=True).strip()
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        archive = root / 'source.tar'
        subprocess.run(['git', 'archive', '-o', archive, revision, 'tools', 'src', 'assets',
                        'prince.fdd'], cwd=ROOT, check=True)
        subprocess.run(['tar', '-xf', archive], cwd=root, check=True)
        (root / 'apple2').symlink_to(ROOT / 'apple2', target_is_directory=True)
        build = root / 'build'
        build.mkdir()
        (build / 'shift.inc').touch()
        disk = root / 'prince.fdd'
        expected = hashlib.sha256(disk.read_bytes()).hexdigest()
        log = subprocess.check_output([sys.executable, '-m', 'tools.build'], cwd=root, text=True)
        audit = resource_bounds.report(root, log)
        require(audit['sha256'] == expected, f'{ref}: rebuilt disk differs from tracked {expected}')
        listing = build / 'prototype.lst'
        stack = measure_stack.run_measurement(disk=str(disk), listing=str(listing))['scenarios']
        metrics = resources(audit, stack)
        timing = profile_world.profile(disk, listing, scenarios)
        require(timing['disk_sha256'] == expected, f'{ref}: disk changed during measurement')
        return dict(revision=revision, resources=metrics, timing=timing,
                    stack_depths={k: v['normal_depth_bytes'] for k, v in stack.items()})


def compare(base, candidate, scenarios, approval=None):
    before, after = base['timing'], candidate['timing']
    for key in ('boot_sha256', 'emulator'):
        require(before[key] == after[key], f'incomparable {key}')
    deltas = {key: candidate['resources'][key] - value for key, value in base['resources'].items()}
    regressions = {}
    for name in scenarios:
        a, b = before[name], after[name]
        for key in ('start', 'inputs'):
            require(a[key] == b[key], f'{name}: incomparable {key}')
        require(len(a['pauses']) == len(b['pauses']), f'{name}: room load count changed')

        def track(metric, old, new, lower_is_worse=False):
            key = f'{name}.{metric}'
            deltas[key] = new - old
            if (new < old if lower_is_worse else new > old):
                regressions[key] = [old, new]

        for key in ('missed', 'input_latency', 'worst_prepare', 'worst_commit', 'minimum_margin'):
            track(key, a[key], b[key], key == 'minimum_margin')
        require(a['worst'] and b['worst'], f'{name}: no visible intervals')
        track('worst', a['worst'][1], b['worst'][1])
        track('blank', len(a['blank']), len(b['blank']))
        for key in ('changes', 'transitions', 'intervals'):
            track(key, len(a[key]), len(b[key]), True)
        for i, (old, new) in enumerate(zip(a['intervals'], b['intervals'])):
            track(f'interval.{i}', old[1], new[1])
        for i, (old, new) in enumerate(zip(a['pauses'], b['pauses'])):
            track(f'pause.{i}.total', old['total'], new['total'])
            for key, value in old['stages'].items():
                track(f'pause.{i}.{key}', value, new['stages'][key])
    result = dict(baseline_sha256=before['disk_sha256'], candidate_sha256=after['disk_sha256'],
                  regressions=regressions)
    if approval is not None:
        require(regressions and all(approval.get(k) == v for k, v in result.items())
                and approval.get('owner') == 'top4ek' and approval.get('rationale', '').strip()
                and approval.get('decision', '').startswith('https://github.com/top4ek/prince-vector06c/'),
                'missing or mismatched owner decision')
    return dict(**result, baseline=base, candidate=candidate, deltas=deltas, approval=approval,
                passed=not regressions or approval is not None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', default='b3abd78')
    parser.add_argument('--scenario', action='append', choices=profile_world.SCENARIOS)
    parser.add_argument('--approval', type=Path)
    args = parser.parse_args()
    scenarios = tuple(dict.fromkeys(args.scenario or profile_world.SCENARIOS))
    try:
        approval = json.loads(args.approval.read_text()) if args.approval else None
        result = compare(measure(args.baseline, scenarios), measure('HEAD', scenarios), scenarios, approval)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, sort_keys=True))
    return int(not result['passed'])


if __name__ == '__main__':
    sys.exit(main())
