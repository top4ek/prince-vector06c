"""CBT09: AUTO.S EnGarde, InRange and GenFight in both LEVEL1 guard rooms."""
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import level1, replay
from tools.profile_world import boot, start

READY, ATTACK, ADVANCE, RETREAT = 1, 3, 7, 8


def decisions(session, addr, text, room, row, sign):
    def get(name):
        return session.read(addr('world_' + name), 1)[0]

    x = 140
    facing = 4 if sign > 0 else 1
    restart_at(session.request, session.run_frames, text, addr(f'walk_room_{room}'), row, 76, facing)
    session.run_frames(30)
    session.request(42, addr=addr('placement_dx'), data=[(x - 159) % 256])
    assert int.from_bytes(session.read(addr('walk_room'), 2), 'little') == addr(f'walk_room_{room}')
    slot = int.from_bytes(session.read(addr('world_guard_slot'), 2), 'little')
    # Stage only the initial state of each decision. Rolls straddle strikeprob[0]
    # and advprob[0]; a back turned at close quarters selects DoRetreat.
    for gap, roll, armed, turned, expected in (
        (19, 255, True, False, ADVANCE), (12, 255, False, True, RETREAT),
        (13, 255, False, False, ATTACK),
        (20, 74, True, False, ATTACK), (40, 75, True, False, READY),
        (48, 74, True, False, ATTACK), (48, 255, False, False, ATTACK),
        (49, 254, True, False, ADVANCE), (59, 255, True, False, READY),
        (60, 255, True, False, ADVANCE), (86, 74, True, False, READY),
    ):
        guard = x + sign * gap
        session.request(42, addr=slot, data=[guard, 3])
        session.request(42, addr=addr('walk_direction'), data=[5-facing if turned else facing])
        seed = (roll - 1) * pow(5, -1, 256) % 256
        for name, value in dict(guard_action=READY, guard_frame=0, guard_wait=3,
                                guard_seed=seed, kid_combat=int(armed), sword=int(armed),
                                kid_frame=0, life=3).items():
            session.request(42, addr=addr('world_' + name), data=[value])
        for frame in range(12):
            session.run_frames(1)
            if get('guard_wait') == 0:
                break
        action = get('guard_action')
        trace = room, gap, roll, armed, turned, frame, action
        print(trace, flush=True)
        assert action == expected, trace
        assert get('guard_wait') == (3 if gap == 86 else 0), trace
        assert get('guard_seed') == (roll if armed and 20 <= gap < 60 else seed), trace
        if action in (ADVANCE, RETREAT):
            for _ in range(30):
                session.run_frames(1)
                if get('guard_action') == READY:
                    break
            assert get('guard_action') == READY, trace
            assert session.read(slot, 1)[0] == guard + sign * (-10 if action == ADVANCE else 9), trace


def main():
    guards = {i: room.guard for i, room in level1.load().rooms.items() if room.guard}
    assert {i: g.prog for i, g in guards.items()} == {3: 0, 21: 0}
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            for room, guard in guards.items():
                for sign in (-1, 1):
                    decisions(session, symbols.address, text, room, guard.block // 10, sign)


if __name__ == '__main__':
    main()
