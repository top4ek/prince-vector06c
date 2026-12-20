"""REG02: compare a plain run with the running jump on the same loaded seam."""
import hashlib
import shutil
import tempfile
from pathlib import Path

from . import level1, replay
from .profile_world import boot, start
from .resource_bounds import number


def trace(session, symbols, text, jump):
    start(session, symbols, text, 21, 0, 235)
    rooms = {symbols.address(f'walk_room_{n}'): n for n in (21, 5)}
    pointer = symbols.address('walk_room')
    anchor = number(text, r'\d+ +walk_anchor')
    size = number(text, r'\d+ +world_mask_size')
    mask = number(text, r'\d+ +scratch') - 512 - size
    fields = [symbols.address(name) for name in (
        'world_row', 'world_state', 'placement_dx', 'world_foot_x',
        'world_fall_depth', 'world_life', 'walk_direction')]
    previous = pixels = None
    changes, blank = [], []
    crossed = False
    print('jump' if jump else 'run', 'frame room row state anchor foot depth life direction')
    for frame in range(151):
        if frame:
            session.request(8)
        ptr = int.from_bytes(session.read(pointer, 2), 'little')
        room = rooms[ptr]
        state = [session.read(addr, 1)[0] for addr in fields]
        state[2] = (state[2] + anchor) % 256
        if (room, state) != previous:
            print('coverage', hashlib.sha256(session.read(mask, size)).hexdigest()[:12])
            print(frame, room, *state)
            previous = room, state
        _, _, image = session.frame()
        if image != pixels:
            if image.count(image[:4]) == len(image) // 4:
                blank.append(frame)
            else:
                changes.append(frame)
                if len(blank) == 1:
                    blank.append(frame)
                print('visible', frame, hashlib.sha256(image).hexdigest()[:12])
            pixels = image
        if frame == 0:
            session.request(47, scancode=39, action=1)
        if jump and frame in (5, 9):
            session.request(47, scancode=38, action=int(frame == 5))
        if room == 5 and not crossed:
            session.request(47, scancode=39, action=0)
            crossed = True
    if not crossed or len(blank) != 2 or room != 5:
        raise replay.ReplayError('expected one complete 21 → 5 load')
    print('blackout [start, end)', *blank)
    print('worst visible interval (frames, start, end)',
          max((b - a, a, b) for a, b in zip(changes, changes[1:])
              if b < blank[0] or a >= blank[1]))


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    level = level1.load()
    for n in (21, 5):
        room = level.rooms[n]
        print(n, 'row 0 kinds', [room.kind(i) for i in range(10)],
              'support', level1.room_support_spans(room, 0))
    with tempfile.TemporaryDirectory() as temp:
        disk = Path(temp) / 'prince.fdd'
        shutil.copyfile(replay.DEFAULT_DISK, disk)
        for jump in (False, True):
            with boot(disk) as session:
                trace(session, symbols, text, jump)


if __name__ == '__main__':
    main()
