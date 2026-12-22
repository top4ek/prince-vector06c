"""MOV04: compare transient input against an uninterrupted real-key replay."""
import shutil
import tempfile
from pathlib import Path

from PIL import Image

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, start

LEFT, UP, RIGHT, DOWN = 37, 38, 39, 40


def trace(session, addr, text, facing, action, pulse):
    forward, back = (RIGHT, LEFT) if facing == 4 else (LEFT, RIGHT)
    room = addr('walk_room_2')
    session.run_frames(12)
    restart_at(session.request, session.run_frames, text, room, 1, 120, facing)
    session.run_frames(30)

    def read(name):
        return session.read(addr(name), 1)[0]

    def picture():
        width, height, pixels = session.frame()
        return Image.frombytes('RGBA', (width, height), pixels).crop((112, 62, 400, 158))

    held = set()

    def key(code, down):
        session.request(47, scancode=code, action=int(down))
        (held.add if down else held.discard)(code)

    previous = picture()
    changes = [0]
    phases = []
    strip = Image.new('RGB', (288 * 4, 96))
    strip.paste(previous, (0, 0))
    first = {'jump': UP, 'crawl': DOWN, 'turn': back}[action]
    key(first, True)
    edge = None
    try:
        for tick in range(1, 121):
            session.run_frames(1)
            motion = read('world_state')
            low = read('world_kid_combat'), read('world_kid_frame')
            direction = read('walk_direction')
            x = (159 + read('placement_dx')) % 256
            phase = motion, low, direction, x
            if not phases or phases[-1] != phase:
                phases.append(phase)
            frame = picture()
            if frame != previous:
                changes.append(tick)
                previous = frame
            if tick == 5 and action != 'crawl':
                key(first, False)
            if action == 'crawl' and tick == 32:
                assert low == (10, 2), phases
                key(forward, True)
            if edge is None and ((action == 'jump' and motion == 3 and tick >= 16)
                                 or (action == 'turn' and motion == 7 and tick >= 5)
                                 or (action == 'crawl' and low == (10, 3))):
                edge = tick
                strip.paste(frame, (288, 0))
                if action == 'crawl':
                    key(forward, False)
                if pulse:
                    key(forward if action == 'turn' else back, True)
            if edge is not None and tick == edge + 4:
                strip.paste(frame, (576, 0))
                if pulse:
                    key(forward if action == 'turn' else back, False)
            if action == 'crawl' and tick == 68:
                key(DOWN, False)
    finally:
        for code in tuple(held):
            key(code, False)
    assert edge is not None and len(changes) > 2, (action, phases, changes)
    assert motion == 0 and low[0] == 0 and read('world_row') == 1, phases
    assert direction == (5 - facing if action == 'turn' else facing), phases
    if action == 'crawl':
        assert [p for _, (c, p), _, _ in phases if c == 10 and p >= 3] == list(range(3, 8)), phases
    strip.paste(frame, (864, 0))
    strip.save(f'build/interrupt-{action}-{facing}-{int(pulse)}.png')
    print(action, facing, pulse, 'pulse window', edge, edge + 4, 'first change', changes[1],
          'worst gap', max(b - a for a, b in zip(changes, changes[1:])), 'final', phase)
    return phases, frame


def check_turn_run(session, addr, text, facing, held):
    session.run_frames(12)
    restart_at(session.request, session.run_frames, text, addr('walk_room_2'), 1, 120, facing)
    session.run_frames(30)
    key, side, anchor = (RIGHT, 'right', 134) if facing == 1 else (LEFT, 'left', 106)
    phases = []
    session.request(47, scancode=key, action=1)
    try:
        for tick in range(1, 46):
            session.run_frames(1)
            if tick == 5 and not held:
                session.request(47, scancode=key, action=0)
            state = session.read(addr('world_state'), 1)[0]
            if not phases and state == 0:
                continue
            cursor = int.from_bytes(session.read(addr('cursor'), 2), 'little')
            if not phases or cursor != phases[-1]:
                phases.append(cursor)
            if state != 7:
                break
    finally:
        if held:
            session.request(47, scancode=key, action=0)
    turn = addr('turn_' + side)
    expected = [turn + i * addr('pose_size') for i in range(4 if held else 8)]
    expected.append(addr('run_' + side if held else 'walk_' + side + '_idle'))
    assert phases == expected, (facing, held, phases, expected)
    assert state == (2 if held else 0)
    assert (159 + session.read(addr('placement_dx'), 1)[0]) % 256 == anchor


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            for action in ('turn', 'crawl', 'jump'):
                for facing in (1, 4):
                    control, settled = trace(session, symbols.address, text, facing, action, False)
                    interrupted, final = trace(session, symbols.address, text, facing, action, True)
                    assert interrupted == control, (action, facing, control, interrupted)
                    assert final == settled, (action, facing, 'stale pose')
            for facing in (1, 4):
                for held in (False, True):
                    check_turn_run(session, symbols.address, text, facing, held)


if __name__ == '__main__':
    main()
