"""REG12: inventory directed MAP entries on the booted disk, not route proof.

Run xvfb-run -a python -m tests.test_world_links after tools.build.
Rows/columns are zero-based candidate openings, not guaranteed moves. A reverse
pointer does not prove a climb, a surviving fall or an open gate (REG13).
"""
import shutil
import tempfile
from pathlib import Path

from tools import level1, replay
from tools.profile_world import boot, start

DIRECTIONS = {'left': 2, 'right': 4, 'up': 14, 'down': 16}
OPPOSITE = {'left': 'right', 'right': 'left', 'up': 'down', 'down': 'up'}
BLOCK = 20


def openings(source, direction, target):
    if direction in ('left', 'right'):
        left, right = (source, target) if direction == 'right' else (target, source)
        for row in range(3):
            a, b = left.kind(row * 10 + 9), right.kind(row * 10)
            if BLOCK not in (a, b):
                yield f'row{row}' + ('/gate' if a == level1.GATE else '')
    else:
        upper, lower = (source, target) if direction == 'down' else (target, source)
        for col in range(10):
            floor = upper.kind(20 + col)
            if lower.kind(col) != BLOCK and floor in (level1.SPACE, level1.LOOSE):
                yield f'col{col}' + ('/loose' if floor == level1.LOOSE else '')


def inventory(session, symbols, level):
    pointers = {n: symbols.address(f'walk_room_{n}') for n in level.rooms}
    links = {}
    for n, room in level.rooms.items():
        record = session.read(pointers[n], 19)
        assert record[18] == n, (n, record)
        links[n] = {}
        for direction, offset in DIRECTIONS.items():
            address = int.from_bytes(record[offset:offset + 2], 'little')
            dest = getattr(room, direction)
            assert address == (pointers[dest] if dest else 0), (n, direction, dest, address)
            if dest:
                links[n][direction] = dest

    reached = {level.start.room}
    pending = [level.start.room]
    while pending:
        for dest in links[pending.pop()].values():
            if dest not in reached:
                reached.add(dest)
                pending.append(dest)
    prepared = sorted(links.keys() - reached)
    print('Prepared only:', prepared, 'directed links:', sum(map(len, links.values())))
    assert prepared == [13, 18, 24], prepared  # REQ-FG-001
    for n, neighbors in links.items():
        for direction, dest in neighbors.items():
            reverse = OPPOSITE[direction]
            back = reverse if links[dest].get(reverse) == n else 'none'
            entry = 'MAP' if n in reached else 'prepared'
            lanes = ','.join(openings(level.rooms[n], direction, level.rooms[dest]))
            print(f'{n} {direction} -> {dest}: {entry}, reverse={back}, '
                  f'opening={lanes or "blocked"}, arrival={links[dest]}')


def crossing(session, symbols):
    def read(name, size=1):
        return int.from_bytes(session.read(symbols.address(name), size), 'little')

    source = symbols.address('walk_room_2')
    target = symbols.address('walk_room_3')
    assert read('walk_room', 2) == source and read('world_state') == 0
    before = contact = previous = None
    changes = []
    session.request(47, scancode=39, action=1)
    try:
        for frame in range(131):
            room = read('walk_room', 2)
            x = (159 + read('placement_dx')) % 256
            assert (read('world_row'), read('walk_direction'), read('world_life')) == (1, 4, 3)
            width, height, pixels = session.frame()
            field = pixels[:width * (height - 10) * 4]
            if field != previous:
                changes.append(frame)
                previous = field
            if room == source:
                assert contact is None
                before = frame, x
            else:
                assert room == target and read('world_state') == 2
                if contact is None:
                    assert before and x < before[1]
                    contact = frame, x
                elif x != contact[1]:
                    assert x > contact[1]
                    if changes[-1] > contact[0]:
                        break
            session.run_frames(1)
        else:
            raise AssertionError('2 right -> 3 did not resume on row 1')
    finally:
        session.request(47, scancode=39, action=0)
    worst = max((b - a, a, b) for a, b in zip(changes, changes[1:]))
    print(f'2 right -> 3 (frame,x): {before} -> {contact} -> {(frame, x)}, worst gap={worst}')


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = Path(temp) / 'prince.fdd'
        shutil.copyfile(replay.DEFAULT_DISK, disk)
        with boot(disk) as session:
            start(session, symbols, text, 2, 1, 225)
            inventory(session, symbols, level1.load())
            crossing(session, symbols)


if __name__ == '__main__':
    main()
