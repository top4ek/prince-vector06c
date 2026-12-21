"""REG09: press Up one retrace either side of the last pull-up opportunity."""
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, start

SHIFT, UP = 160, 38
IDLE, HANG, CLIMB = 0, 5, 6


def check(session, addr, text, delay, expected):
    def read(name):
        return session.read(addr(name), 1)[0]

    def key(code, down):
        session.request(47, scancode=code, action=int(down))

    room = addr('walk_room_17')
    restart_at(session.request, session.run_frames, text, room, 2, 161, 1)
    session.run_frames(35)
    # Stage only the neighbouring hole: it exposes the right lip of block 15.
    # The grab itself must start the countdown on the intact board.
    tiles = session.read(addr('world_loose_tiles'), 24)
    boards = list(zip(tiles[::2], tiles[1::2]))
    base = addr('world_loose_state')
    panel = base + boards.index((17, 15))
    session.request(42, addr=base + boards.index((17, 16)), data=[0xff])
    session.run_frames(20)
    assert int.from_bytes(session.read(addr('walk_room'), 2), 'little') == room
    assert (read('world_row'), read('world_state'), session.read(panel, 1)[0]) == (2, IDLE, 0)

    grab = detach = previous = None
    changes = []
    trace = []
    key(SHIFT, True)
    key(UP, True)
    try:
        for frame in range(1, 161):
            if grab and frame == grab + delay + 1:
                key(UP, True)
            session.run_frames(1)
            state = read('world_state')
            phase = session.read(panel, 1)[0]
            if grab is None:
                if state != HANG:
                    continue
                grab = frame
                key(UP, False)
                assert read('world_ledge_attempt') == 15
            if phase == 0x18:
                assert state == HANG, (frame, state)
            if phase == 0x21 and detach is None:
                detach = frame
                key(UP, False)
            trace.append((frame, phase, state))
            width, height, pixels = session.frame()
            field = pixels[:width * (height - 10) * 4]
            if field != previous:
                changes.append(frame)
                previous = field
            if phase == 0x23:
                break
        else:
            raise AssertionError(('missing grab or collapse', trace))
    finally:
        key(UP, False)
        key(SHIFT, False)

    assert detach and grab and grab + delay < detach, trace
    before = detach - grab - 1
    assert trace[before][1:] == (0x19, CLIMB if expected == CLIMB else HANG), trace
    assert all(state == expected for _, _, state in trace[before + 1:]), trace
    assert read('world_row') == 2 and read('world_life') == 3
    assert any(frame > detach for frame in changes), 'frozen picture after detachment'
    print('grab, Up edge, boundary (frame, panel, action), worst visible interval:',
          grab, grab + delay, trace[before:before + 3],
          max(b - a for a, b in zip(changes, changes[1:])))


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = Path(temp) / 'prince.fdd'
        shutil.copyfile(replay.DEFAULT_DISK, disk)
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            check(session, symbols.address, text, 40, CLIMB)
            check(session, symbols.address, text, 41, IDLE)


if __name__ == '__main__':
    main()
