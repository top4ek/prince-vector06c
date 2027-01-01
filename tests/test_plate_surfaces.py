"""Check both states against the unpainted room, including both joints."""
from tools import level1 as world
from tools.check_decal_masks import pixels


def test_plate_surfaces():
    seen = set()
    for room in world.load().rooms.values():
        base = world._room_raster(room)
        for block in range(30):
            kind = room.kind(block)
            if kind not in (world.DPRESS, world.PRESS, world.UPRESS):
                continue
            seen.add(kind)
            row, col = divmod(block, 10)
            x = world.ROOM_X + col * world.TILE_WIDTH
            floor = world.ROOM_TOP + row * world.ROW_HEIGHT + world.FLOOR_PROP_TOP
            patch, _ = world._plate_patch(base, x // 8, floor, opener=kind == world.UPRESS)
            _, column, bottom, width, height, frames = world.decode_patch(patch)
            assert column * 8 == x and width * 8 == world.TILE_WIDTH
            for phase, frame in enumerate(frames):
                changed = set()
                for y in range(height):
                    start = (255 - bottom - y) * world.SCREEN_SIZE + x
                    line = pixels(frame, y)
                    original = base[start:start + len(line)]
                    assert line[:2] == original[:2] and line[-2:] == original[-2:], (room.number, block, y)
                    changed.update(i for i, c in enumerate(line) if c != original[i])
                if phase and kind == world.UPRESS:
                    assert not changed
                else:
                    assert len(changed) >= 12
    assert {world.PRESS, world.UPRESS} <= seen
