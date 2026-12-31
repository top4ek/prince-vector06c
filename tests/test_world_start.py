"""Cold-boot right-run regression: support reaches the visible platform edge.

Run with ``python -m tests.test_world_start [path/to/boots.bin]`` after building.

Seam: the built FDD in v6emul, real RIGHT key, no state writes.  The shared
replay tool loads the disk through its normal cold boot, holds only RIGHT on
every vblank and records read-only diagnostics.  The expected platform edge
comes from the visible floor surface in the room artwork at the landing line,
not from the tile box or from the build's support table.
"""

import sys

from tools import level1, paths
from tools.replay import run_scenario

RIGHT = 39
SCENARIO = paths.ROOT / 'tests' / 'scenarios' / 'cold_start_right.json'


def run_session(boot):
    report = run_scenario(
        SCENARIO, disk=paths.PRINCE_FDD, boot_rom=boot,
        listing=paths.BUILD / 'prototype.lst')
    _check(report)


def _check(report):
    assert report['scenario']['name'] == 'cold_start_right'
    initial = report['initial']['state']
    assert initial['world_life'] == 3, 'cold boot lost the initial health'
    assert initial['room'] == 1, 'cold boot did not start in room 1'
    start_row = initial['world_row']
    assert initial['world_state'] == 0, 'entry did not settle idle'

    # Original CMPSPACE floor support on this row, read from LEVEL1.
    level = level1.load()
    tiles = [level.rooms[1].kind(start_row * 10 + col) for col in range(10)]

    def has_floor(kind):
        return 1 <= kind < 26 and kind not in (9, 12, 20)

    start_foot = initial['world_foot_x']
    start_col = ((start_foot - level1.ROOM_X) // level1.TILE_WIDTH)
    assert 0 <= start_col < 10 and has_floor(tiles[start_col]), (
        f'start foot {start_foot} is not on a floor tile: {tiles}')
    # The visible platform top at walking depth includes the painted lip
    # past the trailing post/rubble cell.  Stop where the void begins.
    pixels = level1._room_raster(level.rooms[1])
    y = level1.LANDING_Y + start_row * level1.ROW_HEIGHT
    edge = start_foot
    for x in range(start_foot + 1, level1.ROOM_X + 10 * level1.TILE_WIDTH):
        color = pixels[y * 256 + x]
        if color == 3:
            edge = x
        elif color == 0:
            break

    frames = report['frames']
    assert len(frames) == 160
    previous = None
    fall = None
    landed = None
    supported = []
    for tick, entry in enumerate(frames, start=1):
        state = entry['state']
        current = (
            state['room'],
            state['world_row'],
            (state['placement_dx'] + 159) % 256,
            state['world_state'],
            state['world_foot_x'],
            state['world_life'],
        )
        assert current[5] == 3, (
            f'holding RIGHT from cold boot killed the Prince at '
            f'vblank {tick}: {current}')
        if fall is None:
            if current[3] != 4:
                assert current[0] == 1 and current[1] == start_row, (
                    f'left the platform before falling: {current}')
                assert current[4] <= edge, (
                    f'support extended past the visible platform '
                    f'edge X={edge}: {current}')
                supported.append(current)
            else:
                assert current[0] == 1 and current[1] == start_row, (
                    f'fall began after leaving the room: {current}')
                assert previous is not None and previous[3] != 4
                assert previous[4] <= edge < current[4], (
                    'fall began before the visible platform edge '
                    f'X={edge} or was already past it: '
                    f'{previous} -> {current}')
                assert current[2] > previous[2], (
                    f'fall did not follow rightward motion: '
                    f'{previous} -> {current}')
                fall = (tick, previous, current)
        elif landed is None:
            if current[3] != 4:
                assert current[0] == 1 and current[1] == start_row + 1, (
                    f'fall did not land on the lower story: {current}')
                landed = (tick, current)
        else:
            assert current[0] == 1 and current[1] == start_row + 1, (
                f'post-landing run left the platform: {current}')
            assert current[3] != 4, (
                f'post-landing run fell again at vblank {tick}: {current}')
        previous = current

    assert fall is not None, (
        'holding RIGHT from cold boot never reached the real edge')
    assert landed is not None, (
        'falling past the platform edge missed the lower ledge')
    assert len(supported) > 1 and supported[-1][2] > supported[0][2], (
        'continuous frames never showed a supported right run')
    final = frames[-1]['state']
    assert final['world_life'] == 3, 'cold boot run ended dead'
    assert final['room'] == 1 and final['world_row'] == start_row + 1, (
        f'cold boot run ended at room {final["room"]} row {final["world_row"]}')


if __name__ == '__main__':
    boot = sys.argv[1] if len(sys.argv) > 1 else '/usr/share/v6emul/boot/boots.bin'
    run_session(boot)
    print('Cold boot RIGHT: support to visible platform edge, real edge falls: OK')
