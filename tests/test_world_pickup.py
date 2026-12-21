"""ENV-16: real action edges on both item floors of the boot disk."""
import shutil
import tempfile
from pathlib import Path

from PIL import Image

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, start


def check(session, addr, text, room, center, item, take):
    def get(name, size=1):
        return int.from_bytes(session.read(addr(name), size), 'little')

    def key(code, down):
        session.request(47, scancode=code, action=int(down))

    def stage(offset, direction=1):
        # Let the keyboard scan observe releases before the disk restart.
        session.run_frames(8)
        target = addr(f'walk_room_{room}')
        restart_at(session.request, session.run_frames, text, target, 2, center + offset, direction)
        session.run_frames(30)
        assert not get('walk_held') and get('walk_direction') == direction
        assert get('walk_room', 2) == target and get('world_row') == 2
        assert not get(item) and not get('world_state')

    def x():
        return (get('placement_dx') + 159) % 256

    def trace(count):
        changes = []
        for frame in range(count):
            state = get('world_kid_combat'), get('world_kid_frame'), get(item), x()
            if not changes or changes[-1][1:] != state:
                changes.append((frame, *state))
            session.run_frames(1)
        return changes

    for offset, direction in [(23, 4), (0, 4), (36, 1)]:
        # Facing away, backing into space, or a full block too far.
        stage(offset, direction)
        key(160, True)
        states = trace(30)
        key(160, False)
        assert all(not action and not used for _, action, _, used, _ in states), states

    for held in (False, True):
        stage(36)
        if held:
            key(160, True)
            session.run_frames(8)
        key(37, True)
        states = trace(150 if held else 70)
        key(37, False)
        session.run_frames(30)
        assert min(s[-1] for s in states) < center + 12, states
        assert not get(item) and all(not s[3] for s in states), states
        if held:
            key(160, False)

    for crouched in (False, True):
        stage(24)
        if crouched:
            key(40, True)
            session.run_frames(25)
            assert (get('world_kid_combat'), get('world_kid_frame'), get(item)) == (10, 2, 0)
        key(160, True)
        states = trace(24)
        if crouched:
            key(40, False)
        end = next((i for i, s in enumerate(states) if s[1] == take), None)
        assert end is not None, states
        assert [s[2] for s in states[:end] if s[1] == 10] == ([2] if crouched else [0, 1, 2]), states
        assert all(not s[3] for s in states[:end]) and states[end][3], states
        print(room, 'crouched' if crouched else 'standing', states[:end + 1])
        states.extend(trace(150))
        key(160, False)
        assert sum(a[1] != take and b[1] == take for a, b in zip(states, states[1:])) == 1, states
        assert get(item) and not get('world_kid_combat'), states

    stage(0)
    key(160, True)
    session.run_frames(4)
    key(160, False)
    strip = Image.new('RGB', (6 * 128, 80))
    for i in range(6):
        width, height, pixels = session.frame()
        image = Image.frombytes('RGBA', (width, height), pixels)
        strip.paste(image.crop((2 * center - 48, 160, 2 * center + 80, 240)), (128 * i, 0))
        session.run_frames(4)
    strip.save(f'build/pickup-{room}.png')
    assert get(item), (room, x(), get('world_kid_combat'), get('world_state'))


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            check(session, symbols.address, text, 15, 68, 'world_sword', 9)
            check(session, symbols.address, text, 5, 92, 'world_flask_state', 11)


if __name__ == '__main__':
    main()
