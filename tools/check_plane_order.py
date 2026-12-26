"""Host-only compact strip oracle for #355. Run python -m tools.check_plane_order."""
from itertools import product

from .art_source import actor_pixels


def strips(pixels, alternating):
    columns = {}
    for (x, y), color in pixels.items():
        rows = columns.setdefault(x // 8, {})
        pair = rows.setdefault(y, bytearray(2))
        for plane in range(2):
            if color & (1 << plane):
                pair[plane] |= 128 >> (x % 8)
    for column, rows in columns.items():
        bottom = max(rows)
        data = bytearray()
        for y in range(bottom, min(rows) - 1, -1):
            pair = rows.get(y, b'\0\0')
            data.extend(pair[::-1] if alternating and (bottom - y) % 2 else pair)
        yield column, bottom, data


def draw(commands, clip, alternating, reset=False):
    left, top, right, floor = clip
    screen = {}
    for column, bottom, data in commands:
        if not left <= column * 8 < right:
            continue
        start = max(0, bottom - floor + 1)
        stop = min(len(data) // 2, bottom - top + 1)
        for row in range(start, stop):
            y = bottom - row
            offset = 2 * row
            swap = alternating and (row - (start if reset else 0)) % 2
            lo, hi = data[offset + swap], data[offset + 1 - swap]
            # Synthetic foreground: a moving diagonal of opaque black pixels.
            mask = 255 ^ (128 >> (y % 8))
            for bit in range(8):
                flag = (128 >> bit) & mask
                if (lo | hi) & flag:
                    screen[column * 8 + bit, y] = bool(lo & flag) + 2 * bool(hi & flag)
    return screen


def main():
    cases = failures = payload = 0
    for direction, shift, overlap in product((-1, 1), range(8), (False, True)):
        anchor = 64 + shift
        actors = []
        if overlap:
            actors.append(actor_pixels('4.GD', 1, anchor - direction * 24, 80, -direction))
        hero = actor_pixels('5', 1, anchor, 80, direction)
        if overlap and actors[0].keys().isdisjoint(hero):
            raise AssertionError(('no overlap', direction, shift))
        actors.append(hero)
        fixed, alternating = ([cmd for art in actors for cmd in strips(art, mode)]
                              for mode in (False, True))
        size = sum(len(data) for _, _, data in fixed)
        if size != sum(len(data) for _, _, data in alternating):
            raise AssertionError('payload size changed')
        payload += size
        split = 8 * ((min(x for x, _ in hero) + max(x for x, _ in hero) + 1) // 16)
        bottom = max(y for _, y in hero)
        for (left, right), skip in product(((0, 128), (0, split), (split, 128)), range(3)):
            floor = bottom + 1 - skip
            clip = left, 0, right, floor
            expected = {(x, y): color for art in actors for (x, y), color in art.items()
                        if left <= x < right and 0 <= y < floor and x % 8 != y % 8}
            for mode, commands in ((False, fixed), (True, alternating)):
                observed = draw(commands, clip, mode)
                if observed != expected:
                    diff = observed.items() ^ expected.items()
                    raise AssertionError((direction, shift, overlap, clip, mode, min(diff)))
            failures += draw(alternating, clip, True, reset=True) != expected
            cases += 1
    if not failures:
        raise AssertionError('clipping never exposed a plane swap')
    print(f'{cases} cases matched both layouts; {payload} bytes per layout before clipping '
          f'(no deduplication); resetting parity corrupted {failures} cases')


if __name__ == '__main__':
    main()
