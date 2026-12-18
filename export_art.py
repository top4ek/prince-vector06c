#!/usr/bin/env python3
"""One-time export of the prototype's Apple II graphics into editable PNGs.

Run from the project root:  python3 export_art.py

The build itself never calls this script.  It reads only ``art/`` through
``art_source.py``.  Keep this file to document where the PNGs came from and to
regenerate them from the original disks if the extraction ever needs auditing.

Sources
-------
* ``apple2/01 POP Source/Images/IMG.CHTAB{1,2,3,5,7,4.GD}`` - actor body art.
* ``apple2/01 POP Source/Images/IMG.BGTAB1.DUN``       - portcullis columns.
* ``apple2/01 POP Source/Source/HRTABLES.S``           - transparency masks.

PNG palette index is the renderer's two-plane colour mask, not an RGB choice:
0 = transparent, 1 = plane 0, 2 = plane 1, 3 = both planes.  The RGB values in
the palette are a display preview only; ``art_source`` consumes the indices.
"""
from pathlib import Path
import re

from PIL import Image

ROOT = Path(__file__).resolve().parent
POP = ROOT / 'apple2/01 POP Source'
ART = ROOT / 'art'
ACTOR_BANKS = ('1', '2', '3', '5', '7', '4.GD')  # every bank build.py can resolve
WALK_BANKS = ('1', '2', '3', '5', '7')          # 4.GD is always combat-coloured
SWORD_BANK = '3'
GATE_IMAGES = tuple(range(0x38, 0x40)) + (0x37, 0x44)  # gate8b..gate8, gateB1, gatebotORA
BLOCKED_TONES = (7, 9, 12, 13, 18, 20)

# Preview palettes: index -> palette byte from prototype.asm's palette table.
COMBAT_PREVIEW = (0x00, 0x52, 0xFF, 0xA7)
WALK_PREVIEW = (0x00, 0x65, 0xFF, 0xA7)


def _palette(bytes_):
    flat = []
    for value in bytes_:
        flat.extend((value, value, value))
    return flat


def _save_indexed(path, width, height, indices, palette, transparent=0):
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.frombytes('P', (width, height), bytes(indices))
    image.putpalette(_palette(palette))
    options = {} if transparent is None else {'transparency': transparent}
    image.save(path, optimize=False, **options)


def _load_mask():
    text = (POP / 'Source/HRTABLES.S').read_text().split('MASKTAB HEX ', 1)[1]
    mask = bytes.fromhex(re.sub(r'[^\da-fA-F]', '', text.split('*', 1)[0].replace('HEX', '')))
    assert len(mask) == 128
    return mask


def _image_header(data, image):
    ptr = int.from_bytes(data[image * 2 - 1:image * 2 + 1], 'little') - 0x6000
    width, height = data[ptr], data[ptr + 1]
    assert width and height and ptr + 2 + width * height <= len(data), image
    return ptr, width, height


def actor_grid(data, image, mask, *, walk=False, sword=False, lit_bottom=True):
    ptr, width, height = _image_header(data, image)
    pixels = width * 7
    grid = bytearray(pixels * height)
    for y in range(height):
        row = data[ptr + 2 + y * width:ptr + 2 + (y + 1) * width]
        if walk:
            dots = sum((byte & 127) << (7 * i) for i, byte in enumerate(row))
            solid = dots & ((dots << 1) | (dots >> 1))
            warm = dots & ~solid
            warm |= (warm << 1) & (warm >> 1)
        bottom_lit = y >= height - 8
        for column, byte in enumerate(row):
            for bit in range(7):
                offset = column * 7 + bit
                if walk:
                    pixel = 1 << offset
                    if solid & pixel:
                        color = 1
                    elif warm & pixel:
                        color = 3
                    elif not (mask[byte & 127] >> bit & 1):
                        color = 2
                    else:
                        continue
                elif sword:
                    if not (byte >> bit & 1):
                        continue
                    color = 1
                else:
                    on = byte >> bit & 1
                    if not on and (mask[byte & 127] >> bit & 1):
                        continue
                    color = 3 if on and bottom_lit and lit_bottom else (1 if on else 2)
                grid[y * pixels + offset] = color
    return grid, pixels, height


