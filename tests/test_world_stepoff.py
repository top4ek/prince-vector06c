"""Step-off support at the visible platform edge on both drops.

Run with ``python -m tests.test_world_stepoff`` after building the disk.
Real keys start from the last support on room 1's right and left drops; the
visible platform edge is measured from the room artwork at the walking line,
not from the tile box.  Careful approaches stop on that edge, the first
unsupported pose is past it, and a solid floor still crouches.  The rendered
last-supported and first-falling frames are checked too: the visible foot
contacts the platform top, reaches the actual lip on the fall pose, and the
transition happens on the expected retrace.
"""

import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from tools import level1, replay
from tools.profile_world import boot, start

LEFT, RIGHT, DOWN, SHIFT = 37, 39, 40, 160
RUN, FALL, IDLE, CROUCH = 2, 4, 0, 10
ACTOR_COLOURS = {(224, 224, 192), (160, 128, 64), (224, 128, 128)}
LEVEL = level1.load()


def visible_edge(room, row, inside, direction):
    """Measure the visible platform top edge along the walking line."""
    pixels = level1._room_raster(room)
    y = level1.LANDING_Y + row * level1.ROW_HEIGHT
    limit = level1.ROOM_X + 10 * level1.TILE_WIDTH
    edge = inside
    x = inside + direction
    while 0 <= x < limit:
        color = pixels[y * 256 + x]
        if color == 3:
            edge = x
        elif color == 0:
            break
        x += direction
    return edge


def _actor_pixels(frame, row):
    """Visible actor pixels in the dropped story's band of a screen frame."""
    width, height, pixels = frame
    border = (height - 256) // 2
    scale_y = (height - 2 * border) // 256
    scale_x = (width - 2 * border) // 256
    assert border >= 0 and scale_x >= 1 and scale_y >= 1, (width, height)
    landing = level1.LANDING_Y + row * level1.ROW_HEIGHT
    top, bottom = max(0, landing - 60), min(246, landing + 4)
    out = set()
    for y in range(top, bottom):
        offset = (border + scale_y * y) * width
        for x in range(256):
            p = (offset + border + scale_x * x) * 4
            if (pixels[p], pixels[p + 1], pixels[p + 2]) in ACTOR_COLOURS:
                out.add((x, y))
    assert out, f'no actor pixels in story {row} band'
    return out


def _foot_band(actor):
    bottom = max(y for _, y in actor)
    return [(x, y) for x, y in actor if y >= bottom - 9]


def _stage_drop(session, symbols, text, room, row, start_x, facing, direction):
    """Stage the start pose and return the visible edge and symbol reader."""
    def read(name, size=1):
        return int.from_bytes(session.read(symbols.address(name), size), 'little')

    edge = visible_edge(LEVEL.rooms[room], row, start_x, direction)
    restart_at(session.request, session.run_frames, text,
               symbols.address(f'walk_room_{room}'), row, start_x, facing)
    session.run_frames(40)
    return edge, read


