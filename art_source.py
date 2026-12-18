"""Convert editable PNG artwork to sprite pixels and packed Vector graphics.

``export_art.py`` records the Apple II extraction; the build never runs it.

PNG palette index is the renderer's two-plane colour mask:
``0 = transparent, 1 = plane 0, 2 = plane 1, 3 = both planes``.
For sprite sheets the RGB preview mirrors the hardware palette bytes from
``prototype.asm``; only the index is meaningful to the build.
"""
from functools import lru_cache
import itertools
from pathlib import Path

from PIL import Image

ART = Path(__file__).resolve().parent / 'art'
COMBAT_PREVIEW = (0x00, 0x52, 0xFF, 0xA7)
WALK_PREVIEW = (0x00, 0x65, 0xFF, 0xA7)
GATE_PREVIEW = (0x00, 0xFF)
BLOCKED_TONES = (7, 9, 12, 13, 18, 20)


def _nearest(rgb, palette):
    return min(range(len(palette)), key=lambda i: sum((a - b) ** 2 for a, b in zip(rgb, palette[i])))


def _read_sprite(path, preview):
    """Return (width, height, palette indices); transparent pixels stay 0."""
    image = Image.open(path)
    if image.mode == 'P':
        return image.size, bytes(image.getdata())
    rgba = image.convert('RGBA')
    raw = rgba.tobytes()
    palette = [(value, value, value) for value in preview[1:]]
    indices = bytearray(rgba.width * rgba.height)
    for i in range(len(indices)):
        red, green, blue, alpha = raw[4 * i:4 * i + 4]
        if alpha >= 128:
            indices[i] = 1 + _nearest((red, green, blue), palette)
    return rgba.size, bytes(indices)


def _read_tones(path, preview):
    """Return (width, height, tone indices); every pixel is opaque."""
    image = Image.open(path)
    if image.mode == 'P':
        return image.size, bytes(image.getdata())
    rgba = image.convert('RGBA')
    raw = rgba.tobytes()
    palette = [(value, value, value) for value in preview]
    indices = bytearray(rgba.width * rgba.height)
    for i in range(len(indices)):
        red, green, blue, _ = raw[4 * i:4 * i + 4]
        indices[i] = _nearest((red, green, blue), palette)
    return rgba.size, bytes(indices)


