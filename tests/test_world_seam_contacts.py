"""REG10: compare the last grip and first supported frame on both seam edges."""
import shutil
import tempfile
from pathlib import Path

from PIL import Image

from tests.room_entry import restart_at
from tests.test_world_seam import actor_metrics, SHIFT, UP
from tools import replay
from tools.profile_world import boot, start


def check(session, symbols, text, source, x, direction):
    def read(name, size=1):
        return int.from_bytes(session.read(symbols.address(name), size), 'little')

    def key(code, pressed):
        session.request(47, scancode=code, action=int(pressed))

    src = symbols.address(f'walk_room_{source}')
    dst = symbols.address('walk_room_6')
    right = direction == 4
    if right:
        # Prepared mirror: room 20 normally faces a gap in 7. Use the real
        # left platform of 6 instead, in this disposable emulator only.
        assert read('walk_room', 2) != src
        session.request(42, addr=src + 4, data=list(dst.to_bytes(2, 'little')))
    restart_at(session.request, session.run_frames, text, src, 1, x, direction)
    session.run_frames(100)
    assert (read('walk_room', 2), read('world_row'), read('world_state')) == (src, 1, 0)
    hang = grip = last = None
    changes = []
    wrapped = []
    poses = []
    key(SHIFT, True)
    key(UP, True)
    try:
        for frame in range(1, 401):
            session.run_frames(1)
            room = read('walk_room', 2)
            state = read('world_state')
            assert room in (src, dst) and read('walk_direction') == direction
            if state == 6:
                remaining = read('world_end', 2) - read('cursor', 2)
                index, remainder = divmod(17 * 5 - remaining, 5)
                # The destination load runs with 119 still selected.
                assert not remainder and (room == src or index == 16), (frame, remaining, room)
                if not poses or poses[-1] != index:
                    poses.append(index)
                assert read('world_row') == int(index < 6), (frame, index)
            if hang is None and state == 5:
                hang = frame
                key(UP, False)
            if room == dst and state == 0:
                key(UP, False)
                key(SHIFT, False)
            if hang is not None and frame == hang + 40:
                key(UP, True)
            width, height, pixels = session.frame()
            field = pixels[:width * 180 * 4]
            if field == last:
                continue
            last = field
            image = Image.frombytes('RGB', (width, height), pixels, 'raw', 'RGBX')
            if width == 512:
                image = image.resize((256, 256), Image.Resampling.NEAREST)
            actor = actor_metrics(image)
            if not actor:
                continue
            left, top, end, bottom = actor['bbox']
            if room == src:
                changes.append(frame)
                if state == 5:
                    grip = frame, actor['top']
                if state == 6 and (left < 128 if right else end >= 128):
                    wrapped.append((frame, actor['bbox']))
                continue
            assert grip and grip[1] == (68, 247 if right else 7, 248 if right else 8), grip
            assert poses == list(range(17)), poses
            assert state == 0 and read('world_row') == 0 and read('world_life') == 3
            assert bottom == 68 and bottom - top >= 34 and end - left >= 9, actor
            assert (8 <= left <= end < 32 if right else 216 <= left <= end < 232), actor
            gaps = [b - a for a, b in zip(changes, changes[1:]) if a != grip[0]]
            print(f'{source}->6: Up released at {hang}, renewed at {hang + 40}; '
                  f'grip={grip}, first support={frame, actor["bbox"]}, '
                  f'worst active gap={max(gaps)}, last source to support={frame - changes[-1]}')
            assert not wrapped, ('opposite edge during pull-up', wrapped)
            return
        raise AssertionError((source, hang, grip, changes))
    finally:
        key(UP, False)
        key(SHIFT, False)


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            check(session, symbols, text, 2, 14, 1)
            check(session, symbols, text, 20, 242, 4)


if __name__ == '__main__':
    main()
