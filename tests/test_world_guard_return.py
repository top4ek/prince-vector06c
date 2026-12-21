"""CBT14: leave a staged post-duel room, return through its link and restart."""
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, observer, start


def visit(session, symbols, text, hp):
    addr = symbols.address

    def word(name):
        return int.from_bytes(session.read(addr(name), 2), 'little')

    def guard(room):
        return session.read(addr('world_guard_state') + 2 * (room - 1), 2)

    # Stage only the departure. The two real encounters have distinct anchors.
    restart_at(session.request, session.run_frames, text, addr('walk_room_3'), 1, 24, 1)
    session.run_frames(30)
    slot = word('world_guard_slot')
    initial = guard(3), guard(21)
    assert initial == (bytes([188, 3]), bytes([164, 3]))
    outcome = bytes([155, hp])
    session.request(42, addr=slot, data=list(outcome))
    if not hp:
        session.request(42, addr=addr('world_guard_action'), data=[6, 5])
    session.run_frames(24)
    session.request(110)

    def cross(key, destination, hold, settle):
        previous = session.frame()[2]
        changes = []
        loads = []
        session.request(47, scancode=key, action=1)
        try:
            for frame in range(1, hold + settle + 1):
                if frame == hold + 1:
                    session.request(47, scancode=key, action=0)
                session.request(8)
                for event in session.request(110).get('overlays', []):
                    if 'world_stage_room' in event['text']:
                        loads.append(frame)
                if not loads:
                    pixels = session.frame()[2]
                    if pixels != previous:
                        changes.append(frame)
                    previous = pixels
                assert guard(3) == outcome and guard(21) == initial[1], (frame, guard(3), guard(21))
        finally:
            session.request(47, scancode=key, action=0)
        assert word('walk_room') == addr(f'walk_room_{destination}'), (destination, changes)
        assert len(loads) == 1, (loads, changes, session.request(110))
        assert session.read(addr('world_life'), 1)[0] == 3
        worst = max(b - a for a, b in zip(changes, changes[1:]))
        print(hp, 'HP, to', destination, 'visible latency', changes[0], 'worst', worst, 'load', loads)

    cross(37, 2, 65, 65)
    assert word('world_guard_slot') != slot and word('world_guard_action') == 0
    cross(39, 3, 90, 90)
    assert word('world_guard_slot') == slot
    assert session.read(addr('world_guard_action'), 2) == (bytes([1, 0]) if hp else bytes([6, 5]))

    for key in (162, 40):
        session.request(47, scancode=key, action=1)
    session.run_frames(20)
    for key in (40, 162):
        session.request(47, scancode=key, action=0)
    session.run_frames(70)
    assert word('walk_room') == addr('walk_room_1')
    assert (guard(3), guard(21)) == initial


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        script = Path(temp) / 'world.lua'
        script.write_text(observer(symbols))
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            session.request(51, data=True)
            session.request(84, name='world', path=str(script), active=True)
            for hp in (2, 0):
                visit(session, symbols, text, hp)


if __name__ == '__main__':
    main()
