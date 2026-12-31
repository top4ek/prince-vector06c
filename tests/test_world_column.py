"""REG03: run behind the foreground post and off both ends of real masonry."""
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, start

LEFT, RIGHT = 37, 39
IDLE, RUN, FALL = 0, 2, 4


def check(session, symbols, text, arrow, initial, direction):
    def read(name, size=1):
        return int.from_bytes(session.read(symbols.address(name), size), 'little')

    room = symbols.address('walk_room_10')
    restart_at(session.request, session.run_frames, text, room, 0, initial, direction)
    changes = []
    trace = []
    previous = None
    session.request(47, scancode=arrow, action=1)
    try:
        for frame in range(130):
            assert read('walk_room', 2) == room and read('world_row') == 0
            assert read('walk_direction') == direction and read('world_life') == 3
            x = (159 + read('placement_dx')) % 256
            state = read('world_state')
            if not frame:
                assert (x, state) == (initial, IDLE)
            if not trace or (x, state) != trace[-1][1:3]:
                trace.append((frame, x, state, read('world_foot_x')))
            width, _, pixels = session.frame()
            band = pixels[:width * 82 * 4]
            if band != previous:
                changes.append(frame)
                previous = band
            if state == FALL:
                break
            session.run_frames(1)
        else:
            raise AssertionError(trace)
    finally:
        session.request(47, scancode=arrow, action=0)

    # Top story: the post in zero-based column 5 (128..151) is part
    # of the platform at 91..210 (visible lip through X=210).
    # Compare foot contacts, not sprite anchors.
    contacts = [foot for _, x, state, foot in trace if state == RUN and x != initial]
    assert all(91 <= foot <= 210 for foot in contacts), trace
    assert any(128 <= foot <= 151 for foot in contacts), trace
    fall = trace[-1][3]
    if arrow == RIGHT:
        assert contacts[0] < 128 and contacts[-1] > 151 and 211 <= fall < 235, trace
    else:
        assert contacts[0] > 151 and contacts[-1] < 128 and 67 <= fall < 91, trace
    worst = max((b - a, a, b) for a, b in zip(changes, changes[1:]))
    print(f'arrow={arrow} worst visible gap={worst} (frame, x, state, foot)={trace}')


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            check(session, symbols, text, RIGHT, 104, 4)
            check(session, symbols, text, LEFT, 181, 1)


if __name__ == '__main__':
    main()
