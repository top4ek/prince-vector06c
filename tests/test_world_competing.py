"""CBT12: resolve competing extensions on either side of a tie, not by retrace."""
import hashlib
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, observer, start

READY, ATTACK, BLOCK, HURT, DEAD = 1, 3, 4, 5, 6
CTRL = 162


def exchange(session, symbols, text, facing, moving, lead, life=3, parry=False):
    addr = symbols.address
    restart_at(session.request, session.run_frames, text, addr('walk_room_5'), 0, 50, 4)
    # No native guard shares a gate. Keep both actors on its left, on solid floor.
    session.request(110)  # discard entry events before the fight
    phase_delta = lead or 0
    x, guard = (78, 106) if facing == 4 else (106, 78)
    slot = int.from_bytes(session.read(addr('world_guard_slot'), 2), 'little')
    session.request(42, addr=slot, data=[guard, life])
    session.request(42, addr=addr('placement_dx'), data=[(x - 159) % 256])
    session.request(42, addr=addr('walk_direction'), data=[facing])
    session.request(42, addr=addr('world_gate_state'), data=[0 if moving else 15, 10])
    for key, value in dict(guard_dir=5-facing, guard_row=0, guard_action=ATTACK,
                           guard_frame=max(-phase_delta, 0), sword=1, life=life,
                           kid_combat=READY if lead is None else ATTACK,
                           kid_frame=max(phase_delta, 0), gate_hold=0).items():
        session.request(42, addr=addr('world_' + key), data=[value])

    fields = [addr('world_' + name) for name in
              ('kid_combat', 'kid_frame', 'guard_action', 'guard_frame', 'life', 'gate_state')]
    pictures, changes, trace = [], [], []
    edge = None
    for frame in range(42):
        kid, k, enemy, g, hp, lift = (session.read(a, 1)[0] for a in fields)
        state = kid, k, enemy, g, hp, session.read(slot + 1, 1)[0], lift
        if not trace or state != trace[-1][1]:
            trace.append((frame, state))
        assert not any('show_walk_room' in o['text'] or 'world_stage_room' in o['text']
                       for o in session.request(110).get('overlays', [])), trace
        width, _, pixels = session.frame()
        digest = hashlib.sha256(memoryview(pixels)[:width * 68 * 4]).digest()
        if pictures and pictures[-1] != digest:
            changes.append(frame)
        pictures.append(digest)
        # Allow the preceding pose to finish consuming its input latch.
        if parry and edge is None and g == 2 and frame == trace[-1][0] + 3:
            edge = frame
            session.request(47, scancode=CTRL, action=1)
        if edge is not None and frame == edge + 3:
            session.request(47, scancode=CTRL, action=0)
        session.run_frames(1)

    states = [s for _, s in trace]
    lifts = {s[-1] for s in states}
    assert lifts == ({0, 3, 6, 9, 12, 15} if moving else {15}), trace
    if parry:
        assert any(s[0] == s[2] == BLOCK for s in states), trace
        assert all(s[4:6] == (life, life) for s in states), trace
    else:
        player_wins = lead is not None and lead >= 0
        winner, loser = (0, 2) if player_wins else (2, 0)
        expected = (life, life - 1) if player_wins else (life - 1, life)
        hit = next(i for i, s in enumerate(states) if s[4:6] != (life, life))
        assert states[hit][winner:winner+2] == (ATTACK, 4), trace
        assert states[hit][loser] == (DEAD if life == 1 else HURT), trace
        if lead is not None:
            assert states[hit-1][:4] == (ATTACK, 3 + min(lead, 0), ATTACK, 3 - max(lead, 0)), trace
        assert all(s[4:6] == expected and s[loser] != ATTACK for s in states[hit:]), trace
    print(facing, moving, lead, life, parry, 'worst', max(b-a for a, b in zip(changes, changes[1:])), trace)
    return pictures, edge


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        script = Path(temp) / 'world.lua'
        script.write_text(observer(symbols))

        def run(facing, moving, lead, life=3, parry=False):
            with boot(disk) as session:
                start(session, symbols, text, 1, 0, 0)
                session.request(51, data=True)
                session.request(84, name='world', path=str(script), active=True)
                return exchange(session, symbols, text, facing, moving, lead, life, parry)

        for facing in (4, 1):
            for moving in (False, True):
                neutral, _ = run(facing, moving, None)
                defended, edge = run(facing, moving, None, parry=True)
                first = next(i for i, pair in enumerate(zip(neutral, defended)) if pair[0] != pair[1])
                assert first > edge, (edge, first)
                print(facing, moving, 'Ctrl latency', first - edge)
                for life in (3, 1):
                    for lead in (-1, 0, 1):
                        run(facing, moving, lead, life)


if __name__ == '__main__':
    main()
