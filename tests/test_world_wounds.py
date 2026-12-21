"""CBT11: interrupt an extension and recover on the loaded room's floor."""
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, observer, start

READY, ATTACK, HURT = 1, 3, 5


def wound(session, symbols, text, room, side, prince, edge):
    addr = symbols.address
    facing = 4 if side == -1 else 1
    direction = facing if prince else 5 - facing
    # Inclusive support spans. Room 1 has a left lip and right wall;
    # room 14 has a left wall and right lip.
    end = 200 if room == 1 else 186
    foot = (91 if side < 0 else end) if edge else 138
    victim = foot + (8 if facing == 4 else -6)
    attacker = victim - side * 28
    x, guard = (victim, attacker) if prince else (attacker, victim)
    restart_at(session.request, session.run_frames, text, addr(f'walk_room_{room}'), 0, 100, direction)
    session.run_frames(30)
    session.request(110)
    slot = int.from_bytes(session.read(addr('world_guard_slot'), 2), 'little')
    session.request(42, addr=slot, data=[guard, 3])
    for key, value in dict(placement_dx=(x - 159) % 256, walk_direction=direction,
                           world_guard_dir=5-direction, world_guard_row=0, world_life=3,
                           world_guard_action=ATTACK, world_guard_frame=int(prince),
                           world_sword=1, world_kid_combat=ATTACK, world_kid_frame=int(not prince)).items():
        session.request(42, addr=addr(key), data=[value])
    fields = [addr(name) for name in ('world_kid_combat', 'world_kid_frame', 'world_guard_action',
                                      'world_guard_frame', 'world_life', 'placement_dx', 'world_row')]
    trace, changes = [], []
    previous = None
    for frame in range(65):
        if frame in (0, 6):
            session.request(47, scancode=160, action=int(frame == 0))
        kid, k, enemy, g, hp, dx, row = (session.read(a, 1)[0] for a in fields)
        gx, ghp = session.read(slot, 2)
        state = (kid, k, enemy, g, hp, ghp, (dx+159) % 256, gx, row)
        if not trace or trace[-1][1] != state:
            trace.append((frame, state))
        assert not any('show_walk_room' in o['text'] or 'world_stage_room' in o['text']
                       for o in session.request(110).get('overlays', [])), trace
        width, _, pixels = session.frame()
        band = pixels[:width * 68 * 4]
        if band != previous:
            changes.append(frame)
            previous = band
        if min(hp, ghp) == 2 and kid == enemy == READY:
            break
        session.run_frames(1)
    # Let the ready pose finish drawing, then measure the next Shift edge.
    session.run_frames(3)
    ready = session.frame()[2][:width * 68 * 4]
    session.request(47, scancode=160, action=1)
    try:
        for latency in range(1, 13):
            session.run_frames(1)
            if session.read(fields[0], 1)[0] == ATTACK and session.frame()[2][:width * 68 * 4] != ready:
                break
        else:
            raise AssertionError(('no visible attack after recovery', trace))
    finally:
        session.request(47, scancode=160, action=0)
    worst = max(b-a for a, b in zip(changes[1:], changes[2:]))
    print(room, side, prince, edge, 'worst', worst, 'Shift', latency, changes, trace, flush=True)
    loser, winner = (0, 2) if prince else (2, 0)
    states = [s for _, s in trace]
    hit = next(i for i, s in enumerate(states) if min(s[4:6]) == 2)
    assert states[hit-1][loser:loser+2] == (ATTACK, 2), trace
    assert states[hit][winner:winner+2] == (ATTACK, 4), trace
    assert all(s[4:6] == ((2, 3) if prince else (3, 2)) and s[8] == 0 for s in states[hit:]), trace
    hurt = [s for s in states if s[loser] == HURT]
    assert [s[loser+1] for s in hurt] == list(range(5)), trace
    assert kid == enemy == READY, trace
    for s, delta in zip(hurt + [state], (0, 2, 3, 17, 17, 17), strict=True):
        expected = victim if edge else victim + side * delta
        assert s[6:8] == ((expected, attacker) if prince else (attacker, expected)), trace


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
            for room, edge in ((1, False), (1, True), (14, True)):
                for side in (-1, 1):
                    for prince in (True, False):
                        wound(session, symbols, text, room, side, prince, edge)


if __name__ == '__main__':
    main()
