"""ENV-17: take the sword, drop into room 10 and climb back for a second try."""
import shutil
import tempfile
from pathlib import Path

from PIL import Image

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, start


def check(session, symbols, text):
    addr = symbols.address
    room = addr('walk_room_15')

    def get(label, size=1):
        return int.from_bytes(session.read(addr(label), size), 'little')

    def key(code, pressed):
        session.request(47, scancode=code, action=int(pressed))

    def frame():
        w, h, pixels = session.frame()
        return Image.frombytes('RGBA', (w, h), pixels)

    # Include a byte on each side and both the floor lip and the air above it.
    area = (96, 220, 176, 240)
    restart_at(session.request, session.run_frames, text, room, 2, 130, 1)
    session.run_frames(30)
    present = frame().crop(area)
    floor = present.copy()
    floor.paste((64, 96, 128, 255), (16, 12, 64, 16))
    assert present != floor
    key(160, True)
    session.run_frames(30)
    key(160, False)
    assert not get('world_sword') and frame().crop(area) == present
    session.run_frames(8)

    restart_at(session.request, session.run_frames, text, room, 2, 92, 1)
    session.run_frames(30)
    key(160, True)
    strip = Image.new('RGBA', (8 * 144, 20 * 72))
    phases = []
    flashes = []
    backdrop = frame().crop((0, 0, 512, 150))
    health = frame().crop((0, 244, 128, 256))
    taken = None
    for i in range(160):
        if i == 24:
            key(160, False)
        image = frame()
        strip.paste(image.crop((96, 172, 240, 244)), (i % 8 * 144, i // 8 * 72))
        if get('world_sword') and taken is None:
            taken = i
        phase = get('world_kid_combat'), get('world_kid_frame')
        if not phases or phases[-1][1] != phase:
            phases.append((i, phase))
        if image.crop((0, 0, 512, 150)) != backdrop:
            assert all(lo == hi and lo >= 192 for lo, hi in image.getextrema()[:3]), i
            if not flashes or flashes[-1][1] != i:
                flashes.append([i, i])
            flashes[-1][1] += 1
        else:
            assert image.crop((0, 244, 128, 256)) == health, i
        session.run_frames(1)
    strip.save('build/sword-take.png')
    assert taken is not None and 0 < taken < 24
    print('White retraces [start,end):', flashes, 'phases:', phases)
    assert len(flashes) == 3 and all(0 < end - begin <= 5 for begin, end in flashes)
    assert [p for _, p in phases if p[0] in (9, 16)] == (
        [(9, n) for n in range(9)] + [(16, n) for n in range(18)])
    assert not get('world_kid_combat') and get('world_sword')

    def clean(label):
        assert get('walk_room', 2) == room
        for i in range(16):
            image = frame()
            if not i:
                image.save(f'build/sword-{label}.png')
            assert get('world_sword') and image.crop(area) == floor, (label, i)
            session.run_frames(1)

    key(39, True)
    # Resheathing backs away from the item, so sample before the earlier blackout.
    session.run_frames(78)
    clean('depart')
    session.run_frames(26)
    key(39, False)
    session.run_frames(100)
    assert get('walk_room', 2) == addr('walk_room_10') and get('world_sword')
    key(37, True)
    session.run_frames(5)
    key(37, False)
    session.run_frames(45)
    key(160, True)
    session.run_frames(8)
    key(38, True)
    session.run_frames(160)
    key(38, False)
    key(160, False)
    session.run_frames(80)
    clean('return')

    key(37, True)
    for _ in range(100):
        if (get('placement_dx') + 159) % 256 <= 92:
            break
        session.run_frames(1)
    key(37, False)
    session.run_frames(60)
    x = (get('placement_dx') + 159) % 256
    assert 68 <= x <= 92 and get('walk_direction') == 1, x
    key(160, True)
    for _ in range(40):
        assert get('world_sword') and get('world_kid_combat') not in (9, 10)
        session.run_frames(1)
    key(160, False)
    print('Sword taken at retrace', taken, 'clean on departure and return; retry x=', x)


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            check(session, symbols, text)


if __name__ == '__main__':
    main()
