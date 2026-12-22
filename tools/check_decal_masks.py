"""Host-only masked decal oracle. Run python -m tools.check_decal_masks.

Use the existing patch generators twice, on room art and its inverse. A
pixel unchanged between those outputs belongs to the object, even if black.
Compare packed writes with the original frames, not a second masked blit.
"""
from collections import Counter

from . import level1 as world


def patch(background, kind, column, row_top):
    if kind == 2:
        return world._spike_patch(background, column, row_top), None
    return world._plate_patch(background, column, row_top + world.FLOOR_PROP_TOP,
                              opener=kind == world.UPRESS)


def pixels(frame, row):
    return bytes(sum(((plane[x // 8][row] >> (7 - x % 8)) & 1) << p
                     for p, plane in enumerate(frame))
                 for x in range(world.TILE_WIDTH))


def pack(line):
    return bytes(sum(((color >> plane) & 1) << (7 - bit)
                     for bit, color in enumerate(line[start:start + 8]))
                 for plane in range(2) for start in range(0, len(line), 8))


def decal(line, shift):
    """Two color planes and one shared coverage byte per column; None is a hole."""
    width = (shift + len(line) + 7) // 8
    mask = bytearray(width)
    ink = bytearray(2 * width)
    for x, color in enumerate(line, shift):
        if color is None:
            continue
        col, bit = divmod(x, 8)
        flag = 0x80 >> bit
        mask[col] |= flag
        for plane in range(2):
            if color & (1 << plane):
                ink[plane * width + col] |= flag
    return mask, ink


def replace(screen, underlay, previous, current):
    """Restore old coverage from the live lower layer before drawing the new phase."""
    mask, ink = current
    for i, color in enumerate(ink):
        col = i % len(mask)
        old = previous[col]
        restored = (screen[i] & ~old) | (underlay[i] & old)
        screen[i] = (restored & ~mask[col]) | color
    return mask


def check_row(base, frames, lines, context, counts):
    for shift in range(8):
        left = bytes([1]) * shift
        right = bytes([2]) * (-(shift + len(base)) % 8)
        phases = [decal(line, shift) for line in lines]
        empty = decal([None] * len(base), shift)
        old = empty[0]
        screen = bytearray(pack(left + base + right))
        # Change the lower layer while covered. Its owner updates exposed pixels.
        for variant in (0, 1):
            live = bytes(c ^ (3 * variant) for c in base)
            underlay = pack(left + live + right)
            if variant:
                for i, value in enumerate(underlay):
                    covered = old[i % len(old)]
                    screen[i] = (screen[i] & covered) | (value & ~covered)
            for phase in [*range(len(lines)), 0, None, len(lines) - 1]:
                current = empty if phase is None else phases[phase]
                old = replace(screen, underlay, old, current)
                expected = live if phase is None else frames[variant][phase]
                if screen != pack(left + expected + right):
                    raise AssertionError((context, shift, variant, phase, screen.hex()))
                counts['row comparisons'] += 1
                counts['opaque bits beyond 16'] += sum(b.bit_count() for b in old[2:])


def main():
    counts = Counter()
    for room in world.load().rooms.values():
        blocks = [b for b in range(30) if room.kind(b) in (2, world.DPRESS, world.PRESS, world.UPRESS)]
        if not blocks:
            continue
        base = world._room_raster(room)
        inverse = bytes(c ^ 3 for c in base)
        for block in blocks:
            kind = room.kind(block)
            label = 'spikes' if kind == 2 else 'opener' if kind == world.UPRESS else 'sinking'
            counts[label] += 1
            row, col = divmod(block, 10)
            x = world.ROOM_X + col * world.TILE_WIDTH
            top = world.ROOM_TOP + row * world.ROW_HEIGHT
            normal, masks = patch(base, kind, x // 8, top)
            inverted, _ = patch(inverse, kind, x // 8, top)
            _, column, bottom, width, height, normal_frames = world.decode_patch(normal)
            inverse_frames = world.decode_patch(inverted)[-1]
            assert column * 8 == x and width * 8 == world.TILE_WIDTH
            assert len(normal_frames) == (3 if kind == 2 else 2)
            for y in range(height):
                start = (255 - bottom - y) * world.SCREEN_SIZE + x
                context = room.number, block, y
                frames = [[pixels(f, y) for f in group] for group in (normal_frames, inverse_frames)]
                lines = []
                for phase, (a, b) in enumerate(zip(*frames, strict=True)):
                    line = [c if c == d else None for c, d in zip(a, b, strict=True)]
                    if masks is not None and bytes(c is not None for c in line) != masks[phase][y]:
                        raise AssertionError((context, phase, 'plate coverage'))
                    lines.append(line)
                check_row(base[start:start + world.TILE_WIDTH], frames, lines, context, counts)
    # The current slab and spike inks are nonzero. Force black next to a hole.
    check_row(b'\x03\x03', [[b'\x00\x03'], [b'\x00\x00']], [[0, None]], 'black', counts)
    for key in ('spikes', 'opener', 'sinking', 'opaque bits beyond 16'):
        if not counts[key]:
            raise AssertionError(f'no coverage for {key}')
    for key in sorted(counts):
        print(f'{key}: {counts[key]}')


if __name__ == '__main__':
    main()
