"""REG13: directed LEVEL1 crossings on the playable disk, not pointer probes.

Run xvfb-run -a python -m tests.test_world_traversal after tools.build.
Each start uses the disk loader. Only gated cases stage an active gate timer.
A return through a broken floor uses the same attempt, without another reset.
"""
import hashlib
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tests.test_world_links import DIRECTIONS, openings
from tools import level1, replay
from tools.profile_world import boot, start

LEFT, UP, RIGHT, SHIFT = 37, 38, 39, 160
RUN, JUMP, FALL, CLIMB = 2, 3, 4, 6
# Left room, right room, story, return command. Jump over unsupported
# doorposts; where the right side is a pit, climb from the story below.
SIDES = (
    (2, 3, 1, RUN), (3, 9, 1, JUMP), (6, 2, 0, CLIMB),
    (7, 8, 0, CLIMB), (8, 6, 0, RUN), (10, 19, 1, JUMP),
    (12, 20, 0, CLIMB), (14, 11, 2, JUMP), (15, 12, 0, RUN),
    (16, 23, 2, RUN), (17, 21, 0, JUMP), (19, 4, 1, JUMP),
    (20, 7, 1, RUN), (21, 5, 0, JUMP), (22, 16, 0, RUN),
    (23, 17, 1, JUMP), (5, 1, 0, CLIMB),
)
# Upper, lower, starting story, anchor, command. Up lands on loose floor;
# release before descent or the Prince can catch the lip instead of falling.
DROPS = (
    (1, 2, 2, 164, UP), (5, 6, 2, 140, UP), (7, 14, 2, 99, UP),
    (8, 11, 1, 92, RIGHT), (12, 19, 0, 168, LEFT), (15, 10, 2, 138, RIGHT),
    (16, 12, 2, 212, UP), (20, 4, 1, 140, UP), (22, 15, 0, 155, LEFT),
)
# No standing takeoff below the opening: empty top story in the shaft,
# or (15) the landing platform ends under the solid ceiling of 22.
NO_RETURN = {(2, 1), (11, 8), (19, 12), (4, 20), (15, 22)}


def check(session, addr, text, rooms):
    pointers = {addr(f'walk_room_{n}'): n for n in rooms}
    crossed = set()
    intervals = []

    gate_count = sum(room.kind(i) == level1.GATE for room in rooms.values() for i in range(30))
    tiles = session.read(addr('world_gate_tiles'), gate_count * 2)
    gates = list(zip(tiles[::2], tiles[1::2]))

    def read(name, size=1):
        return int.from_bytes(session.read(addr(name), size), 'little')

    def state():
        return (pointers[read('walk_room', 2)], read('world_row'),
                (159 + read('placement_dx')) % 256, read('world_state'),
                read('walk_direction'), read('world_life'))

    def stage(room, row, x, direction, gate=None):
        restart_at(session.request, session.run_frames, text,
                   addr(f'walk_room_{room}'), row, x, direction)
        session.run_frames(35)
        assert state() == (room, row, x, 0, direction, 3), state()
        if gate is not None:
            # Same timer as world_activate_gate; let the production tick lift it.
            slot = addr('world_gate_state') + 2 * gates.index((gate, 9))
            session.request(42, addr=slot + 1, data=[50])
            session.run_frames(40)
            assert session.read(slot, 1)[0] >= 12, gate

    def cross(source, target, action, keys, row):
        previous = state()
        assert previous[0] == source and previous[3] == 0 and previous[5] == 3, previous
        before = contact = last = None
        changes = []
        held = list(keys)

        def release():
            while held:
                session.request(47, scancode=held.pop(), action=0)

        try:
            for key in held:
                session.request(47, scancode=key, action=1)
            for frame in range(301):
                now = state()
                room, story, x, phase, facing, life = now
                width, height, pixels = session.frame()
                field = pixels[:width * (height - 10) * 4]
                if field != last:
                    changes.append(frame)
                    last = field
                # world_find_ledge temporarily borrows the upper pointer
                # during a jump. Only the pull-up commits a room change.
                if action == CLIMB and phase == JUMP and room == target:
                    session.run_frames(1)
                    continue
                if keys == (UP,) and frame == 12:
                    release()
                if contact is None and room == target:
                    before, contact = (frame - 1, previous), (frame, now)
                    assert previous[0] == source and story == row, (before, contact)
                    assert (phase, facing, life) == (action, previous[4], previous[5]), (before, contact)
                    if action == FALL:
                        assert previous[1] == 2 and previous[3] == FALL and abs(x - previous[2]) < 12, (before, contact)
                    elif rooms[source].right == target:
                        assert facing == 4 and previous[2] > 220 and x < 35, (before, contact)
                    elif rooms[source].left == target:
                        assert facing == 1 and previous[2] < 35 and x > 220, (before, contact)
                    else:
                        assert action == CLIMB and previous[1] == 0 and abs(x - previous[2]) < 40, (before, contact)
                    release()
                if contact is not None:
                    assert room == target, (source, target, now)
                    if frame == contact[0] + 65:
                        assert changes[-1] > contact[0] and field.count(field[:4]) < len(field) // 4, now
                        break
                else:
                    assert room == source, (source, target, now)
                previous = now
                session.run_frames(1)
            else:
                raise AssertionError((source, target, keys, now))
        finally:
            release()
        gap = max((b - a, a, b) for a, b in zip(changes, changes[1:]))
        intervals.append((gap, source, target))
        crossed.add((source, target))
        print(f'{source}->{target} {keys}: {before} -> {contact} -> {(frame, now)} gap={gap}', flush=True)

    for left, right, row, back in SIDES:
        gate = left if rooms[left].kind(row * 10 + 9) == level1.GATE else None
        stage(left, row, 229, 4, gate)
        cross(left, right, RUN, (RIGHT,), row)
        x, keys = {RUN: (20, (LEFT,)), JUMP: (63, (LEFT, UP)), CLIMB: (21, (SHIFT, UP))}[back]
        stage(right, row + (back == CLIMB), x, 1, gate)
        cross(right, left, back, keys, row)
    for upper, lower, row, x, key in DROPS:
        stage(upper, row, x, 1 if key == LEFT else 4)
        cross(upper, lower, FALL, (key,), 0)
        if (lower, upper) not in NO_RETURN:
            session.run_frames(35)
            if lower == 10:
                # Face the lip we ran off in 15.
                session.request(47, scancode=LEFT, action=1)
                session.run_frames(8)
                session.request(47, scancode=LEFT, action=0)
                session.run_frames(80)
            cross(lower, upper, CLIMB, (SHIFT, UP), 2)

    expected = set()
    for n, room in rooms.items():
        for direction in DIRECTIONS:
            dest = getattr(room, direction)
            if not dest:
                continue
            if n in (13, 18, 24):
                print('prepared only:', n, direction, dest)
            elif not list(openings(room, direction, rooms[dest])):
                print('sealed:', n, direction, dest)
            elif (n, dest) in NO_RETURN:
                print('no takeoff:', n, direction, dest)
            else:
                expected.add((n, dest))
    assert crossed == expected, (expected - crossed, crossed - expected)
    print(len(crossed), 'directed crossings; worst visible interval including load:', max(intervals))


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = Path(temp) / 'prince.fdd'
        shutil.copyfile(replay.DEFAULT_DISK, disk)
        print('SHA256', hashlib.sha256(disk.read_bytes()).hexdigest())
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            check(session, symbols.address, text, level1.load().rooms)


if __name__ == '__main__':
    main()
