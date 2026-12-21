"""CBT07/08: player parry window and program 0 defense in room 3."""
import hashlib
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, observer, start

READY, ATTACK, BLOCK, HURT = 1, 3, 4, 5
CTRL, SHIFT = 162, 160


def exchange(session, symbols, text, script, facing, press, counter=False):
    addr = symbols.address
    start(session, symbols, text, 1, 0, 0)
    x = 170 if facing == 4 else 190
    restart_at(session.request, session.run_frames, text, addr('walk_room_3'), 1, x, facing)
    slot = int.from_bytes(session.read(addr('world_guard_slot'), 2), 'little')
    session.request(42, addr=slot, data=[x + (28 if facing == 4 else -28), 3])
    for name, value in dict(guard_dir=5 - facing, guard_action=ATTACK, guard_frame=0,
                            guard_wait=0, sword=1, kid_combat=READY, kid_frame=0).items():
        session.request(42, addr=addr('world_' + name), data=[value])
    session.request(51, data=True)
    session.request(84, name='world', path=str(script), active=True)
    fields = [addr('world_' + key) for key in ('kid_combat', 'guard_action', 'guard_frame', 'life')]
    pictures, trace, changes = [], [], []
    shift = edge = None
    for frame in range(64):
        kid, guard, phase, hp = (session.read(a, 1)[0] for a in fields)
        state = kid, guard, phase, hp, session.read(slot + 1, 1)[0]
        if not trace or state != trace[-1][1]:
            trace.append((frame, state))
        assert not any('show_walk_room' in o['text'] or 'world_stage_room' in o['text']
                       for o in session.request(110).get('overlays', [])), trace
        width, _, pixels = session.frame()
        digest = hashlib.sha256(memoryview(pixels)[width*70*4:width*140*4]).digest()
        if pictures and digest != pictures[-1]:
            changes.append(frame)
        pictures.append(digest)
        if edge is None and guard == ATTACK and phase == press:
            edge = frame
            session.request(47, scancode=CTRL, action=1)
        if edge is not None and frame == edge + (32 if press == 0 else 3):
            session.request(47, scancode=CTRL, action=0)
        if counter and shift is None and guard == BLOCK:
            shift = frame
            session.request(47, scancode=SHIFT, action=1)
        if shift is not None and frame == shift + 6:
            session.request(47, scancode=SHIFT, action=0)
        session.run_frames(1)
    states = [s for _, s in trace]
    defend = press in (1, 2, 3)
    assert (edge is None) == (press is None), trace
    recoil = [p for _, g, p, *_ in states if g == BLOCK]
    assert recoil == ([0, 1, 2, 3] if defend else []), trace
    if press == 0:
        assert all(k != BLOCK for k, *_ in states), trace
    if defend:
        contact = next(i for i, s in enumerate(states) if s[1] == BLOCK)
        assert states[contact][0] == BLOCK, trace
        assert states[contact - 1][2] == (2 if press == 1 else 3), trace
        assert states[contact + 1][0] == (BLOCK if counter else 8), trace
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
        assert states[hit - 1][:2] == (ATTACK, BLOCK), trace
        assert all(g != ATTACK for _, g, *_ in states[hit:]), trace
    print(facing, press, counter, 'worst', max(b-a for a, b in zip(changes, changes[1:])), trace)
    return pictures, shift if counter else edge


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        script = Path(temp) / 'world.lua'
        script.write_text(observer(symbols))
        for facing in (4, 1):
            for press, counter in ((None, False), (0, False), (4, False), (1, False),
                                   (3, False), (2, False), (2, True)):
                with boot(disk) as session:
                    pictures, edge = exchange(session, symbols, text, script, facing, press, counter)
                if press is None:
                    neutral = pictures
                elif press in (0, 4):
                    assert pictures == neutral, (facing, press)
                else:
                    baseline = previous if counter else neutral
                    first = next(i for i, pair in enumerate(zip(baseline, pictures)) if pair[0] != pair[1])
                    assert first > edge, (first, edge)
                    print('Shift' if counter else 'Ctrl', 'visible latency', first - edge)
                previous = pictures


if __name__ == '__main__':
    main()
