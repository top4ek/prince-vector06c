"""CBT16/17: compare reviewed full-display sequences, not separate actor buffers."""
import hashlib
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, start

# SHA-256 of successive distinct full frames (including HUD). Death now
# includes the start of resheathe while the guard lies on the floor.
# Ignore repeated retraces; check timing separately. Each pair is normal, mirrored.
FRAMES = {
    'hurt': (
        'd10efa6c5259260bca27f38ccd2afc62328995d52ff183c347ad5416f195735e',
        'cb5c4ab6d66f54eef5ad946496231ee2cbff8d141b17317ccc143d0d3b440f6f',
    ),
    'hurt21': (
        '53deb0014e121271eb9c1f7fa41409bcd1f260eb93a3a2786651433e2d4017b2',
        'b8d61bf62070705c1a7b024aa7ed317aa57ea80048ef07af826ff097e3508f5f',
    ),
    'death': (
        '3d2a3916f8a0fc8bdbd6477e0dd455e1b887d7a8ab9077334b7ebb382d94a39b',
        '6060062b4ed1b75ea8876ff981bc1833fa784cba33ef8281c3554082052b415c',
    ),
    'column': (
        'ecd6ca9ff766799a09b80b4caf3e08c3d7c0aa1f9e3a3f7e579f6e407bb85824',
        '19e5908248707360b9f3439833b8b2bbc571d8767da9f875fc2ef6fd512c9f71',
    ),
    'clash': (
        '0b79e4ec3d22ad1b2cda71e6cb227c18fa6c35b440aac50b5c4dd037cf142095',
        '898f6565a0f3bba32f158e63c21d7efa1ea3b74901ab3de0d229dc1296b323df',
    ),
}


def duel(session, symbols, text, scene, mirror, *, first):
    addr = symbols.address
    direction = 1 if mirror else 4
    room, row = (21, 0) if scene == 'hurt21' else (3, 1)
    wound = scene in ('hurt', 'hurt21')
    target = addr(f'walk_room_{room}')
    restart_at(session.request, session.run_frames, text, target, row, 100, direction)
    # A fresh boot and a restart after a duel reach different raster phases.
    # Allow the initial room draw to finish before staging either actor.
    session.run_frames(32 if first else 30)
    assert int.from_bytes(session.read(addr('walk_room'), 2), 'little') == target
    slot = int.from_bytes(session.read(addr('world_guard_slot'), 2), 'little')
    # Keep both attacks one phase apart. At close range the blades overlap;
    # at striking distance the guard recoils or falls.
    left, right = {'column': (217, 233), 'clash': (115, 131)}.get(scene, (111, 139))
    x, guard = (right, left) if mirror else (left, right)
    session.request(42, addr=slot, data=[guard, 1 if scene == 'death' else 3])
    for key, value in dict(placement_dx=(x - 159) % 256, walk_direction=direction,
                           world_guard_dir=5-direction, world_guard_row=row, world_life=3,
                           world_guard_action=3, world_guard_frame=0, world_sword=1,
                           world_kid_combat=3, world_kid_frame=1).items():
        session.request(42, addr=addr(key), data=[value])
    session.request(110)
    events = set()

    def step():
        session.request(8)
        events.update(o['text'].split()[0] for o in session.request(110).get('overlays', []))

    previous = session.frame()[2]
    changes = []
    digest = hashlib.sha256()
    actions = set()
    for frame in range(1, 61):
        step()
        actions.add(session.read(addr('world_guard_action'), 1)[0])
        pixels = session.frame()[2]
        if pixels != previous:
            changes.append(frame)
            digest.update(pixels)
            previous = pixels
    latency = None
    if wound:
        assert 5 in actions and session.read(slot + 1, 1)[0] == 2, actions
        assert session.read(addr('world_life'), 1)[0] == 3
        session.request(47, scancode=160, action=1)
        try:
            for latency in range(1, 16):
                step()
                if session.frame()[2] != previous:
                    break
            else:
                raise AssertionError('No visible response to Shift after recovery')
        finally:
            session.request(47, scancode=160, action=0)
        assert session.read(addr('world_kid_combat'), 1)[0] == 3, 'Shift did not start a strike'
    worst = max(b-a for a, b in zip(changes, changes[1:]))
    print(scene, mirror, changes, 'worst', worst, 'Shift', latency)
    assert events == {'combat'}, events
    if not wound:
        assert (6 if scene == 'death' else 3) in actions, actions
        assert session.read(slot + 1, 1)[0] == (0 if scene == 'death' else 3)
    assert digest.hexdigest() == FRAMES[scene][mirror], (scene, mirror, digest.hexdigest())
    assert worst <= (6 if scene == 'hurt21' else 7), (scene, mirror, worst)
    if wound:
        assert latency <= 8, (scene, mirror, latency)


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
        # A restart during recovery can change the raster phase of the
        # next staged duel. Isolate the full-display comparisons by scene.
        for scene in FRAMES:
            groups = ((False,), (True,)) if scene in ('column', 'death') else ((False, True),)
            for mirrors in groups:
                with boot(disk) as session:
                    start(session, symbols, text, 1, 0, 0)
                    session.request(51, data=True)
                    session.request(84, name='reads', path=str(script), active=True)
                    for index, mirror in enumerate(mirrors):
                        duel(session, symbols, text, scene, mirror, first=index == 0)


if __name__ == '__main__':
    main()
