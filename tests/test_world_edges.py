"""MOV02: directed Down thresholds and missed apex grabs on the boot disk."""
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import replay
from tools.profile_world import boot, start

UP, DOWN, SHIFT = 38, 40, 160
IDLE, JUMP, FALL, HANG, DESCEND = 0, 3, 4, 5, 10
CROUCH = 10  # world_kid_combat, not world_state


def check(session, addr, text, room, row, x, facing, expected, shift=0):
    def read(name):
        return session.read(addr(name), 1)[0]

    def key(code, down):
        session.request(47, scancode=code, action=int(down))

    def picture():
        width, height, pixels = session.frame()
        border = (height - 256) // 2
        scale = (width - 2 * border) // 256
        left = (border + scale * (x - 32)) * 4
        right = left + scale * 64 * 4
        top = border + row * 82
        bottom = border + (152 if row == 0 else 233)
        return b''.join(pixels[i + left:i + right]
                        for i in range(top * width * 4, bottom * width * 4, width * 4))

    target = addr(f'walk_room_{room}')
    restart_at(session.request, session.run_frames, text, target, row, x, facing)
    session.run_frames(40)
    assert int.from_bytes(session.read(addr('walk_room'), 2), 'little') == target
    assert (read('world_row'), read('world_state'), read('walk_direction'),
            (159 + read('placement_dx')) % 256) == (row, IDLE, facing, x)
    jumping = expected in ('grab', 'miss')
    command = UP if jumping else DOWN
    trace = []
    changes = []
    previous = picture()
    repeat = None
    key(command, True)
    try:
        for frame in range(1, 201):
            if frame == shift + 1:
                key(SHIFT, True)
            if jumping and frame == 6:
                key(UP, False)
            session.run_frames(1)
            state = read('world_state')
            action = (state, read('world_kid_combat'))
            if not trace or trace[-1][1] != action:
                trace.append((frame, action))
            current = picture()
            if current != previous:
                changes.append(frame)
                previous = current
            if expected == 'descend':
                if state == HANG and repeat is None:
                    repeat = frame + 30
                if repeat is not None and frame <= repeat:
                    assert state == HANG, trace
                    if frame == repeat - 10:
                        key(DOWN, False)
                    if frame == repeat:
                        key(DOWN, True)
                if repeat and frame > repeat + 15 and state == IDLE:
                    break
            elif jumping:
                if frame > 115 and state == (HANG if expected == 'grab' else IDLE):
                    break
            elif frame == 65:
                break
        else:
            raise AssertionError((expected, trace))
    finally:
        key(command, False)
        key(SHIFT, False)

    actions = [action for _, action in trace]
    if actions[0] == (IDLE, 0):
        actions.pop(0)
    if jumping:
        assert actions == [(JUMP, 0), (HANG if expected == 'grab' else IDLE, 0)], trace
        assert trace[-1][0] > shift, trace
    elif expected == 'crouch':
        assert actions == [(IDLE, CROUCH)], trace
    elif expected == 'fall':
        # A one-story landing with Down held enters the crouch directly.
        assert actions == [(FALL, 0), (IDLE, CROUCH)], trace
    else:
        assert actions[:2] == [(DESCEND, 0), (HANG, 0)] and repeat, trace
        assert all(state in (IDLE, FALL) for state, _ in actions[2:]), trace
    assert len(changes) >= 2, trace
    assert read('world_row') == row + (expected in ('fall', 'descend')), trace
    assert read('world_life') == 3
    assert changes[-1] >= trace[-1][0], (trace, changes)
    if repeat:
        assert any(repeat - 30 <= f < repeat for f in changes), changes
    print(room, row, x, facing, expected, 'Shift', shift, 'repeat', repeat,
          'states', trace, 'visible', changes, 'max gap',
          max(b - a for a, b in zip(changes, changes[1:])))


def check_jump_edges(*args):
    # Shift must miss the reach but precede landing. Facing right the
    # ceiling probe hits the plate, so hangdrop starts four poses sooner.
    for facing, offset, late in ((1, -2, 90), (4, 4, 72)):
        check(*args, 9, 1, 38 + offset, facing, 'grab')
        check(*args, 9, 1, 38 + offset, facing, 'miss', shift=late)
        check(*args, 9, 1, 94 + offset, facing, 'miss')  # out of reach
        check(*args, 12, 1, 66 + offset, facing, 'miss')  # intact board


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            args = session, symbols.address, text
            # Room 1: inclusive last supporting foot on each side. CTRL.S :down
            # compares d < 3 and d >= 8. Round outward on a 24/14 cell;
            # rear distances count back from the first unsupported pixel.
            # Story 1 right edge is the visible painted lip at X=114.
            for row, lip, sign in ((1, 114, 1), (0, 91, -1)):
                for rear, boundary in ((False, 3), (True, 8)):
                    facing = 4 if (sign == 1) != rear else 1
                    for d in range(boundary - 1, boundary + 2):
                        units = 14 - d if rear else d
                        inset = (units * 24 + 13) // 14 - rear
                        x = lip - sign * inset + (8 if facing == 4 else -6)
                        outcome = 'descend' if rear and d >= 8 else 'fall' if d < 3 else 'crouch'
                        check(*args, 1, row, x, facing, outcome)
                    if not rear:
                        # Last pixel still inside the six-pixel forward probe.
                        check(*args, 1, row, lip - sign * 5 + (8 if facing == 4 else -6),
                              facing, 'fall')
            check_jump_edges(*args)


if __name__ == '__main__':
    main()
