"""CBT13: leave and re-enter a staged room 3 duel using only keys."""
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, start


def check(session, addr, text):
    def get(name, size=1):
        return int.from_bytes(session.read(addr(name), size), 'little')

    room = addr('walk_room_3')
    restart_at(session.request, session.run_frames, text, room, 1, 135, 4)
    slot = get('world_guard_slot', 2)
    session.request(42, addr=slot, data=[211, 3])
    for name, value in [('world_sword', 1), ('world_kid_combat', 1),
                        ('world_guard_action', 1), ('world_guard_wait', 0)]:
        session.request(42, addr=addr(name), data=[value])

    keys = [(40, 8, 21), (37, 45, 75), (39, 135, 169)]
    changes = []
    previous = None
    sheathed = outside = drawing = ready = False
    for frame in range(350):
        for key, press, release in keys:
            if frame in (press, release):
                session.request(47, scancode=key, action=int(frame == press))
        x = (get('placement_dx') + 159) % 256
        gap = session.read(slot, 1)[0] - x
        action = get('world_kid_combat')
        locked = get('world_sheathed')
        state = frame, x, gap, action, locked
        assert get('walk_room', 2) == room and get('world_life') == 3, state
        assert get('world_sword') and action not in (9, 11), state  # pickup, drink
        if not sheathed:
            if locked:
                assert 8 < frame <= 21 and action == 17 and gap < 86, state
                sheathed = True
            else:
                assert action == 1, state
        elif not outside:
            assert action not in (1, 2), state
            if not locked:
                assert 45 < frame < 135 and gap >= 86 and x < 135, state
                outside = True
                left_x = x
                print('disengaged', state)
        else:
            assert not locked, state
            if action == 2 and not drawing:
                assert frame > 135 and x > left_x and gap < 86, state
                drawing = True
                print('drawing', state)
            if action == 1:
                assert drawing, state
                ready = True
                break

        width, _, pixels = session.frame()
        # Compare both frames at the same screen coordinates. Follow the
        # torso without counting the approaching guard's blade as a pose.
        stride = width * 4
        if previous is None or any(
            pixels[row:row + 64 * 4] != previous[row:row + 64 * 4]
            for row in range(80 * stride + (2 * x - 40) * 4, 145 * stride, stride)
        ):
            changes.append(frame)
        previous = pixels
        session.run_frames(1)
    assert ready, state
    edges = [press for _, press, _ in keys]
    latency = [next(f for f in changes if f > edge) - edge for edge in edges]
    assert latency[0] < 21 - 8, changes
    worst = max((b - a, a, b) for a, b in zip(changes, changes[1:]) if a >= 8)
    print('visible retraces', changes, 'worst (gap, start, end)', worst, 'key latency', latency)


def check_exit(session, addr, text, facing, fast, interrupted=False):
    sign = 1 if facing == 4 else -1
    x = 135 if sign == 1 else 155
    restart_at(session.request, session.run_frames, text, addr('walk_room_3'), 1, x, facing)

    def get(name):
        return session.read(addr(name), 1)[0]

    slot = int.from_bytes(session.read(addr('world_guard_slot'), 2), 'little')
    gap = 24 if interrupted else 72 if fast else 94
    session.request(42, addr=slot, data=[x + sign * gap, 3])
    for name, value in [('world_sword', 1), ('world_kid_combat', 1),
                        ('world_guard_action', 3 if interrupted else 1),
                        ('world_guard_frame', 0), ('world_guard_wait', 30)]:
        session.request(42, addr=addr(name), data=[value])

    action = 17 if fast else 16
    phases = []
    changes = []
    previous = None
    edge = 39 if sign == 1 else 37
    if fast:
        session.request(47, scancode=40, action=1)
    try:
        for frame in range(160):
            session.run_frames(1)
            current = get('world_kid_combat')
            pos = (159 + get('placement_dx')) % 256
            width, _, pixels = session.frame()
            body = b''.join(pixels[i:i+384] for i in range(
                (80*width + 2*x - 48)*4, 155*width*4, width*4))
            if body != previous:
                changes.append(frame)
                previous = body
            if current == action:
                phase = get('world_kid_frame')
                back = 9 if phase < 14 else 7 if phase == 14 else 10
                assert pos == x - sign * back, (phase, pos, phases)
                if not phases or phase != phases[-1][0]:
                    phases.append((phase, frame))
                    if phase == 1:
                        session.request(47, scancode=40, action=0)
                        session.request(47, scancode=edge, action=1)
            elif phases:
                if interrupted:
                    assert current == 6 and not get('world_life'), (current, phases)
                    break
                assert current == 0 and pos == x - sign * 10, (current, pos, phases)
                assert [p for p, _ in phases] == list(range(5 if fast else 18)), phases
                if get('world_state'):
                    # The display trails the action cursor by one commit.
                    # Repeated 133 and 134 must hold for two and three ticks.
                    for phase, tick in phases[1:]:
                        visible = fast or phase not in (10, 12, 13)
                        assert (tick in changes) == visible, (phase, tick, changes)
                    assert frame in changes and frame - phases[-1][1] <= 7
                    assert all(b - a <= 7 for (_, a), (_, b) in zip(phases, phases[1:]))
                    break
        else:
            raise AssertionError((facing, action, current, pos, phases, changes))
        print('exit', facing, action, interrupted, phases, 'visible', changes, 'end', frame)
    finally:
        for key in (40, edge):
            session.request(47, scancode=key, action=0)


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            for facing in (4, 1):
                for fast in (True, False):
                    check_exit(session, symbols.address, text, facing, fast)
                check_exit(session, symbols.address, text, facing, True, interrupted=True)
            check(session, symbols.address, text)


if __name__ == '__main__':
    main()
