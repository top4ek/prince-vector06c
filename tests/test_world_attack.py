"""One strike per Shift edge in the playable room 3 duel (CBT05)."""
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, start

SHIFT = 160
READY, ATTACK, HURT = 1, 3, 5


def duel(session, symbols, text, edges):
    addr = symbols.address
    start(session, symbols, text, 1, 0, 0)
    # Do not let the guard start a lethal unarmed strike during room loading.
    restart_at(session.request, session.run_frames, text, addr('walk_room_3'), 1, 100, 4)
    session.request(42, addr=addr('placement_dx'), data=[(146 - 159) % 256])
    session.request(42, addr=addr('world_sword'), data=[1])
    session.request(42, addr=addr('world_kid_combat'), data=[READY])
    action = addr('world_kid_combat')
    state = addr('world_state')
    x = addr('placement_dx')
    anchor = session.read(x, 1)
    previous = READY
    entries = []
    for frame in range(100):
        if frame in edges:
            session.request(47, scancode=SHIFT, action=edges[frame])
        current = session.read(action, 1)[0]
        if current == ATTACK and previous != ATTACK:
            entries.append(frame)
        # The guard can interrupt the second swing with a legitimate hit.
        if current == HURT and len(entries) == 2:
            break
        assert current in (READY, ATTACK), (frame, current)
        assert session.read(state, 1)[0] == 0 and session.read(x, 1) == anchor, frame
        if frame in (69, 77):
            assert current == READY, (frame, current)
        previous = current
        session.run_frames(1)
    return entries


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        # Hold past recovery, then leave a complete update released before retrying.
        for release in (9, 69):
            with boot(disk) as session:
                entries = duel(session, symbols, text, {6: 1, release: 0, 77: 1, 80: 0})
                assert len(entries) == 2 and 6 < entries[0] < 69 and entries[1] > 77, entries
                print('Shift released at', release, 'strike entries', entries)


if __name__ == '__main__':
    main()
