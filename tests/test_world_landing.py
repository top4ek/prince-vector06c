"""REG08: drop down the same shaft onto room 11's bottom floor."""
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, start

RIGHT, FALL, RECOVER, DEAD = 39, 4, 12, 6


def check(session, symbols, text, stories, room, row, life, pose):
    def read(name, size=1):
        return int.from_bytes(session.read(symbols.address(name), size), 'little')

    # The normal 70-frame settling period skips the entire shortest fall.
    restart_at(session.request, lambda count: session.run_frames(min(count, 30)),
               text, symbols.address(f'walk_room_{room}'), row, 130, 4)
    assert read('walk_room', 2) == symbols.address(f'walk_room_{room}')
    assert (read('world_row'), read('placement_dx'), read('walk_direction')) == (row, 227, 4)
    assert read('world_state') == FALL and read('world_life') == 3
    contact = None
    previous = None
    recovery_ticks = set()
    changes = []
    try:
        for frame in range(30, 300):
            state = read('world_state')
            hp = read('world_life')
            action = read('world_kid_combat')
            x = read('placement_dx')
            if action == RECOVER:
                recovery_ticks.add(read('world_kid_frame'))
            width, height, pixels = session.frame()
            field = pixels[:width * (height - 10) * 4]
            if field != previous:
                changes.append(frame)
                previous = field
            if contact is None:
                if state == FALL:
                    assert hp == 3, (stories, frame, hp)
                    before = frame, read('world_row'), hp
                else:
                    assert read('walk_room', 2) == symbols.address('walk_room_11')
                    assert (read('world_row'), state, hp, action) == (2, 0, life, pose)
                    contact, anchor = frame, x
                    session.request(47, scancode=RIGHT, action=1)
            else:
                assert hp == life, (stories, frame, hp)
                if pose == DEAD:
                    assert (state, action, x) == (0, DEAD, anchor)
                    if frame - contact == 90:
                        break
                elif state in (1, 2):
                    assert action == 0
                    if pose == RECOVER:
                        assert recovery_ticks == set(range(29)), recovery_ticks
                    else:
                        assert frame - contact <= 5, (contact, frame)
                    break
                else:
                    assert state == 0 and x == anchor, (stories, frame, state, x, action)
                    assert action in (0, pose)
            session.run_frames(1)
        else:
            raise AssertionError(f'{stories}: no landing or movement after contact {contact}')
    finally:
        session.request(47, scancode=RIGHT, action=0)
    worst = max((b - a, a, b) for a, b in zip(changes, changes[1:]))
    print(f'{stories}: before(frame,row,hp)={before} contact={contact} hp={hp} '
          f'pose={pose} end={frame} worst visible gap={worst}')


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = Path(temp) / 'prince.fdd'
        shutil.copyfile(replay.DEFAULT_DISK, disk)
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            for case in [(1, 11, 1, 3, 0), (2, 11, 0, 2, RECOVER), (3, 8, 2, 0, DEAD)]:
                check(session, symbols, text, *case)
                session.run_frames(30)


if __name__ == '__main__':
    main()
