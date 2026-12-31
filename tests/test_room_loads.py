"""ENV-19: xvfb-run -a python -m tests.test_room_loads after tools.build."""
import hashlib
from pathlib import Path
import shutil
import tempfile

from PIL import Image

from tests.room_entry import enter_room_5, restart_at
from tools import build, level1, profile_world, replay
from tools.room_codec import pack_room


def decode_mask(data):
    mask = bytearray(8192)
    stream = iter(data)
    for column in range(32):
        for _ in range(next(stream)):
            start = column * 256 + next(stream)
            length = next(stream)
            mask[start:start + length] = bytes([next(stream)]) * length
    return mask


def observer(addr):
    # Count actual reads and overlay dispatches, including those between samples.
    return f'''
local pc = GetPC()
if pc == {addr('world_stage_room')} then
  loading = true
  loads = (loads or 0) + 1
  reads, calls, phase = 0, 0, 1
elseif pc == {addr('fdd_read')} then
  if not loading then bad = 1 end
  reads = (reads or 0) + 1
elseif pc == {addr('draw_background')} then
  loading, phase = false, 2
elseif pc == {addr('world_load_mask')} then phase = 3
elseif pc == {addr('clear_workspace')} then phase = 4
elseif pc == {addr('world_overlay')} then calls = (calls or 0) + 1
elseif pc == {addr('reveal_walk_room')} then phase = 5
else return end
DrawText(1, string.format('%d %d %d %d %d', loads or 0, phase or 0,
         reads or 0, calls or 0, bad or 0), 0, 0)
'''


