"""Survey v6gel 233048d sprite_draw_vm geometry on editable actor images.

Run python -m tools.measure_actor_rectangles. Compare raw two-plane records,
not bank occupancy: no sharing, pointer tables, clipping or composite poses.
Split a tight bounding box horizontally every three byte columns, retaining
its full height. Each piece needs two safety bytes, two offsets and two sizes.
"""
from itertools import product

from .art_source import actor_pixels
from .check_plane_order import strips
from .paths import ART


def measure(commands):
    left = min(column for column, _, _ in commands)
    width = max(column for column, _, _ in commands) - left + 1
    bottom = max(y for _, y, _ in commands)
    top = min(y + 1 - len(data) // 2 for _, y, data in commands)
    cells = width * (bottom - top + 1)
    pieces = (width + 2) // 3
    # Five bytes per compact strip plus the draw-list terminator.
    compact = 1 + sum(5 + len(data) for _, _, data in commands)
    return width, pieces, compact, 6 * pieces + 2 * cells, 6 * pieces + 3 * cells


def survey(family, pattern):
    paths = sorted(ART.glob(pattern))
    # The build substitutes DOS guard art for the legacy combat/4.GD bank.
    paths = [path for path in paths if path.parent.name != '4.GD']
    if not paths:
        raise ValueError(f'No images for {family}')
    empty = over = pieces = compact = implicit = explicit = widest = 0
    witness = '-'
    for path in paths:
        image = int(path.stem.removeprefix('img_'))
        bank = path.parent.name
        if family == 'guard':
            bank, image = '4.GD', image - 752
        for direction, shift in product((-1, 1), range(8)):
            pixels = actor_pixels(bank, image, shift, 0, direction,
                                  walk=family == 'walk', sword=family == 'sword')
            if not pixels:
                empty += 1
                break  # Transparency is independent of placement.
            width, count, base, derived, masked = measure(list(strips(pixels, False)))
            over += width > 3
            pieces += count
            compact += base
            implicit += derived
            explicit += masked
            if width > widest:
                widest = width
                witness = f'{path.relative_to(ART)}:{direction}:{shift}'
    print(family, len(paths), empty, (len(paths) - empty) * 16, over, pieces,
          compact, implicit, explicit, widest, witness, sep=',')


def main():
    print('family,images,empty_images,cases,over_3_columns,pieces,strip_bytes,'
          'implicit_bytes,explicit_bytes,max_columns,path:direction:shift')
    for family in ('walk', 'combat'):
        survey(family, f'actor/{family}/*/img_*.png')
    survey('guard', 'guard/img_*.png')
    survey('sword', 'sword/*/img_*.png')


if __name__ == '__main__':
    main()
