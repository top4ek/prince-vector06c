"""CBT06/17: sample strike extension and recovery in mapped guard rooms."""
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, start


def strike(session, addr, text, facing, gap, mode, hp=3, *, room=3):
    def get(name, size=1):
        return int.from_bytes(session.read(addr(name), size), 'little')

    def put(name, value):
        session.request(42, addr=addr(name), data=[value])

    kid = mode == 'kid'
    armed = mode != 'unarmed'
    row, anchor = {3: (1, 188), 21: (0, 164)}[room]
    x = anchor + (-18 if facing == 4 else 2)
    target = addr(f'walk_room_{room}')
    restart_at(session.request, session.run_frames, text, target, row, x, facing)
    assert get('walk_room', 2) == target
    slot = get('world_guard_slot', 2)
    guards = addr('world_guard_state')
    assert slot == guards + 2 * (room - 1), (room, slot)
    other = guards + 2 * ((21 if room == 3 else 3) - 1)
    before = session.read(other, 2)
    session.request(42, addr=slot, data=[x + (gap if facing == 4 else -gap), hp])
    put('world_guard_dir', 5 - facing)
    put('world_guard_action', 1 if kid else 3)
    put('world_guard_frame', 0)
    put('world_guard_wait', 0)
    put('world_sword', int(armed))
    put('world_kid_combat', int(armed))
    put('world_kid_frame', 0)
    key = 160 if kid else (37 if facing == 4 else 39)
    action = 'world_kid_combat' if kid else 'world_guard_action'
    phase = 'world_kid_frame' if kid else 'world_guard_frame'
    trace = {}
    changes = []
    previous = None
    for frame in range(90):
        if mode in ('kid', 'retreat') and frame in (0, 6):
            session.request(47, scancode=key, action=int(frame == 0))
        guard, life = session.read(slot, 2)
        if not kid:
            assert life == hp, (room, frame, life)
        distance = abs((get('placement_dx') + 159) % 256 - guard)
        health = life if kid else get('world_life')
        if get(action) == 3:
            index = get(phase)
            trace[index] = (frame, distance, health)
        elif trace:
            break
        width, _, pixels = session.frame()
        top = row * 70
        band = pixels[width * top * 4:width * (top + 70) * 4]
        if previous != band:
            changes.append(frame)
            previous = band
        session.run_frames(1)
    print(room, facing, mode, gap, trace, 'visible', changes, flush=True)
    assert session.read(other, 2) == before
    assert {3, 4, 5, 6, 7} <= trace.keys(), trace
    contact = gap + (9 if mode == 'retreat' else 0)
    assert trace[4][1] == contact, trace
    # Round center separation to the nearest Apple unit (14 units per cell).
    d = (contact * 14 + 12) // 24
    hit = (12 if armed else 8) <= d <= 28
    remaining = (hp - 1 if armed else 0) if hit else hp
    assert all(value == (hp if i < 4 else remaining)
               for i, (_, _, value) in trace.items()), trace
    assert health == remaining, trace


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            for facing in (4, 1):
                for mode in ('kid', 'guard', 'unarmed'):
                    low = 13 if mode == 'unarmed' else 20
                    for gap in (low - 1, low, 48, 49):
                        strike(session, symbols.address, text, facing, gap, mode)
                        if mode == 'unarmed':
                            strike(session, symbols.address, text, facing, gap, mode, room=21)
                strike(session, symbols.address, text, facing, 40, 'retreat')
                strike(session, symbols.address, text, facing, 28, 'kid', hp=1)


if __name__ == '__main__':
    main()
