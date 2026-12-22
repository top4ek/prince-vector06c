"""ENV-19: real Shift edges, sip timing and persistent floor restoration."""
import shutil
import tempfile
from pathlib import Path

from PIL import Image

from tests.room_entry import enter_room_5
from tools import replay
from tools.profile_world import boot, start


def check(session, addr, text, life, hold):
    frames = session.run_frames

    def get(name, size=1):
        return int.from_bytes(session.read(addr(name), size), 'little')

    def key(code, down):
        session.request(47, scancode=code, action=int(down))

    def stage(row, x):
        for name, value in [('world_row', row), ('world_band_base', 17 + (2-row)*70),
                            ('placement_dx', x - 159), ('walk_direction', 1)]:
            session.request(42, addr=addr(name), data=[value % 256])
        frames(15)

    def image():
        w, h, pixels = session.frame()
        return Image.frombytes('RGBA', (w, h), pixels).crop((144, 160, 272, 240))

    def floor(pic):
        return pic.crop((48, 58, 64, 74))

    labels = {n: addr(n) for n in ('world_state', 'world_life', 'walk_room')}
    enter_room_5(session.request, frames, labels, text)
    before = image()
    assert len(floor(before).getcolors()) >= 4
    session.request(42, addr=addr('world_life'), data=[life])
    stage(2, 116)
    key(160, True)
    trace = []
    captures = {}
    for tick in range(1, 131):
        frames(1)
        if tick == hold:
            key(160, False)
        action, phase = get('world_kid_combat'), get('world_kid_frame')
        hp, used = get('world_life'), get('world_flask_state')
        state = (action, phase, hp, used)
        if not trace or trace[-1][1:] != state:
            trace.append((tick, *state))
        captures[tick] = image()
    print(life, hold, trace)
    drink = [s for s in trace if s[1] == 11]
    # Allow the actor commit and scanout to finish after the logical change.
    poses = {phase: captures[t + 6] for t, _, phase, _, _ in drink}
    assert list(poses) == list(range(21)) and trace[-1][1] == 0
    assert sum(a[1] != 11 and b[1] == 11 for a, b in zip(trace, trace[1:])) == 1
    effect = next(t for t, _, phase, _, _ in drink if phase == 17)
    for tick, _, _, hp, used in trace:
        assert hp == (life if tick < effect else min(life + 1, 3))
        assert bool(used) == (tick >= drink[0][0])
    # SEQTABLE.S drinkpotion holds 205 three times before and twice after effect.
    sip = captures[effect].tobytes()
    assert all(captures[t].tobytes() == sip for t in range(effect - 4, effect + 9))
    assert all(poses[i].tobytes() == sip for i in range(14, 19))
    assert poses[13].tobytes() != sip and poses[19].tobytes() != sip
    assert poses[19] == poses[10] and poses[20] == poses[7]
    print('visible changes', [t for t in range(2, 131) if captures[t] != captures[t - 1]])

    # Separate departure fixture: clear the guard on the return route, not the item.
    session.request(42, addr=addr('world_guard_state') + 2 * (21 - 1) + 1, data=[0])
    stage(0, 100)
    clean = image()
    assert {color for _, color in floor(clean).getcolors()} < {
        color for _, color in floor(before).getcolors()}
    for code, destination in [(37, 21), (39, 5)]:
        key(code, True)
        for _ in range(65):
            frames(1)
            if get('world_state') == 2:
                break
        else:
            raise AssertionError('run did not start')
        key(38, True)
        frames(6)
        key(38, False)
        for _ in range(100):
            frames(1)
            if get('walk_room', 2) == addr(f'walk_room_{destination}'):
                break
        else:
            raise AssertionError(destination)
        key(code, False)
        frames(130)
        assert get('walk_room', 2) == addr(f'walk_room_{destination}')
        assert get('world_life') == min(life + 1, 3) and get('world_flask_state')
    revisit = image()
    assert floor(revisit).tobytes() == floor(clean).tobytes()
    strip = Image.new('RGB', (8 * 128, 3 * 80))
    for i, pic in enumerate([before, *poses.values(), clean, revisit]):
        strip.paste(pic, (128 * (i % 8), 80 * (i // 8)))
    strip.save(f'build/flask-{life}.png')


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            check(session, symbols.address, text, 1, 130)
            check(session, symbols.address, text, 3, 6)


if __name__ == '__main__':
    main()