def gate_grid(data, image):
    ptr, width, height = _image_header(data, image)
    assert width == 3, image
    grid = bytearray(21 * height)
    for y in range(height):
        offset = ptr + 2 + y * width
        for column, byte in enumerate(data[offset:offset + width]):
            for bit in range(7):
                if (byte & 127) >> bit & 1:
                    grid[y * 21 + column * 7 + bit] = 1
    return grid, 21, height


def _brick(x, y, width, height):
    x, y = x % width, y % height
    if x == 0 or y == 0 or x == width - 1 or y == height - 1:
        return 1
    if x == 1 or y == 1 or (x * 7 + y * 13) % 31 < 2:
        return 2
    return 3


def base_tones():
    """256x256 tone raster for the non-dungeon combat backdrop."""
    tones = bytearray(256 * 256)

    def background(x, y):
        if 104 <= x < 128 and 94 <= y < 98:
            return (1, 3, 2, 1)[y - 94]
        if 128 <= x < 136 and 57 <= y <= 161:
            return _brick(x - 128, y - 57, 8, 17)
        if y in (54, 55, 56) and 24 <= x < 232:
            return (1, 3, 2)[y - 54]
        if 18 <= x < 238 and 162 <= y < 227:
            if y < 169:
                return 3 if y == 167 else (1 if y == 168 else 2)
            row = (y - 169) // 19
            return _brick(x - 18 + 14 * (row % 2), y - 169, 30, 19)
        if (24 <= x < 40 or 216 <= x < 232) and 57 <= y < 162:
            return _brick(x - (24 if x < 40 else 216), y - 57, 16, 21)
        return 0

    for y in range(256):
        for x in range(256):
            tones[y * 256 + x] = background(x, y)
    return tones


def wall_tones():
    """14x64 tile-local wall patch, y=98..161 relative to a tile origin."""
    return bytearray(_brick(offset, y, 14, 16) for y in range(64) for offset in range(14))


def floor_tones():
    """256x65 global floor strip, y=162..226, independent of tile origin."""
    tones = bytearray(256 * 65)
    for y in range(162, 227):
        for x in range(256):
            if y < 169:
                tone = 3 if y == 167 else (1 if y == 168 else 2)
            else:
                tone = _brick(x + 14 * ((y - 169) // 19 % 2), y - 169, 30, 19)
            tones[(y - 162) * 256 + x] = tone
    return tones


def main():
    mask = _load_mask()
    for bank in ACTOR_BANKS:
        data = (POP / 'Images' / f'IMG.CHTAB{bank}').read_bytes()
        for image in range(1, data[0] + 1):
            for variant, kwargs, preview in (
                ('combat', {}, COMBAT_PREVIEW),
                ('walk', {'walk': True}, WALK_PREVIEW),
            ):
                if variant == 'walk' and bank not in WALK_BANKS:
                    continue
                options = dict(kwargs)
                if variant == 'combat':
                    options['lit_bottom'] = bank != '4.GD'
                grid, width, height = actor_grid(data, image, mask, **options)
                _save_indexed(ART / 'actor' / variant / bank / f'img_{image:03d}.png',
                              width, height, grid, preview)
            if bank == SWORD_BANK:
                grid, width, height = actor_grid(data, image, mask, sword=True)
                _save_indexed(ART / 'sword' / bank / f'img_{image:03d}.png',
                              width, height, grid, COMBAT_PREVIEW)

    dungeon = (POP / 'Images' / 'IMG.BGTAB1.DUN').read_bytes()
    for image in GATE_IMAGES:
        grid, width, height = gate_grid(dungeon, image)
        _save_indexed(ART / 'gate' / f'img_{image:03x}.png', width, height, grid,
                      (0x00, 0xFF))

    _save_indexed(ART / 'background' / 'base.png', 256, 256, base_tones(), COMBAT_PREVIEW, None)
    _save_indexed(ART / 'background' / 'wall.png', 14, 64, wall_tones(), COMBAT_PREVIEW, None)
    _save_indexed(ART / 'background' / 'floor.png', 256, 65, floor_tones(), COMBAT_PREVIEW, None)


if __name__ == '__main__':
    main()