def check(session, text, addr, disk, level):
    assets = level.room_assets()
    slot = (1 + (addr('world_overlay_bank') & 3)) * 65536 + addr('world_overlay')
    loads = 0
    series = []
    seen = set()
    checked = set()

    def sample(count):
        nonlocal loads
        for _ in range(count):
            session.request(8)
            events = session.request(110).get('overlays', [])
            if not events:
                continue
            n, phase, reads, calls, bad = map(int, events[0]['text'].split())
            assert not bad, 'FDD read outside room loading'
            if not n or phase < 2:
                continue
            # The next room pointer can change before its loader starts.
            if n == loads:
                room, extra = series[-1][:2]
            else:
                pointer = int.from_bytes(session.read(addr('walk_room'), 2), 'little')
                record = session.read(pointer, 19)
                room = record[18]
                sectors, cylinder, extra = record[6:9]
                assert n == loads + 1 and phase == 2, (room, n, phase)
                loads = n
                art = assets[room]
                data = art.background + art.coverage
                assert pointer == addr(f'walk_room_{room}')
                assert cylinder == build.ROOM_CYLINDER + room - 1
                assert sectors == (len(data) + build.SECTOR_BYTES - 1) // build.SECTOR_BYTES
                assert record[9:13] == (len(art.background).to_bytes(2, 'little') +
                                        len(art.coverage).to_bytes(2, 'little'))
                start = cylinder * build.CYLINDER_BYTES
                end = start + sectors * build.SECTOR_BYTES
                overlay = disk[end:start + build.CYLINDER_BYTES]
                assert reads == sectors + extra, (room, reads)
                assert disk[start:start + len(data)] == session.read(addr('scratch'), len(data)) == data, room
                assert bool(extra) == bool(art.patches), room
                assert extra * build.SECTOR_BYTES <= build.WORLD_OVERLAY_BYTES
                assert not any(overlay[extra * build.SECTOR_BYTES:]), room
                if extra:
                    size = extra * build.SECTOR_BYTES
                    assert session.read(slot, size) == overlay[:size], room
                seen.add(room)
                series.append([room, extra, session.request(19)['frameNum'], None])
            assert extra or not calls, f'stale overlay executed in room {room}'
            if phase == 3 and (n, phase) not in checked:
                assert pack_room(session.read(0x8000, 16384)) == assets[room].background, room
                checked.add((n, phase))
            if phase == 4 and not calls and (n, phase) not in checked:
                assert session.read(addr('world_mask'), 8192) == decode_mask(assets[room].coverage), room
                checked.add((n, phase))
            if phase == 5 and series[-1][-1] is None:
                assert (n, 3) in checked and (n, 4) in checked, (room, checked)
                assert bool(calls) == bool(extra), (room, calls, extra)
                series[-1][-1] = session.request(19)['frameNum']

    captures = Path('build/room-loads')
    captures.mkdir(exist_ok=True)

    def visible(room):
        assert series[-1][0] == room and series[-1][-1], series[-1]
        width, height, pixels = session.frame()
        assert pixels.count(pixels[:4]) < len(pixels) // 4, room
        image = Image.frombytes('RGBA', (width, height), pixels)
        image.convert('RGB').save(captures / f'{room:02}-{series[-1][-1]}.png')
        print(*series[-1], hashlib.sha256(pixels).hexdigest()[:16])

    def stage(room, row, x, direction):
        print('restart', room, row, x, direction)
        before = loads

        def wait_for_reveal(limit):
            # Waiting after reveal gives the guard in room 3 a free strike.
            for _ in range(limit):
                sample(1)
                if loads > before and series[-1][-1] is not None:
                    sample(1)  # capture a complete scan of the revealed room
                    return
            raise AssertionError(f'room {room} did not reveal within {limit} frames')

        restart_at(session.request, wait_for_reveal, text, addr(f'walk_room_{room}'), row, x, direction)
        visible(room)

    labels = {key: addr(key) for key in ('world_state', 'world_life', 'walk_room')}
    enter_room_5(session.request, sample, labels, text)
    assert [entry[0] for entry in series] == [21, 5], series
    print('restart 21 0 235 4; Right + Up', series[0])
    visible(5)
    # One keyboard entry per destination where a crossing is reproducible.
    # The 15 -> 10 entry runs off the bottom story; the others cross a side.
    for source, target, row, x, key in (
            (2, 3, 1, 225, 39), (3, 2, 1, 20, 37), (3, 9, 1, 229, 39),
            (19, 4, 1, 229, 39), (20, 7, 1, 229, 39), (15, 10, 2, 135, 39),
            (14, 11, 2, 229, 39), (15, 12, 0, 229, 39), (12, 15, 0, 21, 37),
            (22, 16, 0, 229, 39), (23, 17, 1, 229, 39), (10, 19, 1, 229, 39),
            (7, 20, 1, 21, 37), (17, 21, 0, 229, 39), (16, 22, 0, 21, 37),
            (16, 23, 2, 229, 39)):
        stage(source, row, x, 1 if key == 37 else 4)
        before = loads
        session.request(47, scancode=key, action=1)
        try:
            for _ in range(120):
                sample(1)
                if loads > before:
                    break
        finally:
            session.request(47, scancode=key, action=0)
        sample(45)
        assert loads == before + 1
        visible(target)
        assert session.read(labels['world_life'], 1)[0] > 0, (source, target)

    for number, room in sorted(level.rooms.items()):
        if number in seen:
            continue
        spans = [(b - a, row, (a + b) // 2) for row in range(3)
                 for a, b in level1.room_support_spans(room, row)]
        _, row, x = max(spans, default=(0, 1, 128))
        stage(number, row, x, 4)
    assert seen == set(range(1, 25))
    assert all(entry[-1] for entry in series), series
    assert any(a[1] and not b[1] and c[1] and a[0] != c[0]
               for a, b, c in zip(series, series[1:], series[2:])), series


def run():
    text = Path('build/prototype.lst').read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as tmp:
        disk = Path(tmp) / 'prince.fdd'
        shutil.copyfile('prince.fdd', disk)
        script = Path(tmp) / 'loads.lua'
        script.write_text(observer(symbols.address))
        with profile_world.boot(disk) as session:
            profile_world.start(session, symbols, text, 1, 0, 0)
            assert session.read(symbols.address('walk_room'), 2) == symbols.address('walk_room_1').to_bytes(2, 'little')
            session.request(51, data=True)
            session.request(84, name='loads', path=str(script), active=True)
            check(session, text, symbols.address, disk.read_bytes(), level1.load())


if __name__ == '__main__':
    run()
