"""Host oracle for #378. Run python -m tools.check_masked_rectangles.

Adapt v6gel 233048d sprite_draw_vm traversal to two planes. Coordinates
replace headers here; only the three-byte cell payload is serialized.
"""
from itertools import product

from .art_source import actor_pixels
from .check_plane_order import strips


def rectangles(pixels):
    cells = {}
    for column, bottom, data in strips(pixels, False):
        for i in range(0, len(data), 2):
            cells[column, bottom - i // 2] = data[i], data[i + 1]
    columns, rows = zip(*cells)
    right = max(columns) + 1
    bottom = max(rows)
    for left in range(min(columns), right, 3):
        width = min(3, right - left)
        payload = bytearray()
        reverse = False
        for row in range(bottom - min(rows) + 1):
            order = range(width) if row % 2 == 0 else reversed(range(width))
            for dx in order:
                lo, hi = cells.get((left + dx, bottom - row), (0, 0))
                payload.append(255 ^ (lo | hi))
                payload.extend((hi, lo) if reverse else (lo, hi))
                reverse = not reverse
        yield left, bottom, width, payload


def draw(pieces, clip, reset_each_row=False):
    left, top, right, floor = clip
    screen = {}
    for start, bottom, width, payload in pieces:
        for i in range(0, len(payload), 3):
            row, step = divmod(i // 3, width)
            x = 8 * (start + (width - 1 - step if row % 2 else step))
            y = bottom - row
            if x + 8 <= left or x >= right or not top <= y < floor:
                continue
            swap = (step if reset_each_row else i // 3) % 2
            keep, a, b = payload[i:i + 3]
            lo, hi = (b, a) if swap else (a, b)
            if keep != 255 ^ (lo | hi):
                raise AssertionError(('bad transparency', x, y))
            keep |= 128 >> (y % 8)  # opaque black foreground
            for bit in range(max(0, left - x), min(8, right - x)):
                flag = 128 >> bit
                if not keep & flag:
                    screen[x + bit, y] = bool(lo & flag) + 2 * bool(hi & flag)
    return screen


def check(actors, clip):
    pieces = [piece for actor in actors for piece in rectangles(actor)]
    left, top, right, floor = clip
    expected = {(x, y): color for actor in actors for (x, y), color in actor.items()
                if left <= x < right and top <= y < floor and x % 8 != y % 8}
    actual = draw(pieces, clip)
    if actual != expected:
        raise AssertionError((clip, min(actual.items() ^ expected.items())))
    return draw(pieces, clip, reset_each_row=True) != expected


def main():
    for left, right in ((1, 8), (0, 1), (1, 2), (1, 1)):
        check([{(1, 0): 1}], (left, 0, right, 1))

    # Odd height forces a fresh plane order after the first three columns.
    for width in range(1, 7):
        sparse = {(0, 4): 1, (8 * width - 1, 2): 3, (8 * width - 2, 3): 2}
        pieces = list(rectangles(sparse))
        if [p[2] for p in pieces] != ([width] if width <= 3 else [3, width - 3]):
            raise AssertionError(('wrong split', width))
        check([sparse], (0, 0, 48, 5))

    cases = corrupted = 0
    for direction, shift, overlap in product((-1, 1), range(8), (False, True)):
        anchor = 64 + shift
        hero = actor_pixels('5', 1, anchor, 80, direction)
        actors = [hero]
        if overlap:
            guard = actor_pixels('4.GD', 1, anchor - direction * 24, 80, -direction)
            if guard.keys().isdisjoint(hero):
                raise AssertionError(('no overlap', direction, shift))
            actors.insert(0, guard)
        xs, ys = zip(*hero)
        split = 8 * ((min(xs) + max(xs) + 1) // 16)
        for left, right in ((0, 128), (0, split), (split, 128),
                            (0, split + 3), (split - 3, 128), (split - 1, split + 1)):
            for top, floor in ((0, 128), (min(ys) + 1, max(ys)), (0, max(ys) - 1)):
                corrupted += check(actors, (left, top, right, floor))
                cases += 1
    if not corrupted:
        raise AssertionError('row reset escaped detection')
    print(f'6 sparse widths and {cases} actor cases matched; row reset corrupted {corrupted}')


if __name__ == '__main__':
    main()
