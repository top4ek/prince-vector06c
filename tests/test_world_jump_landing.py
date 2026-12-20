"""REG11: distinguish a release, a reversal and a renewed run at landing."""
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, start

LEFT, UP, RIGHT = 37, 38, 39
RUN, JUMP, REVERSE, BRAKE = 2, 3, 9, 11
POSE_BYTES = 5


def check(session, symbols, text, command, phase):
    addr = symbols.address

    def read(name, size=1):
        return int.from_bytes(session.read(addr(name), size), 'little')

    def key(code, down):
        session.request(47, scancode=code, action=int(down))

    room = addr('walk_room_2')
    restart_at(session.request, session.run_frames, text, room, 1, 60, 4)
    cycle = addr('cycle_right')
    changes = []
    previous = before = contact = edge = None
    key(RIGHT, True)
    try:
        for _ in range(40):
            if read('world_state') == RUN:
                break
            session.run_frames(1)
        else:
            raise AssertionError('no run before takeoff')
        key(UP, True)
        session.run_frames(6)
        key(UP, False)
        assert read('world_state') == JUMP and read('world_jump_run')
        if command == 'renew':
            key(RIGHT, False)

        for frame in range(100):
            state = read('world_state')
            cursor = read('cursor', 2)
            facing = read('walk_direction')
            x = (159 + read('placement_dx')) % 256
            assert read('walk_room', 2) == room and read('world_row') == 1
            width, height, pixels = session.frame()
            field = pixels[:width * (height - 10) * 4]
            if field != previous:
                changes.append(frame)
                previous = field

            if state == JUMP:
                assert contact is None and facing == 4
                before = frame, x
                boundary = 'before' if cursor + POSE_BYTES == read('world_end', 2) else None
            elif contact is None:
                assert before and (state, cursor, facing) == (RUN, cycle, 4)
                contact = frame, x
                boundary = 'contact'
            else:
                boundary = 'after' if frame == contact[0] + 1 else None
                if state != RUN or cursor != cycle:
                    assert edge is not None, (command, phase, frame)
                    expected = {'release': (BRAKE, 4), 'reverse': (REVERSE, 1),
                                'renew': (RUN, 4), 'hold': (RUN, 4)}[command]
                    assert (state, facing) == expected, (command, phase, frame, state, facing)
                    if state == RUN:
                        assert cursor == cycle + POSE_BYTES and x > contact[1]
                    break
                assert facing == 4

            if edge is None and phase == boundary:
                edge = frame
                if command in ('release', 'reverse'):
                    key(RIGHT, False)
                if command == 'reverse':
                    key(LEFT, True)
                elif command == 'renew':
                    key(RIGHT, True)
            session.run_frames(1)
        else:
            raise AssertionError((command, phase, 'no response after landing'))
    finally:
        key(RIGHT, False)
        key(LEFT, False)
    worst = max((b - a, a, b) for a, b in zip(changes, changes[1:]))
    print(f'{command}/{phase} edge={edge} (frame,x) {before} -> {contact} -> {(frame, x)} '
          f'state={state} facing={facing} worst visible gap={worst}')


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            check(session, symbols, text, 'hold', 'contact')
            for command in ('release', 'reverse', 'renew'):
                for phase in ('before', 'contact', 'after'):
                    check(session, symbols, text, command, phase)


if __name__ == '__main__':
    main()
