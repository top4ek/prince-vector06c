"""Host-only masked decal oracle. Run python -m tools.check_decal_masks.

Use the existing patch generators twice, on room art and its inverse. A
pixel unchanged between those outputs belongs to the object, even if black.
Compare packed writes with the original frames, not a second masked blit.
"""
from collections import Counter

from PIL import Image

from . import build
from . import level1 as world


def patch(background, kind, column, row_top):
    if kind == 2:
        return world._spike_patch(background, column, row_top), None
    return world._plate_patch(background, column, row_top + world.FLOOR_PROP_TOP,
                              opener=kind == world.UPRESS)


def pixels(frame, row):
    return bytes(sum(((plane[x // 8][row] >> (7 - x % 8)) & 1) << p
                     for p, plane in enumerate(frame))
                 for x in range(len(frame[0]) * 8))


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


def _strips(line, shift):
    """Split at destination byte pairs; only the first strip needs padding."""
    for x in range(0, shift + len(line), 16):
        yield decal(line[max(0, x - shift):x + 16 - shift], shift if not x else 0)


def _replace(screen, underlay, previous, strips, counts):
    stride = len(previous)
    for index, (mask, ink) in enumerate(strips):
        width = len(mask)
        assert width in (1, 2)
        start = index * 2
        if not any(mask) and not any(previous[start:start + width]):
            continue
        counts['two-byte strips' if width == 2 else 'one-byte tails'] += 1
        for offset, coverage in enumerate(mask):
            col = start + offset
            old = previous[col]
            for plane in range(2):
                dst = plane * stride + col
                restored = (screen[dst] & ~old) | (underlay[dst] & old)
                screen[dst] = (restored & ~coverage) | ink[plane * width + offset]
            previous[col] = coverage


def check_row(base, frames, lines, context, counts, *, first_column=0, changed_lines=None):
    for shift in range(8):
        left = bytes([1]) * shift
        right = bytes([2]) * (-(shift + len(base)) % 8)
        phases = [tuple(_strips(line, shift)) for line in lines]
        empty = tuple(_strips([None] * len(base), shift))
        old = bytearray((shift + len(base) + 7) // 8)
        screen = bytearray(pack(left + base + right))
        # Change the lower layer while covered. Its owner updates exposed pixels.
        for variant in (0, 1):
            if variant and changed_lines is not None:
                phases = [tuple(_strips(line, shift)) for line in changed_lines]
            live = bytes(c ^ (3 * variant) for c in base)
            underlay = pack(left + live + right)
            if variant:
                for i, value in enumerate(underlay):
                    covered = old[i % len(old)]
                    screen[i] = (screen[i] & covered) | (value & ~covered)
            # Re-enter with ink over the changing underlay, not a raised door.
            reentry = len(lines) - 1 if any(any(mask) for mask, _ in phases[-1]) else 0
            for phase in [*range(len(lines)), 0, None, reentry]:
                current = empty if phase is None else phases[phase]
                _replace(screen, underlay, old, current, counts)
                expected = live if phase is None else frames[variant][phase]
                if screen != pack(left + expected + right):
                    raise AssertionError((context, shift, variant, phase, screen.hex()))
                counts['row comparisons'] += 1
                counts['opaque bits beyond 16'] += sum(b.bit_count() for b in old[first_column + 2:])


def _check_exit(room, tile, base, inverse, counts):
    column = world._exit_byte_col(tile.col)
    top = world.ROOM_TOP + world.ROW_HEIGHT * tile.row + world.FLOOR_Y_SHIFT - 11
    groups = []
    for background in (base, inverse):
        patch = world._exit_patch(background, column, top)
        kind, col, bottom, width, height, frames = world.decode_patch(patch)
        if (kind, col, bottom, width, height, len(frames)) != (2, column, 256 - top - 64, 6, 64, 5):
            raise AssertionError((room.number, tile.block, 'exit geometry'))
        groups.append(frames)

    counts['arches'] += 1
    left = world.EXIT_ARCH_LEFT
    opening = height - world.EXIT_ARCH_TOP - world.EXIT_ARCH_BOTTOM
    for y in range(height):
        context = room.number, tile.block, y
        start = (255 - bottom - y) * world.SCREEN_SIZE + column * 8
        frames = [[pixels(f, y) for f in group] for group in groups]
        lines = []
        for phase, (a, b) in enumerate(zip(*frames, strict=True)):
            lift = phase * opening // (world.EXIT_FRAMES - 1)
            # Decoded columns run upwards from the threshold.
            covered = world.EXIT_ARCH_BOTTOM + lift <= y < height - world.EXIT_ARCH_TOP
            line = [None] * (width * 8)
            if covered:
                line[left:left + world.EXIT_DOOR_WIDTH] = a[left:left + world.EXIT_DOOR_WIDTH]
            if any((c == d) != (ink is not None) for c, d, ink in zip(a, b, line, strict=True)):
                raise AssertionError((context, phase, 'exit coverage'))
            lines.append(line)
        check_row(base[start:start + width * 8], frames, lines, context, counts,
                  first_column=left // 8)


def _check_gates(level):
    counts = Counter()
    for room in level.rooms.values():
        views = [(g.block, 1 + 3 * (g.col + 1), g.initially_open) for g in room.gates]
        if room.left:
            views.extend((g.row * 10, 1, g.initially_open)
                         for g in level.rooms[room.left].gates if g.col == 9)
        if not views:
            continue
        patches = level.room_patches(room.number)
        raster = world._room_raster(room)
        for block, column, initially_open in views:
            key = room.number, block
            kind, col, bottom, width, height, phases = world.decode_patch(patches[key])
            view = {1: 'left seam', 31: 'right seam'}.get(column, 'interior')
            span = 21 if view == 'interior' else 8
            top = world.ROOM_TOP + block // 10 * world.ROW_HEIGHT
            if (kind, col, bottom, width, height, len(phases)) != (
                    1, column, 256 - top - world.GATE_HEIGHT, (span + 7) // 8, world.GATE_HEIGHT, 8):
                raise AssertionError((key, 'gate geometry'))
            counts[view] += 1
            for y in range(height):
                # Packed columns run bottom first. Read the room, not the open phase:
                # a baked-in bar could otherwise pass every restore comparison.
                start = (top + height - 1 - y) * world.SCREEN_SIZE + column * 8
                base = raster[start:start + width * 8]
                if view != 'interior':
                    base = bytes([raster[start - 1]]) * span
                elif not initially_open:
                    # The corridor continues beyond the eight-pixel post.
                    base = bytes([raster[start + span + 8]]) * span + base[span:]
                colors = [pixels(frame[:2], y) for frame in phases]
                counts['phase rows'] += len(phases)
                lines, changed = [], []
                for phase, frame in enumerate(phases):
                    source = height - 1 - y + 10 * phase
                    mask = pixels(frame[2:], y)
                    for x, bit in enumerate(mask):
                        covered = (phase < 7 and source < height and x < span
                                   and (x % 4 < 2 or source % 8 == 0))
                        if bit != covered:
                            raise AssertionError((key, phase, x, y, 'gate coverage'))
                        expected = base[x]
                        if covered:
                            expected = 3 if x % 4 == 0 and source % 8 == 0 else 2
                        if colors[phase][x] != expected:
                            raise AssertionError((key, phase, x, y, 'gate color' if covered
                                                  else 'gate underlay', expected, colors[phase][x]))
                    lines.append([c if bit else None for c, bit in zip(colors[phase], mask, strict=True)])
                    changed.append(bytes(c if bit else c ^ 3 for c, bit in zip(colors[phase], mask, strict=True)))
                check_row(base, (colors, changed), lines, (key, y), counts)
    for key in ('interior', 'left seam', 'right seam', 'opaque bits beyond 16'):
        if not counts[key]:
            raise AssertionError(f'no gate coverage for {key}')
    for key in sorted(counts):
        print(f'gate {key}: {counts[key]}')


def _check_flasks(level):
    """world_flask_sprite_draw only inks black destinations; erase clears all ink bits."""
    counts = Counter()
    flasks, locations, planes = build._flask_tables(level)
    with Image.open(build.ART / 'dungeon' / 'flask.png') as sprite:
        rows = sprite.tobytes()
    if len(planes) * 4 != len(rows):
        raise AssertionError('flask height')
    for tile, address in zip(flasks, locations, strict=True):
        room = level.rooms[tile.room]
        art = bytearray(world._room_raster(room))
        world._erase_baked_flasks(art, room)
        x = world.ROOM_X + (tile.col + 1) * world.TILE_WIDTH - 8
        bottom = world.ROOM_TOP + tile.row * world.ROW_HEIGHT + world.LANDING_Y
        if address != 0xc000 + (x // 8) * 256 + 255 - bottom:
            raise AssertionError((tile, 'flask placement'))
        counts['pickups'] += 1
        for y in range(len(planes) // 2):
            context = tile.room, tile.block, y
            start = (bottom - y) * world.SCREEN_SIZE + x
            base = bytes(art[start:start + 8])
            end = len(rows) - y * 8
            ink = rows[end - 8:end]
            lo, hi = planes[2*y:2*y + 2]
            if pack(ink) != bytes((lo, hi)):
                raise AssertionError((context, 'flask planes'))
            frames, masks = [], []
            for live in (base, bytes(c ^ 3 for c in base)):
                a, b = pack(live)
                free = ~(a | b)
                drawn = a | (lo & free), b | (hi & free)
                visible = bytes(bg or c for bg, c in zip(live, ink, strict=True))
                if pack(visible) != bytes(drawn):
                    raise AssertionError((context, 'flask draw'))
                # Production erase is not a restore on non-black backgrounds.
                erased = bytes(v & ~(lo | hi) for v in drawn)
                layer = 'inverted' if frames else 'room'
                counts[f'{layer} erase pixel differences'] += (
                    (erased[0] ^ a) | (erased[1] ^ b)).bit_count()
                frames.append([visible, live])
                masks.append([[c if c and not bg else None for bg, c in zip(live, ink)],
                              [None] * 8])
            check_row(base, frames, masks[0], context, counts, changed_lines=masks[1])
            counts['ink pixels'] += (lo | hi).bit_count()
    if not counts['ink pixels'] or counts['opaque bits beyond 16']:
        raise AssertionError(('flask coverage', counts))
    for key in sorted(counts):
        print(f'flask {key}: {counts[key]}')


def _check_swords(level):
    """Only visible differences are recoverable from baked art, not same-color ink."""
    counts = Counter()
    for room in level.rooms.values():
        if not room.swords:
            continue
        art = world._room_raster(room)
        patches = level.room_patches(room.number)
        for tile in room.swords:
            key = room.number, tile.block
            kind, col, bottom, width, height, phases = world.decode_patch(patches[key])
            x = world.ROOM_X + tile.col * world.TILE_WIDTH
            landing = world.ROOM_TOP + tile.row * world.ROW_HEIGHT + world.LANDING_Y
            if (kind, col * 8, bottom, width, height, len(phases)) != (
                    3, x, 256 - landing - 6, 4, 18, 2):
                raise AssertionError((key, 'sword geometry'))
            floor = (landing - 1) * world.SCREEN_SIZE + x
            columns = set()
            for y in range(height):
                row = 255 - bottom - y
                start = row * world.SCREEN_SIZE + x
                present = art[start:start + width * 8]
                clear = present
                if landing <= row < landing + 4:
                    clear = art[floor:floor + world.TILE_WIDTH] + present[world.TILE_WIDTH:]
                colors = [pixels(frame, y) for frame in phases]
                if colors != [present, clear]:
                    raise AssertionError((key, row, 'sword pickup or adjacent decoration'))
                ink = [c if c != bg else None for c, bg in zip(present, clear, strict=True)]
                visible = [i for i, c in enumerate(ink) if c is not None]
                columns.update(visible)
                counts['visible pixels'] += len(visible)
                changed = [bytes(c if c != bg else bg ^ 3
                                 for c, bg in zip(frame, clear, strict=True)) for frame in colors]
                check_row(clear, (colors, changed), [ink, [None] * len(clear)], (key, row), counts)
            if not columns:
                raise AssertionError((key, 'missing sword'))
            counts['pickups'] += 1
            counts['span over 16 pixels'] += max(columns) - min(columns) + 1 > 16
    if not counts['pickups']:
        raise AssertionError('no sword coverage')
    for key in sorted(counts):
        print(f'sword {key}: {counts[key]}')


def _check_debris(level):
    """Compare the last board and settled shaft against both lower layers."""
    counts = Counter()
    width = world.TILE_WIDTH
    board = world._loose_board_pixels()
    for room in level.rooms.values():
        patches = level.room_patches(room.number)
        art = bytearray(world._room_raster(room))
        world._erase_baked_flasks(art, room)
        for tile in room.loose:
            top = world.ROOM_TOP + tile.row * world.ROW_HEIGHT + world.FLOOR_PROP_TOP
            for row in range(top, top + world.FLOOR_PROP_THICKNESS):
                start = row * world.SCREEN_SIZE + world.ROOM_X + tile.col * width
                art[start:start + width] = bytes(width)
        inverse = art.translate(bytes.maketrans(bytes(range(4)), bytes((3, 2, 1, 0))))
        for key, data in patches.items():
            if data[1] != 4:
                continue
            incoming = len(key) == 3
            source = level.rooms[key[-2]]
            tile = next(t for t in source.loose if t.block == key[-1])
            if incoming:
                support = next(r for r in range(3)
                               if room.kind(10 * r + tile.col) not in (world.SPACE, 20))
                rest = support * world.ROW_HEIGHT + world.LANDING_Y - world.LOOSE_BOARD_ROWS
                alternate = world._incoming_loose_patch(inverse, tile, support, [rest])
                counts['incoming'] += 1
            else:
                support = world._loose_support_row(room, tile)
                rest = (world.STATUS_TOP if support is None else
                        support * world.ROW_HEIGHT + world.LANDING_Y - world.LOOSE_BOARD_ROWS)
                alternate = world._loose_patch(inverse, bytearray(len(art)), room, tile,
                                               bytes(width * world.FLOOR_PROP_THICKNESS), [rest])
                counts['outgoing' if support is None else 'local'] += 1
            surface = (world.STATUS_TOP if support is None else
                       world.ROOM_TOP + support * world.ROW_HEIGHT + world.LANDING_Y)
            x = world.ROOM_X + tile.col * width
            top = (surface - world.LOOSE_BOARD_ROWS if incoming else
                   world.ROOM_TOP + tile.row * world.ROW_HEIGHT + world.FLOOR_PROP_TOP - 1)
            variants = []
            for patch_data in (data, alternate):
                _, col, _, columns, _, phases = world.decode_patch(patch_data)
                last, settled = phases[-1], phases[world.LOOSE_HOLE_FRAME]
                if (col * 8, columns * 8, last[0], settled[:2]) != (
                        x, width, 256 - surface, (256 - surface, surface - top)):
                    raise AssertionError((key, 'debris geometry'))
                variants.append((last[2], settled[2]))
            for y in range(surface - top):
                start = (surface - 1 - y) * world.SCREEN_SIZE + x
                base = bytes(art[start:start + width])
                settled = [pixels(frame, y) for _, frame in variants]
                ink = [a if a == b else None for a, b in zip(*settled, strict=True)]
                expected = [None] * width
                if support is not None and y < 2:
                    first = 2 if incoming or y == 0 else 1
                    for dx in range(first, width - int(incoming), 3 + y):
                        expected[dx] = 2 + y
                if ink != expected:
                    raise AssertionError((key, y, 'fragment mask or color'))
                counts['fragment pixels'] += sum(c is not None for c in ink)
                counts['same-color pixels'] += sum(c == bg for c, bg in zip(ink, base))
                counts['fragment pixels beyond 16'] += sum(c is not None for c in ink[16:])
                if support is not None and y < world.LOOSE_BOARD_ROWS:
                    offset = (world.LOOSE_BOARD_ROWS - 1 - y) * width
                    plank = board[offset:offset + width]
                    rows = [[bg, pixels(last, y), result]
                            for bg, (last, _), result in zip(
                                (base, inverse[start:start + width]), variants, settled, strict=True)]
                    mask = [tone or None for tone in plank]
                    for bg, actual, _ in rows:
                        if actual != bytes(t or b for t, b in zip(plank, bg, strict=True)):
                            raise AssertionError((key, y, 'last plank'))
                    check_row(base, rows, [[None] * width, mask, ink], (key, y), counts)
                elif settled != [base, bytes(inverse[start:start + width])]:
                    raise AssertionError((key, y, 'shaft restoration'))
    for label in ('incoming', 'outgoing', 'local', 'fragment pixels beyond 16'):
        if not counts[label]:
            raise AssertionError(f'no debris coverage for {label}')
    for label in sorted(counts):
        print(f'debris {label}: {counts[label]}')


def _check_payload(stored, width, groups, rows, context):
    """Restore from a compact snapshot while the underlying layer stays fixed."""
    offset = saved_bytes = 0
    for y, row in enumerate(rows):
        phases = []
        for _ in groups[0]:
            mask = stored[offset:offset + width]
            ink = stored[offset + width:offset + 3 * width]
            if any(value & ~mask[i % width] for i, value in enumerate(ink)):
                raise AssertionError((context, y, 'ink outside coverage'))
            phases.append((mask, ink))
            offset += 3 * width
        phases.append((bytes(width), bytes(2 * width)))  # absent
        # Rescan pooled masks in row order: no separate selection table.
        selected = [i for i in range(2 * width) if any(mask[i % width] for mask, _ in phases)]
        saved_bytes += len(selected)
        for variant, frames in enumerate(groups):
            base = pack(bytes(c ^ (3 * variant) for c in row))
            saved = bytes(base[i] for i in selected)
            expected = [bytes(col[y] for plane in frame for col in plane) for frame in frames]
            expected.append(base)
            for old, source in enumerate(expected):
                for new, (mask, ink) in enumerate(phases):
                    screen = bytearray(source)
                    for i, value in zip(selected, saved, strict=True):
                        screen[i] = (value & ~mask[i % width]) | ink[i]
                    if screen != expected[new]:
                        raise AssertionError((context, variant, old, new, y, screen.hex()))
    assert offset == len(stored)
    return saved_bytes


def main():
    counts = Counter()
    exits = Counter()
    pool = {}
    sizes = Counter()
    level = world.load()
    _check_gates(level)
    _check_swords(level)
    _check_flasks(level)
    _check_debris(level)
    for room in level.rooms.values():
        blocks = [b for b in range(30) if room.kind(b) in (2, world.DPRESS, world.PRESS, world.UPRESS)]
        doors = [tile for tile in room.exits if tile.kind == world.EXIT]
        if not blocks and not doors:
            continue
        base = world._room_raster(room)
        inverse = bytes(c ^ 3 for c in base)
        for tile in doors:
            _check_exit(room, tile, base, inverse, exits)
        local = set()
        room_saved = room_full = 0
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
            payload = bytearray()
            rows = []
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
                    coverage, ink = decal(line, 0)
                    payload.extend(coverage)
                    payload.extend(ink)
                rows.append(base[start:start + world.TILE_WIDTH])
                check_row(rows[-1], frames, lines, context, counts)
            data = bytes(payload)
            key = label, width, height, data
            stored = pool.setdefault(key, data)
            room_saved += _check_payload(stored, width, (normal_frames, inverse_frames),
                                         rows, (room.number, block))
            room_full += 2 * width * height
            sizes['phase transitions including absence'] += 2 * (len(normal_frames) + 1) ** 2
            if key not in local:
                local.add(key)
                sizes['room-local bytes'] += len(data)
            sizes['per-instance bytes'] += len(data)
            sizes['two-plane bytes'] += 2 * width * height * len(normal_frames)
            sizes['16-bit reference bytes'] += 2
        for layout, size in (('selected', room_saved), ('full', room_full)):
            sizes[f'level {layout} underlay bytes'] += size
            peak = f'peak room {layout} underlay bytes'
            sizes[peak] = max(sizes[peak], size)
    sizes['additional selection bytes (rescan masks)'] = 0
    sizes['level-wide bytes'] = sum(map(len, pool.values()))
    sizes['unique phase sets'] = len(pool)
    for key in sorted(sizes):
        print(f'plate/spike {key}: {sizes[key]}')
    for key in ('spikes', 'opener', 'sinking', 'opaque bits beyond 16',
                'two-byte strips', 'one-byte tails'):
        if not counts[key]:
            raise AssertionError(f'no coverage for {key}')
    # Black and holes swap sides at the strip seam. Keep synthetic counts separate.
    prefix = bytes([3]) * 15
    check_row(prefix + b'\x03\x03',
              [[prefix + b'\x00\x03', prefix + b'\x03\x00'],
               [bytes(17), bytes(17)]],
              [[None] * 15 + [0, None], [None] * 15 + [None, 0]], 'black', Counter())
    for key in sorted(counts):
        print(f'{key}: {counts[key]}')
    if not exits['opaque bits beyond 16']:
        raise AssertionError('no wide exit slab coverage')
    for key in sorted(exits):
        print(f'exit {key}: {exits[key]}')


if __name__ == '__main__':
    main()
