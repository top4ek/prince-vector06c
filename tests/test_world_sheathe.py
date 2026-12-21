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
    session.request(42, addr=slot, data=[219, 3])
    for name, value in [('world_sword', 1), ('world_kid_combat', 1),
                        ('world_guard_action', 1), ('world_guard_wait', 0)]:
        session.request(42, addr=addr(name), data=[value])

    keys = [(40, 8, 21), (37, 85, 202), (39, 254, 322)]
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
                assert 8 < frame <= 21 and action == 0 and gap < 86, state
                sheathed = True
            else:
                assert action == 1, state
        elif not outside:
            assert action not in (1, 2), state
            if not locked:
                assert 85 < frame < 249 and gap >= 86 and x < 135, state
                outside = True
                left_x = x
                print('disengaged', state)
        else:
            assert not locked, state
            if action == 2 and not drawing:
                assert frame > 249 and x > left_x and gap < 86, state
                drawing = True
                print('drawing', state)
            if action == 1:
                assert drawing, state
                ready = True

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


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            check(session, symbols.address, text)


if __name__ == '__main__':
    main()
