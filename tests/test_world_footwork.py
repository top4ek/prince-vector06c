"""CBT10: mirrored combat steps in rooms 1, 3 and 14."""
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, start


def step(session, addr, text, room, x, sign, forward, gap, allowed):
    def get(name):
        return session.read(addr(name), 1)[0]

    def put(name, value):
        session.request(42, addr=addr(name), data=[value])

    facing = 4 if sign == 1 else 1
    key = 39 if (sign == 1) == forward else 37
    target = x + sign * (10 if forward else -9) if allowed else x
    row = 1 if room == 3 else 0
    # Load outside striking range before placing the two fighters.
    restart_at(session.request, session.run_frames, text, addr(f'walk_room_{room}'), row, 100, facing)
    session.run_frames(30)  # finish the initial room draw before staging the duel
    assert int.from_bytes(session.read(addr('walk_room'), 2), 'little') == addr(f'walk_room_{room}')
    slot = int.from_bytes(session.read(addr('world_guard_slot'), 2), 'little')
    # Use the native duel for spacing. At a platform boundary stage a
    # windup so the AI cannot disengage across the wall or gap.
    session.request(42, addr=slot, data=[x + sign * gap, 3])
    put('placement_dx', (x - 159) % 256)
    put('walk_direction', facing)
    put('world_guard_dir', 5 - facing)
    put('world_guard_row', row)
    put('world_guard_action', 1 if room == 3 else 3)
    put('world_guard_wait', 0)
    put('world_guard_frame', 0)
    put('world_sword', 1)
    put('world_kid_combat', 1)
    put('world_kid_frame', 0)
    trace = []
    changes = []
    previous = None
    # Start on a fresh tick, not halfway through consuming an input edge.
    clock = 'world_guard_wait' if room == 3 else 'world_guard_frame'
    for _ in range(10):
        session.run_frames(1)
        if get(clock) == 1:
            break
    assert get(clock) == 1
    sampled = False
    for frame in range(32):
        if frame in (0, 8):
            session.request(47, scancode=key, action=int(frame == 0))
        sampled |= bool(get('walk_held') & (1 if key == 37 else 4))
        state = (get('world_kid_combat'), get('world_kid_frame'),
                 (get('placement_dx') + 159) % 256, get('walk_direction'))
        if not trace or state != trace[-1][1]:
            trace.append((frame, state))
        width, _, pixels = session.frame()
        band = pixels[width * row * 70 * 4:width * (row * 70 + 85) * 4]
        if band != previous:
            changes.append(frame)
            previous = band
        if frame >= 8 and (state[2] == target if allowed else get(clock) >= 3):
            break
        session.run_frames(1)
    assert sampled, 'arrow was not scanned'
    print(room, x, sign, key, gap, trace, 'visible', changes, flush=True)
    assert all(s[3] == facing and s[2] in (x, target) for _, s in trace)
    assert state[2] == target and state[0] == 1
    if allowed:
        action, last = (7, 2) if forward else (8, 1)
        phases = [s[1] for _, s in trace if s[0] == action]
        assert all(s[2] == x for _, s in trace[:-1]), trace
        assert phases == list(range(last + 1)), trace
        first, final = trace[1][0], trace[-2][0]
        assert any(first <= change <= final for change in changes), changes
    else:
        assert get(clock) >= 3, trace
        assert all(s[0] == 1 for _, s in trace), trace


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            for sign in (-1, 1):
                for forward in (True, False):
                    for gap in (18, 19, 60):
                        step(session, symbols.address, text, 3, 140, sign, forward,
                             gap, not forward or gap >= 19)
                    # Room 1: lip on the left, wall on the right. Room 14
                    # reverses them. Feet are anchor +6 left, -8 right.
                    left = (sign == -1) == forward
                    for room, end in ((1, 200), (14, 186)):
                        foot = 92 if left else end - 1
                        x = foot + (8 if sign == 1 else -6)
                        step(session, symbols.address, text, room, x, sign, forward, 40, False)


if __name__ == '__main__':
    main()
