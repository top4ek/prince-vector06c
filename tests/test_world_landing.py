"""REG08: drop down the same shaft onto room 11's bottom floor."""
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, start

LEFT, RIGHT, DOWN = 37, 39, 40
FALL, DEAD, CROUCH, RECOVER, STAND = 4, 6, 10, 12, 13


def soft_landing(session, symbols, text, facing, hold):
    def read(name):
        return session.read(symbols.address(name), 1)[0]

    # At x=130 the left-facing fall continues down the shaft.
    start_x = 100 if facing == 1 else 130
    restart_at(session.request, lambda n: session.run_frames(min(n, 30)),
               text, symbols.address('walk_room_11'), 1, start_x, facing)
    forward, sign = (RIGHT, 1) if facing == 4 else (LEFT, -1)
    phases = []
    fields = set()
    try:
        for frame in range(30, 155):
            if frame == 58 and hold:
                session.request(47, scancode=DOWN, action=1)
            if frame == 88:
                session.request(47, scancode=DOWN, action=0)
                session.request(47, scancode=forward, action=1)
            state = read('world_state')
            x = read('placement_dx')
            assert read('world_life') == 3
            width, height, pixels = session.frame()
            if state == FALL:
                anchor = x
            elif state in (1, 2):
                assert frame >= 88 and read('world_kid_combat') == 0
                break
            else:
                assert state == 0 and read('world_row') == 2
                action, index = read('world_kid_combat'), read('world_kid_frame')
                if action == CROUCH:
                    assert x == (anchor + sign * (2, 5, 5)[index]) % 256
                    if not phases or phases[-1][0] != index:
                        phases.append((index, frame))
                    if hold and 80 <= frame < 88:
                        assert index == 2
                elif action == STAND:
                    assert not hold or frame >= 88
                    if len(phases) == 3:
                        phases.append((3, frame))
                else:
                    assert action == 0 and len(phases) == 4
                # Sample the last scanout before each phase transition.
                if len(phases) > 1 and phases[-1][1] == frame:
                    fields.add(previous[:width * (height - 10) * 4])
            previous = pixels
            session.run_frames(1)
        else:
            raise AssertionError('no control after landing')
    finally:
        for key in (DOWN, forward):
            session.request(47, scancode=key, action=0)
    assert [i for i, _ in phases] == [0, 1, 2, 3], phases
    durations = [b - a for (_, a), (_, b) in zip(phases, phases[1:])]
    assert all(4 <= n <= 5 for n in durations[:2 if hold else 3]), phases
    assert len(fields) == 3, phases
    print(f'{facing=} {hold=} 107/108/109/stand={phases} control={frame}')


def check(session, symbols, text, stories, room, row, life, pose, facing=4, initial_hp=3):
    def read(name, size=1):
        return int.from_bytes(session.read(symbols.address(name), size), 'little')

    # The normal 70-frame settling period skips the entire shortest fall.
    restart_at(session.request, lambda count: session.run_frames(min(count, 30)),
               text, symbols.address(f'walk_room_{room}'), row, 130, facing)
    assert read('walk_room', 2) == symbols.address(f'walk_room_{room}')
    assert (read('world_row'), read('placement_dx'), read('walk_direction')) == (row, 227, facing)
    assert read('world_state') == FALL and read('world_life') == 3
    if initial_hp != 3:
        session.request(42, addr=symbols.address('world_life'), data=[initial_hp])
    if stories == 2:
        # Compare mirrored offsets on the same support. Reset drift carries
        # the left fall into the shaft and clips the right rise at its edge.
        for name in ('world_start_fall', 'world_fall_drift'):
            session.request(42, addr=symbols.address(name), data=[0])
    contact = None
    previous = None
    recovery_ticks = set()
    changes = []
    forward = RIGHT if facing == 4 else LEFT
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
                    assert hp == initial_hp, (stories, frame, hp)
                    fall_x = x
                    before = frame, read('world_row'), hp
                else:
                    assert read('walk_room', 2) == symbols.address('walk_room_11')
                    assert (read('world_row'), state, hp, action) == (2, 0, life, pose)
                    contact, anchor = frame, x
                    assert anchor == (fall_x + (5 if facing == 4 else -5)) % 256
                    session.request(47, scancode=forward, action=1)
            else:
                assert hp == life, (stories, frame, hp)
                if pose == DEAD:
                    assert (state, action, x) == (0, DEAD, anchor)
                    if frame >= contact + 10:
                        assert changes[-1] < contact + 10, changes
                    if frame - contact == 90:
                        break
                elif state in (1, 2):
                    assert action == 0
                    assert recovery_ticks == set(range(42)), recovery_ticks
                    break
                else:
                    assert state == 0, (frame, state, action, x)
                    if action == RECOVER:
                        tick = read('world_kid_frame')
                        dx = (0 if tick < 30 else 2 if tick < 34 else 5 if tick < 36
                              else 7 if tick < 39 else 0)
                        assert x == (anchor + (dx if facing == 4 else -dx)) % 256, (frame, tick, x, anchor)
                        assert read('world_band_base') == (19 if tick < 36 else 18 if tick == 36 else 17)
                    assert action in (0, pose)
            if contact and pose == DEAD:
                assert read('world_kid_frame') == 5, frame
                assert read('world_band_base') == 16, frame
            session.run_frames(1)
        else:
            raise AssertionError(f'{stories}: no landing or movement after contact {contact}')
    finally:
        session.request(47, scancode=forward, action=0)
    worst = max((b - a, a, b) for a, b in zip(changes, changes[1:]))
    print(f'{stories}: {facing=} before(frame,row,hp)={before} contact={contact} hp={hp} '
          f'pose={pose} end={frame} worst visible gap={worst}')
    if pose == DEAD:
        for key in (162, DOWN):
            session.request(47, scancode=key, action=1)
        session.run_frames(20)
        for key in (DOWN, 162):
            session.request(47, scancode=key, action=0)
        session.run_frames(200)
        assert read('walk_room', 2) == symbols.address('walk_room_1')
        assert read('world_life') == 3 and read('world_kid_combat') == 0


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = Path(temp) / 'prince.fdd'
        shutil.copyfile(replay.DEFAULT_DISK, disk)
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            for facing in (1, 4):
                for hold in (False, True):
                    soft_landing(session, symbols, text, facing, hold)
                    session.run_frames(30)
                check(session, symbols, text, 3, 8, 2, 0, DEAD, facing)
                check(session, symbols, text, 2, 11, 0, 0, DEAD, facing, initial_hp=1)
                check(session, symbols, text, 2, 11, 0, 2, RECOVER, facing)


if __name__ == '__main__':
    main()
