"""REG04: hold and renew careful movement at actual Level 1 room edges."""
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, start

LEFT, RIGHT, SHIFT = 37, 39, 160
IDLE, STEP, FALL = 0, 1, 4


def check(session, symbols, text, source, target, arrow, edge, outcome, renew):
    def read(name, size=1):
        return int.from_bytes(session.read(symbols.address(name), size), 'little')

    def keys(down):
        for code in (SHIFT, arrow):
            session.request(47, scancode=code, action=int(down))

    direction, stride = (4, 19) if arrow == RIGHT else (1, -19)
    supported = outcome == 'floor'
    approach = 245 if arrow == RIGHT else 15
    initial = approach - stride if supported else approach
    src = symbols.address(f'walk_room_{source}')
    dst = symbols.address(f'walk_room_{target}')
    restart_at(session.request, session.run_frames, text, src, 1, initial, direction)
    if outcome == 'gap':
        # The room 3 guard otherwise reaches the unarmed Prince during
        # the first stride. Stage his X only, before any movement input.
        slot = read('world_guard_slot', 2)
        assert slot == symbols.address('world_guard_state') + 2 * (source - 1)
        session.request(42, addr=slot, data=[24])
        session.run_frames(30)
        assert session.read(slot + 1, 1)[0] == 3
    previous = None
    changes = []
    trace = []
    released = pressed = None
    keys(True)
    try:
        for frame in range(330):
            room = read('walk_room', 2)
            x = (159 + read('placement_dx')) % 256
            state = read('world_state')
            tested = read('world_foot_tested')
            assert room in (src, dst) and read('world_row') == 1
            assert read('world_life') == 3 and read('walk_direction') == direction
            sample = (source if room == src else target, x, state, tested)
            if not trace or sample != trace[-1][1]:
                trace.append((frame, sample))
            width, height, pixels = session.frame()
            field = pixels[:width * (height - 10) * 4]
            if field != previous:
                changes.append(frame)
                previous = field

            if frame == 0:
                assert sample == (source, initial, IDLE, 0), trace
            if renew and released is None and state == STEP and supported:
                keys(False)  # finish one stride before requesting the crossing
                released = frame
            if not supported and frame == 160:
                assert sample == (source, edge, IDLE, 1), trace
                keys(False)
                released = frame
            if released is not None and pressed is None and state == IDLE and frame >= released + 15:
                assert x == (approach if supported else edge), trace
                keys(True)
                pressed = frame

            if supported:
                assert not tested and state in (IDLE, STEP), trace
                if room == dst:
                    assert not renew or pressed is not None, trace
                    assert any(s == (source, approach, STEP, 0) for _, s in trace), trace
                    assert state == STEP and x in (edge, edge + stride), trace
                    if x == edge + stride:
                        assert trace[-2][1] == (target, edge, STEP, 0), trace
                        break
                else:
                    assert x in (initial, approach) and all(s[0] == source for _, s in trace), trace
            elif pressed is None:
                assert room == src and state in (STEP, IDLE), trace
                # A retrace can split the stride commit (placement_dx)
                # from world_careful_test. Require the probe by the next one.
                if x == edge and not tested:
                    assert state == STEP and trace[-1][0] == frame, trace
                    assert trace[-2][1] == (source, initial, STEP, 0), trace
                else:
                    assert x == (edge if tested else initial), trace
            elif outcome == 'wall':
                # Room 5 has no floor here, but its wall also bars entry.
                assert room == src and x in (edge, 9) and state in (STEP, IDLE), trace
                if state == IDLE and x == 9:
                    break
            elif room == dst:
                assert x == 34 and state in (STEP, FALL), trace
                if state == FALL:
                    assert trace[-2][1][:3] == (target, 34, STEP), trace
                    break
            else:
                assert x == edge and state in (STEP, IDLE), trace
            session.run_frames(1)
        else:
            raise AssertionError(trace)
    finally:
        keys(False)
    worst = max((b - a, a, b) for a, b in zip(changes, changes[1:]))
    print(f'{source}->{target} {outcome} release={released} press={pressed} '
          f'first change={changes[1]} worst visible gap={worst} {trace}')


def check_phases(session, symbols, text, facing, row, edge, arrow, sign):
    """Release during entry: the selected step must finish without a second command."""
    room = symbols.address('walk_room_1')
    for distance, offsets in (
            (3, [0, 2, 3]),
            (11, [0, 2, 3, 7, 10, 10, 10, 10]),
            (30, [0, 2, 3, 9, 15, 21, 19, 19, 19, 19, 19, 19])):
        x = edge - sign * distance
        restart_at(session.request, session.run_frames, text, room, row, x, facing)
        poses = []
        previous = None
        for code in (SHIFT, arrow):
            session.request(47, scancode=code, action=1)
        try:
            for frame in range(90):
                session.run_frames(1)
                state = session.read(symbols.address('world_state'), 1)[0]
                if state == IDLE and poses:
                    break
                if state == STEP:
                    if not poses:
                        for code in (SHIFT, arrow):
                            session.request(47, scancode=code, action=0)
                    cursor = int.from_bytes(session.read(symbols.address('cursor'), 2), 'little')
                    if cursor != previous:
                        poses.append(sign * (session.read(cursor, 1)[0] - 159))
                        previous = cursor
            else:
                raise AssertionError((facing, distance, poses))
        finally:
            for code in (SHIFT, arrow):
                session.request(47, scancode=code, action=0)
        assert poses == offsets, (facing, distance, poses)
        actual = (159 + session.read(symbols.address('placement_dx'), 1)[0]) % 256
        assert actual == x + sign * min(distance, 19), (distance, actual)


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            check_phases(session, symbols, text, 4, 1, 111, RIGHT, 1)
            check_phases(session, symbols, text, 1, 0, 85, LEFT, -1)
            for renew in (False, True):
                check(session, symbols, text, 2, 3, RIGHT, 24, 'floor', renew)
                check(session, symbols, text, 3, 2, LEFT, 236, 'floor', renew)
            check(session, symbols, text, 1, 5, LEFT, 2, 'wall', True)
            check(session, symbols, text, 3, 9, RIGHT, 255, 'gap', True)


if __name__ == '__main__':
    main()
