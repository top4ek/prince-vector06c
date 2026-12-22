"""REG06: Down across a two-story landing in loaded room 11."""
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, start

DOWN, FALL, CROUCH, RECOVER, STANDUP = 40, 4, 10, 12, 13


def check(session, symbols, text, edges):
    def read(name, size=1):
        return int.from_bytes(session.read(symbols.address(name), size), 'little')

    room = symbols.address('walk_room_11')
    restart_at(session.request, lambda n: session.run_frames(min(n, 30)),
               text, room, 0, 130, 4)
    assert read('walk_room', 2) == room and read('world_state') == FALL
    ticks = []
    changes = []
    previous = contact = low = exit_frame = None
    held = False
    try:
        for frame in range(30, 330):
            if frame in edges:
                held = edges[frame]
                session.request(47, scancode=DOWN, action=int(held))
            action = read('world_kid_combat')
            index = read('world_kid_frame')
            width, height, pixels = session.frame()
            field = pixels[:width * (height - 10) * 4]
            if field != previous:
                changes.append(frame)
                previous = field
            if read('world_state') == FALL:
                assert contact is None and read('world_life') == 3
            else:
                assert read('world_row') == 2 and read('world_life') == 2
                if contact is None:
                    contact = frame
                    anchor = read('placement_dx')
                    assert action == RECOVER
                if action == RECOVER:
                    if not ticks or index != ticks[-1]:
                        ticks.append(index)
                    if index == 0:
                        entry = field
                    if index == 3 and low is None:
                        low = field
                        assert entry != low, 'missing pose 108'
                    if 3 <= index < 30:
                        assert field == low, ('unstable recovery', frame)
                    if index == 31:
                        rise = field
                    if index == 32:
                        assert field == rise and rise != low, ('missing 110 hold', frame)
                elif exit_frame is None:
                    exit_frame = frame
                    assert ticks == list(range(30 if held else 42)), ticks
                    expected = (CROUCH, 2) if held else (0, 0)
                    assert (action, index) == expected, (edges, frame, action, index)
                if action == STANDUP:
                    assert not held and exit_frame is not None
                if exit_frame is not None and held:
                    assert (action, index) == (CROUCH, 2), frame
                    if frame == exit_frame + 6:
                        crouched = field
                    if frame > exit_frame + 6:
                        assert field == crouched, frame
                if exit_frame is not None and frame > max(edges) and action == 0:
                    if frame >= exit_frame + 6 and field != low:
                        break
            session.run_frames(1)
        else:
            raise AssertionError(('never stood up', edges, contact, exit_frame))
    finally:
        if held:
            session.request(47, scancode=DOWN, action=0)
    assert read('walk_room', 2) == room and read('placement_dx') == anchor
    gaps = [(b - a, a, b) for a, b in zip(changes, changes[1:])]
    print(edges, 'contact/exit/standing', contact, exit_frame, frame,
          'longest hold', max(gaps), 'worst fall gap', max(g for g in gaps if g[2] <= contact))


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = Path(temp) / 'prince.fdd'
        shutil.copyfile(replay.DEFAULT_DISK, disk)
        for edges in ({30: True, 244: False}, {30: True, 120: False},
                      {30: True, 120: False, 180: True, 244: False}):
            with boot(disk) as session:
                start(session, symbols, text, 1, 0, 0)
                check(session, symbols, text, edges)


if __name__ == '__main__':
    main()
