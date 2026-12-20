"""Staged guard in the real room 5 overlay; no native guard shares a gate."""
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, start


def check(session, addr, text, mirror, lift, mode, *, floor=False, partition=False):
    def get(name, size=1):
        return int.from_bytes(session.read(addr(name), size), 'little')

    def put(name, value):
        session.request(42, addr=addr(name), data=[value])

    x, guard, direction, key = (170, 142, 1, 37) if mirror else (142, 170, 4, 39)
    if floor or partition:
        x, guard = (106, 78) if mirror else (78, 106)
    restart_at(session.request, session.run_frames, text, addr('walk_room_5'), 0, 50, 4)
    slot = get('world_guard_slot', 2)
    session.request(42, addr=slot, data=[guard, 3])
    put('placement_dx', (x - 159) % 256)
    put('walk_direction', direction)
    put('world_guard_dir', 5 - direction)
    put('world_guard_row', 2 if mode == 'other' else 0)
    put('world_guard_action', 3 if mode == 'guard' else 1)
    put('world_guard_frame', 0)
    put('world_sword', int(mode in ('draw', 'kid')))
    put('world_kid_combat', 3 if mode == 'kid' else 0)
    put('world_kid_frame', 0)
    put('world_gate_hold', 1)
    put('world_gate_state', lift)
    changes = []
    previous = None
    attacks = set()
    drawn = False
    blocked = partition or lift < 12 or mode == 'other'
    for frame in range(65):
        if mode == 'walk' and frame in (8, 18):
            session.request(47, scancode=key, action=int(frame == 8))
        action = get('world_guard_action')
        kid = get('world_kid_combat')
        drawn |= kid == 2
        if mode in ('guard', 'kid'):
            phase = get('world_' + mode + '_frame')
            if (action if mode == 'guard' else kid) == 3:
                attacks.add(phase)
                if phase == 2 and lift == 12:
                    put('world_gate_state', 11)
                    blocked = True
        hp = get('world_life'), session.read(slot + 1, 1)[0]
        if blocked:
            assert hp == (3, 3), (mirror, lift, mode, frame, hp)
            if mode not in ('kid', 'guard'):
                assert action == 1 and not drawn, (mirror, lift, mode, frame, action, kid)
                assert session.read(slot, 1)[0] == guard, 'pursuit through barrier'
        width, _, pixels = session.frame()
        band = pixels[:width * 68 * 4]
        if previous != band:
            changes.append(frame)
            previous = band
        if mode in ('guard', 'kid') and 4 in attacks:
            break
        session.run_frames(1)
    if mode in ('guard', 'kid'):
        assert {2, 4} <= attacks, attacks
        if not blocked:
            assert hp == ((3, 2) if mode == 'kid' else (0, 3)), (mode, hp)
    elif not blocked:
        assert drawn if mode == 'draw' else hp[0] == 0, (mode, hp, drawn)
    assert get('walk_room', 2) == addr('walk_room_5')
    print(mirror, lift, mode, hp, 'visible retraces', changes)


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            for mirror in (False, True):
                for mode in ('idle', 'walk', 'draw', 'guard', 'kid'):
                    check(session, symbols.address, text, mirror, 15, mode, floor=True)
                # Stage a single wall in room 5, story 0, column 3.
                row = symbols.address('world_sight_rows') + 4 * 3
                walls = symbols.address('world_sight_walls')
                original = session.read(row, 1)[0]
                saved = session.read(walls + 1, 2)
                session.request(42, addr=row, data=[1])
                session.request(42, addr=walls + 1, data=[92, 0])
                for mode in ('idle', 'walk', 'draw', 'guard', 'kid'):
                    check(session, symbols.address, text, mirror, 15, mode, partition=True)
                session.request(42, addr=row, data=[original])
                session.request(42, addr=walls + 1, data=list(saved))
                for lift, mode in ((0, 'walk'), (15, 'walk'), (11, 'draw'), (12, 'draw'),
                                   (15, 'other'), (12, 'guard'), (15, 'guard'),
                                   (12, 'kid'), (15, 'kid')):
                    check(session, symbols.address, text, mirror, lift, mode)

            # Trace instruction dispatch separately from the timing samples.
            script = Path(temp) / 'combat.lua'
            script.write_text(f'''
local pc = GetPC()
if pc == {symbols.address('world_combat_tick')} then
    active = true
    DrawText(1, 'combat', 0, 0)
elseif active and pc == {symbols.address('fdd_read')} then
    DrawText(2, 'read', 0, 0)
end
''')
            session.request(51, data=True)
            session.request(84, name='combat', path=str(script), active=True)
            events = set()
            for _ in range(32):
                session.request(8)
                events.update(event['text'] for event in session.request(110).get('overlays', []))
            assert events == {'combat'}, events


if __name__ == '__main__':
    main()
