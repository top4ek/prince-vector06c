"""CBT08: program 0 cannot parry or restrike. Use the player as positive control."""
import hashlib
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, observer, start

READY, ATTACK, BLOCK, HURT = 1, 3, 4, 5
CTRL, SHIFT = 162, 160


def exchange(session, symbols, text, script, facing, defend, counter):
    addr = symbols.address
    start(session, symbols, text, 1, 0, 0)
    x = 170 if facing == 4 else 190
    restart_at(session.request, session.run_frames, text, addr('walk_room_3'), 1, x, facing)
    slot = int.from_bytes(session.read(addr('world_guard_slot'), 2), 'little')
    session.request(42, addr=slot, data=[x + (28 if facing == 4 else -28), 3])
    for name, value in dict(guard_dir=5 - facing, guard_action=ATTACK, guard_frame=2,
                            guard_wait=0, sword=1, kid_combat=READY, kid_frame=0).items():
        session.request(42, addr=addr('world_' + name), data=[value])
    session.request(51, data=True)
    session.request(84, name='world', path=str(script), active=True)
    fields = [addr('world_' + key) for key in ('kid_combat', 'guard_action', 'guard_frame', 'life')]
    pictures, trace, changes = [], [], []
    shift = None
    for frame in range(64):
        kid, guard, phase, hp = (session.read(a, 1)[0] for a in fields)
        state = kid, guard, phase, hp, session.read(slot + 1, 1)[0]
        if not trace or state != trace[-1][1]:
            trace.append((frame, state))
        assert guard != BLOCK, trace
        assert not any('show_walk_room' in o['text'] or 'world_stage_room' in o['text']
                       for o in session.request(110).get('overlays', [])), trace
        width, _, pixels = session.frame()
        digest = hashlib.sha256(memoryview(pixels)[width*70*4:width*140*4]).digest()
        if pictures and digest != pictures[-1]:
            changes.append(frame)
        pictures.append(digest)
        if defend and frame in (0, 6):
            session.request(47, scancode=CTRL, action=int(frame == 0))
        if counter and shift is None and kid == READY and phase >= 4 and guard == ATTACK:
            shift = frame
            session.request(47, scancode=SHIFT, action=1)
        if shift is not None and frame == shift + 6:
            session.request(47, scancode=SHIFT, action=0)
        session.run_frames(1)
    states = [s for _, s in trace]
    assert any(g == ATTACK and p == 4 and k == (BLOCK if defend else HURT)
               for k, g, p, _, _ in states), trace
    if defend:
        assert all(h == 3 for _, _, _, h, _ in states), trace
    else:
        assert hp == 2, trace
    assert any(k == ATTACK for k, *_ in states) == counter, trace
    guard_hp = [s[-1] for s in states]
    assert guard_hp == sorted(guard_hp, reverse=True), trace
    assert set(guard_hp) == ({3, 2} if counter else {3}), trace
    if counter:
        hit = next(i for i, s in enumerate(states) if s[-1] == 2)
        assert states[hit][:2] == (ATTACK, HURT), trace
        assert states[hit - 1][:2] == (ATTACK, READY), trace
        assert all(g != ATTACK for _, g, *_ in states[hit:]), trace
    print(facing, defend, counter, 'worst', max(b-a for a, b in zip(changes, changes[1:])), trace)
    return pictures, shift


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        script = Path(temp) / 'world.lua'
        script.write_text(observer(symbols))
        for facing in (4, 1):
            previous = None
            for defend, counter in ((False, False), (True, False), (True, True)):
                with boot(disk) as session:
                    pictures, shift = exchange(session, symbols, text, script, facing, defend, counter)
                if previous:
                    edge = shift if counter else 0
                    first = next(i for i, pair in enumerate(zip(previous, pictures)) if pair[0] != pair[1])
                    assert first > edge, (first, edge)
                    print('Shift' if counter else 'Ctrl', 'visible latency', first - edge)
                previous = pictures


if __name__ == '__main__':
    main()
