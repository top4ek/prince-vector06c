"""REG01: compare three independent disk boots without writing game state."""

import json
import sys
from pathlib import Path

from tests.test_world_start import SCENARIO, _check
from tools.replay import run_scenario


def run(output=None):
    for name, delay in [('idle', None), ('held', 0), ('delayed', 16)]:
        scenario = json.loads(SCENARIO.read_text())
        assert not scenario['staging']
        if delay is None:
            scenario['inputs'] = []
        else:
            scenario['inputs'][0]['frame'] = delay
        report = run_scenario(scenario, artifacts=output / name if output else None)
        initial = report['initial']['state']
        assert (initial['room'], initial['world_state'], initial['world_life']) == (1, 0, 3)
        frames = report['frames']
        for entry in frames[:delay]:
            assert entry['state'] == initial, (name, entry)
        if delay is None:
            print(name, initial)
            continue
        _check(report)
        fall = next(i for i, f in enumerate(frames) if f['state']['world_state'] == 4)
        land = next(i for i in range(fall + 1, len(frames))
                    if frames[i]['state']['world_state'] != 4)
        for event, index in [('fall', fall), ('land', land)]:
            for entry in frames[index - 1:index + 2]:
                state = entry['state']
                print(name, event, entry['retrace'], state['world_row'],
                      state['world_foot_x'], state['world_state'])
        print(name, 'changed retraces:', *(f['retrace'] for f in frames if f['changed']))


if __name__ == '__main__':
    run(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
