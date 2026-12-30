"""CBT15: lose the last HP mid-strike, hold Shift and restart from death."""
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, start

SHIFT, CTRL, DOWN, LEFT, RIGHT = 160, 162, 40, 37, 39
READY, ATTACK, DEAD = 1, 3, 6


def defeat(session, symbols, text, room, facing):
    addr = symbols.address

    def read(name, size=1):
        return session.read(addr(name), size)

    def snapshot():
        # Persistent room data ends before the per-draw patch cache.
        return {name: read(name, size) for name, size in (
            ('walk_room', 2), ('world_row', 1), ('placement_dx', 1),
            ('walk_direction', 1), ('world_state', 1), ('world_exit_open', 1),
            ('world_guard_action', 4), ('world_sword', 5),
            ('world_guard_state', addr('world_patch_shown') - addr('world_guard_state')),
        )}

    def key(code, pressed):
        session.request(47, scancode=code, action=int(pressed))

    cold = snapshot()
    assert cold['world_sword'] == bytes([0, 3, 0, 0, 0])
    cold_display = session.frame()[2]
    row, guard_x = {3: (1, 188), 21: (0, 164)}[room]
    move = RIGHT if facing == 4 else LEFT
    kid_x = guard_x + (-29 if facing == 4 else 29)
    target = addr(f'walk_room_{room}')
    restart_at(session.request, session.run_frames, text, target, row, kid_x, facing)
    session.run_frames(30)
    # The guard starts one pose ahead. Dirty a flask and a guard slot so
    # preserving the previous session cannot pass the cold-entry comparison.
    guard = int.from_bytes(read('world_guard_slot', 2), 'little')
    assert int.from_bytes(read('walk_room', 2), 'little') == target
    assert guard == addr('world_guard_state') + 2 * (room - 1)
    session.request(42, addr=guard, data=[guard_x, 2])
    guards = read('world_guard_state', 21 * 2)
    dx = (kid_x - 159) % 256
    for name, value in dict(placement_dx=dx, world_sword=1, world_life=1,
                            walk_direction=facing, world_guard_dir=5 - facing,
                            world_kid_combat=READY, world_guard_action=ATTACK,
                            world_guard_frame=0, world_flask_state=1).items():
        session.request(42, addr=addr(name), data=[value])

    session.request(110)
    previous = session.frame()[2]
    changes, phases, events = [], [], set()
    struck = False
    key(SHIFT, True)
    for frame in range(1, 81):
        if frame == 30:
            key(move, True)
        session.request(8)
        events.update(o['text'].split()[0] for o in session.request(110).get('overlays', []))
        hp, action, phase = read('world_life', 3)
        if hp:
            # Retraces before the first combat tick still show the staged pose.
            expected = ATTACK if 'combat' in events else READY
            assert not phases and hp == 1 and action == expected, (frame, hp, action, events)
            if action == ATTACK:
                assert frame <= 8 or struck, ('late Shift response', frame)
                struck = True
        else:
            assert action == DEAD and read('placement_dx')[0] == dx, (frame, action)
            if not phases or phase != phases[-1]:
                phases.append(phase)
        assert read('world_guard_state', len(guards)) == guards, frame
        pixels = session.frame()[2]
        if pixels != previous:
            changes.append(frame)
            previous = pixels
    assert struck and phases == list(range(6)), phases
    assert read('world_guard_action', 2) == bytes([READY, 0])
    assert events == {'combat'}, events
    worst = max(b - a for a, b in zip(changes, changes[1:]))
    print('Shift response', changes[0], 'worst interval', worst, 'display changes', changes)
    assert changes[0] <= 8 and worst <= 7

    key(move, False)
    key(CTRL, True)
    key(DOWN, True)
    session.run_frames(20)
    for code in (DOWN, CTRL, SHIFT):
        key(code, False)
    # As at cold boot, let the opening gate and raised spikes settle.
    session.run_frames(200)
    after = snapshot()
    assert after == cold, [name for name in cold if after[name] != cold[name]]
    assert session.frame()[2] == cold_display, 'restart display differs from cold entry'
    print('Death phases', phases, 'Ctrl+Down restored cold entry')


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        script = Path(temp) / 'reads.lua'
        script.write_text(f'''
local pc = GetPC()
if pc == {symbols.address('fdd_read')} then DrawText(1, 'read ' .. GetCC(), 0, 0)
elseif pc == {symbols.address('world_combat_tick')} then DrawText(2, 'combat ' .. GetCC(), 0, 0) end
''')
        for room in (3, 21):
            for facing in (4, 1):
                print('Room', room, 'facing', facing, flush=True)
                with boot(disk) as session:
                    start(session, symbols, text, 1, 0, 0)
                    session.request(51, data=True)
                    session.request(84, name='reads', path=str(script), active=True)
                    defeat(session, symbols, text, room, facing)


if __name__ == '__main__':
    main()
