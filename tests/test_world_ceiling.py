"""MOV05: jumpup vs highjump and the reachable lip on the boot disk."""
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tests.test_world_edges import HANG, IDLE, JUMP, SHIFT, UP, check_jump_edges
from tools import replay
from tools.profile_world import boot, start


def check(session, addr, text, room, row, x, facing, outcome):
    target = addr(f'walk_room_{room}')
    restart_at(session.request, session.run_frames, text, target, row, x, facing)
    session.run_frames(40)
    base = addr('vertical_left' if facing == 1 else 'vertical_right')
    poses, changes = [], []
    previous = None
    for frame in range(121):
        if frame in (1, 6):
            session.request(47, scancode=UP, action=int(frame == 1))
        if frame == 1 and outcome == 'grab':
            session.request(47, scancode=SHIFT, action=1)
        if frame:
            session.run_frames(1)
        state = session.read(addr('world_state'), 1)[0]
        if state == JUMP:
            cursor = int.from_bytes(session.read(addr('cursor'), 2), 'little')
            phase = (cursor - base) // 5
            if not poses or poses[-1][1] != phase:
                poses.append((frame, phase))
        width, height, pixels = session.frame()
        border = (height - 256) // 2
        scale = (width - 2 * border) // 256
        left = border + (x - 30) * scale
        top = border + row * 80 - 48
        picture = b''.join(pixels[i:i + 60 * scale * 4] for i in range(
            (top * width + left) * 4, ((top + 125) * width + left) * 4, width * 4))
        if picture != previous:
            changes.append(frame)
            previous = picture
    session.request(47, scancode=SHIFT, action=0)
    expected = list(range(13))  # 67..79
    if outcome == 'open':
        expected.extend(range(13, 17))  # four extra 79s
    if outcome != 'grab':
        expected.extend(range(17, 22))  # shared hangdrop
    assert [p for _, p in poses] == expected, poses
    assert state == (HANG if outcome == 'grab' else IDLE), state
    assert int.from_bytes(session.read(addr('walk_room'), 2), 'little') == target
    assert session.read(addr('world_row'), 1)[0] == row
    for (start, phase), (end, _) in zip(poses, poses[1:]):
        assert 4 <= end - start <= 5, poses
        # Consecutive 79s at -6 share the same visible image.
        if phase >= 12 and phase != 15:
            assert any(start <= f <= end for f in changes), (poses, changes)
    print(room, row, x, facing, outcome, poses, changes)


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            for facing, offset in ((1, -2), (4, 4)):
                for room, row, hand, outcome in ((12, 1, 66, 'board'), (1, 2, 195, 'block'),
                                                 (9, 1, 94, 'open'), (9, 1, 38, 'grab')):
                    check(session, symbols.address, text, room, row, hand + offset, facing, outcome)
            check_jump_edges(session, symbols.address, text)


if __name__ == '__main__':
    main()