def run_edge(session, symbols, text, room, row, start_x, facing, key, direction,
             fall_frame):
    edge, read = _stage_drop(session, symbols, text, room, row, start_x,
                             facing, direction)
    session.request(47, scancode=key, action=1)
    previous = None
    first_fall = None
    try:
        for frame in range(80):
            session.run_frames(1)
            state = (read('world_state'), read('world_foot_x'))
            picture = session.frame()
            if state[0] == FALL:
                assert previous is not None and previous[1][0] != FALL
                first_fall = (frame, previous[1], state, previous[2], picture)
                break
            previous = (frame, state, picture)
        else:
            raise AssertionError('run never left the platform')
    finally:
        session.request(47, scancode=key, action=0)
    frame, before, current, before_picture, fall_picture = first_fall
    assert frame == fall_frame, (frame, fall_frame)
    assert before != current and before[0] == RUN, (before, current)
    if direction > 0:
        assert before[1] <= edge < current[1], (edge, before, current)
    else:
        assert current[1] < edge <= before[1], (edge, before, current)
    assert current[0] == FALL and read('world_life') == 3

    last_actor = _actor_pixels(before_picture, row)
    fall_actor = _actor_pixels(fall_picture, row)
    assert fall_actor != last_actor, 'step-off transition is not visible'
    last_foot = _foot_band(last_actor)
    fall_foot = _foot_band(fall_actor)
    raster = level1._room_raster(LEVEL.rooms[room])
    assert any(raster[y * 256 + x] == 3 for x, y in last_foot), (
        'last supported visible foot does not touch the platform top')
    if direction > 0:
        last_lead = max(x for x, _ in last_foot)
        fall_lead = max(x for x, _ in fall_foot)
        assert last_lead <= edge - 2, (last_lead, edge)
        assert abs(fall_lead - edge) <= 1, (fall_lead, edge)
        assert fall_lead > last_lead, (last_lead, fall_lead)
        assert max(x for x, _ in fall_actor) > edge
    else:
        last_lead = min(x for x, _ in last_foot)
        fall_lead = min(x for x, _ in fall_foot)
        assert last_lead >= edge + 2, (last_lead, edge)
        assert abs(fall_lead - edge) <= 1, (fall_lead, edge)
        assert fall_lead < last_lead, (last_lead, fall_lead)
        assert min(x for x, _ in fall_actor) < edge
    return edge


def careful(session, symbols, text, room, row, start_x, facing, key, direction):
    edge, read = _stage_drop(session, symbols, text, room, row, start_x,
                             facing, direction)
    session.request(47, scancode=SHIFT, action=1)
    session.request(47, scancode=key, action=1)
    try:
        for _ in range(260):
            session.run_frames(1)
            if read('world_foot_tested'):
                break
        else:
            raise AssertionError('careful approach never probed the edge')
        assert read('world_state') == 1
        anchor = (159 + read('placement_dx')) & 255
        assert anchor == edge + (8 if facing == 4 else -6), (edge, anchor)
        first = session.frame()[2]
        session.run_frames(10)
        assert session.frame()[2] != first, 'probe animation is not visible'
        for _ in range(160):
            session.run_frames(1)
            if read('world_state') == IDLE:
                break
        assert read('world_state') == IDLE and read('world_foot_x') == edge
        assert read('world_life') == 3
    finally:
        session.request(47, scancode=SHIFT, action=0)
        session.request(47, scancode=key, action=0)
    return edge


def main():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            # Mirrored drops: right story 1 lip and left story 0 edge.
            right = run_edge(session, symbols, text, 1, 1, 86, 4, RIGHT, 1, 41)
            left = run_edge(session, symbols, text, 1, 0, 118, 1, LEFT, -1, 38)
            assert right == 114 and left == 91, (right, left)
            careful(session, symbols, text, 1, 1, 100, 4, RIGHT, 1)
            careful(session, symbols, text, 1, 0, 95, 1, LEFT, -1)

            # Negative case: Down on solid floor crouches and stays.
            restart_at(session.request, session.run_frames, text,
                       symbols.address('walk_room_1'), 0, 120, 4)
            session.run_frames(40)
            session.request(47, scancode=DOWN, action=1)
            try:
                for _ in range(50):
                    session.run_frames(1)
                    assert session.read(symbols.address('world_state'), 1)[0] != FALL
                    if session.read(symbols.address('world_kid_combat'), 1)[0] == CROUCH:
                        break
                else:
                    raise AssertionError('solid floor did not crouch')
                assert read_world(session, symbols, 'world_life') == 3
            finally:
                session.request(47, scancode=DOWN, action=0)


def read_world(session, symbols, name):
    return session.read(symbols.address(name), 1)[0]


if __name__ == '__main__':
    main()
    print('Step-off: support ends on the visible platform edge, mirrored and solid: OK')