@lru_cache(maxsize=None)
def _actor_points(variant, bank, image):
    if variant == 'sword':
        path = ART / 'sword' / bank / f'img_{image:03d}.png'
        preview = COMBAT_PREVIEW
    elif variant == 'guard':
        # MS-DOS GUARD.DAT body frames: resource 753 carries CHTAB4.GD image 1,
        # so the 32 Apple II guard images map onto resources 753..784.  Their
        # 16 DOS palette indices were quantized to the mask as
        # (0,1,3,2,1,3,3,2,1,3,1,3,1,1,3,2): 1 dark, 2 white, 3 mid.
        path = ART / 'guard' / f'img_{752 + image:03d}.png'
        preview = COMBAT_PREVIEW
    else:
        preview = WALK_PREVIEW if variant == 'walk' else COMBAT_PREVIEW
        path = ART / 'actor' / variant / bank / f'img_{image:03d}.png'
    (width, height), data = _read_sprite(path, preview)
    if variant == 'guard':
        # DOS PNGs are screen-order; actor strips count up from the feet.
        return tuple((index % width, height - 1 - index // width, color)
                     for index, color in enumerate(data) if color)
    return tuple((index % width, index // width, color)
                 for index, color in enumerate(data) if color)


def actor_pixels(bank, image, anchor, bottom, direction, sword=False, walk=False):
    """Screen pixels for one CHTAB image, matching the old ``pixels()`` helper.

    ``bank`` is a CHTAB suffix (``'1'``, ``'2'``, ``'3'``, ``'5'``, ``'7'``,
    ``'4.GD'``).  ``'4.GD'`` is the enemy body, which ``art/guard/`` supplies
    from the MS-DOS resource file instead of the Apple II guard conversion.
    The PNG stores source dots left-to-right and scanlines top-to-bottom;
    ``direction`` reproduces the Apple II mirroring just like the original code.
    """
    if sword:
        variant = 'sword'
    elif bank == '4.GD':
        variant = 'guard'
    elif walk:
        variant = 'walk'
    else:
        variant = 'combat'
    points = _actor_points(variant, bank, image)
    art = {}
    if direction < 0:
        for offset, row, color in points:
            art[(anchor + offset, bottom - row)] = color
    else:
        for offset, row, color in points:
            art[(anchor - 1 - offset, bottom - row)] = color
    return art


@lru_cache(maxsize=None)
def gate_rows(image):
    """Portcullis source rows for one BGTAB1.DUN image, as 3-byte columns."""
    (width, height), data = _read_sprite(
        ART / 'gate' / f'img_{image:03x}.png', GATE_PREVIEW)
    assert width == 21
    rows = []
    for row in range(height):
        bits = 0
        for column in range(21):
            if data[row * 21 + column]:
                bits |= 1 << column
        rows.append(int(f'{bits:021b}'[::-1], 2).to_bytes(3, 'big'))
    return tuple(rows)


def gate_frames(lift_step, gate_height=62):
    """Exact bytes for gate.bin: sixteen frames, three columns each."""
    bottom = gate_rows(0x44)
    middle = gate_rows(0x37)
    assert len(bottom) == 10 and len(middle) == 8
    frames = bytearray()
    for step in range(16):
        lift = lift_step * step
        repeats, partial = divmod(max(0, gate_height - lift - len(bottom)), len(middle))
        top = list(gate_rows(0x3F - partial)) if partial else []
        frame = ([bytes(3)] * lift + list(bottom) + list(middle) * repeats + top)[:gate_height]
        assert len(frame) == gate_height
        frames.extend(itertools.chain.from_iterable(zip(*frame, strict=True)))
    return bytes(frames)


def health_markers():
    """Two planes per scanline, bottom first; spent then full for each side."""
    (width, height), tones = _read_tones(ART / 'hud' / 'health.png', COMBAT_PREVIEW)
    if (width, height) != (32, 7):
        raise ValueError('art/hud/health.png must contain four 8×7 markers in a row')
    return bytes(sum(((tones[y * width + x + bit] >> plane) & 1) << (7 - bit)
                     for bit in range(8))
                 for x in range(0, width, 8) for y in range(height - 1, -1, -1)
                 for plane in range(2))


@lru_cache(maxsize=None)
def base_tones():
    _, data = _read_tones(ART / 'background' / 'base.png', COMBAT_PREVIEW)
    assert len(data) == 256 * 256
    return data


@lru_cache(maxsize=None)
def wall_tones():
    (width, height), data = _read_tones(ART / 'background' / 'wall.png', COMBAT_PREVIEW)
    assert width == 14 and height == 64
    return data


@lru_cache(maxsize=None)
def floor_tones():
    (width, height), data = _read_tones(ART / 'background' / 'floor.png', COMBAT_PREVIEW)
    assert width == 256 and height == 65
    return data


def background_tones(tiles, tile_origin, tile_width, *, dungeon_row=False):
    """Assemble the 256x256 tone raster that ``encode_background`` compresses."""
    if not dungeon_row:
        return base_tones()
    tones = bytearray(256 * 256)
    wall, floor = wall_tones(), floor_tones()
    for index, kind in enumerate(tiles):
        for offset in range(tile_width):
            x = tile_origin + index * tile_width + offset
            if not 0 <= x < 256:
                continue
            if kind in BLOCKED_TONES:
                for y in range(64):
                    tones[(98 + y) * 256 + x] = wall[y * 14 + offset % 14]
            if 0 < kind < 26:
                for y in range(65):
                    tones[(162 + y) * 256 + x] = floor[y * 256 + x]
    return bytes(tones)


def encode_background(tiles, tile_origin, tile_width, *, dungeon_row=False):
    """Run-length background bytes; same output as build.py's old function."""
    tones = background_tones(tiles, tile_origin, tile_width, dungeon_row=dungeon_row)
    video = (sum(((tones[col * 8 + bit + y * 256] >> plane) & 1) << (7 - bit)
                 for bit in range(8))
             for plane in range(2) for col in range(32) for y in reversed(range(256)))
    encoded = bytearray()
    for value, run in itertools.groupby(video):
        size = sum(1 for _ in run)
        for offset in range(0, size, 256):
            encoded.extend((min(size - offset, 256) & 255, value))
    return bytes(encoded)
