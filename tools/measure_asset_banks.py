#!/usr/bin/env python3
"""Measure Apple II banks against the Vector 2+2 strip format, without building a ROM."""
import re

from .build import definitions
from .paths import POP


def images(data):
    for i in range(data[0]):
        start = int.from_bytes(data[1 + 2*i:3 + 2*i], 'little') - 0x6000
        assert 1 + 2*data[0] <= start < len(data) - 1
        width, height = data[start:start+2]
        end = start + 2 + width * height
        assert width and height and end <= len(data)
        yield width, height, data[start+2:end]


def lit_pixels(image, mask, sword, warm):
    width, height, data = image
    for i, byte in enumerate(data):
        y, column = divmod(i, width)
        for bit in range(7):
            value = (byte >> bit) & 1
            if value:
                yield column * 7 + bit, -y, 3 if warm and y >= height - 8 else 1
            elif not sword and not (mask[byte & 127] >> bit) & 1:
                yield column * 7 + bit, -y, 2


def strips(pixels, phase, mirrored):
    columns = {}
    for x, y, color in pixels:
        column, bit = divmod(phase + (-1 - x if mirrored else x), 8)
        row = columns.setdefault(column, {}).setdefault(y, [0, 0])
        flag = 128 >> bit
        if color & 1:
            row[0] |= flag
        if color & 2:
            row[1] |= flag
    result = []
    for column, rows in sorted(columns.items()):
        bottom, top = max(rows), min(rows)
        data = bytearray()
        for y in range(bottom, top - 1, -1):
            lo, hi = rows.get(y, (0, 0))
            data.extend((255 ^ (lo | hi), lo, hi))
        result.append((bottom - top + 1, column, -bottom, bytes(data)))
    return tuple(result)


def strip_size(artwork, phases, facings):
    total = 0
    for phase in phases:
        draw_lists = {strips(pixels, phase, facing) for pixels in artwork for facing in facings}
        blobs = {blob for commands in draw_lists for _, _, _, blob in commands}
        total += (2 * len(artwork) * len(facings) + sum(1 + 5 * len(cmds) for cmds in draw_lists)
                  + sum(map(len, blobs)))
    return total


def main():
    mask_text = (POP / 'Source/HRTABLES.S').read_text().split('MASKTAB HEX ', 1)[1]
    mask = bytes.fromhex(re.sub(r'[^\da-fA-F]', '', mask_text.split('*', 1)[0].replace('HEX', '')))
    assert len(mask) == 128
    sword_table = (POP / 'Source/FRAMEDEF.S').read_text().split('\nSWORDTAB\n', 1)[1]
    sword_images = {image for image, *_ in definitions(sword_table).values() if image}
    print('bank,images,apple_bytes,one_phase_one_facing,one_phase_both_facings,'
          'eight_phases_both_facings,bg_aligned_planes_2,bg_aligned_planes_3')
    for path in sorted((POP / 'Images').glob('IMG.*TAB*')):
        data = path.read_bytes()
        decoded = list(images(data))
        if path.name.startswith('IMG.BGTAB'):
            plane = sum(((width * 7 + 7) // 8) * height for width, height, _ in decoded)
            metadata = 4 * len(decoded)  # 16-bit pointer, width and height.
            print(f'{path.name},{len(decoded)},{len(data)},,,,{2 * plane + metadata},{3 * plane + metadata}')
            continue
        artwork = [tuple(lit_pixels(image, mask, path.name == 'IMG.CHTAB3' and index in sword_images,
                                    path.name in ('IMG.CHTAB1', 'IMG.CHTAB2')))
                   for index, image in enumerate(decoded, 1)]
        print(path.name, len(artwork), len(data), strip_size(artwork, range(1), (False,)),
              strip_size(artwork, range(1), (False, True)),
              strip_size(artwork, range(8), (False, True)), '', '', sep=',')


if __name__ == '__main__':
    main()
