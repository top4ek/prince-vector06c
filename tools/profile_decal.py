"""Run xvfb-run -a python -m tools.profile_decal. No IRQ, EDD or scene setup.

One mapped instance per object class. Commands interleave the saved underlay
with mask and ink for this probe; their preparation is outside the timing.
"""
from pathlib import Path
from tempfile import TemporaryDirectory

from . import level1 as world
from .check_decal_masks import decal, pack, patch, pixels
from .profile_copy import HARNESS, _run, assemble


# HL walks (destination high, low, coverage, saved0, ink0, saved1, ink1).
# Zero high byte ends the stream. Clobbers A/flags, B, DE; stack balanced.
KERNEL = '''
copy_pose:
    mov a,m
    ora a
    rz
    mov d,a
    inx h
    mov e,m
    inx h
    mov a,m
    cma
    mov b,a
    inx h
    ana m
    inx h
    ora m
    stax d
    mov a,d
    sui 20h
    mov d,a
    inx h
    mov a,b
    ana m
    inx h
    ora m
    stax d
    inx h
    jmp copy_pose
'''


def cases():
    wanted = {2: 'spikes', world.UPRESS: 'opener', world.PRESS: 'sinking'}
    for room in world.load().rooms.values():
        for block in range(30):
            kind = room.kind(block)
            if kind not in wanted:
                continue
            row, col = divmod(block, 10)
            column = (world.ROOM_X + col * world.TILE_WIDTH) // 8
            top = world.ROOM_TOP + row * world.ROW_HEIGHT
            base = world._room_raster(room)
            normal, _ = patch(base, kind, column, top)
            inverse, _ = patch(bytes(c ^ 3 for c in base), kind, column, top)
            yield wanted.pop(kind), room.number, block, base, normal, inverse
            if not wanted:
                return
    raise AssertionError(f'missing mapped examples: {wanted}')


def transitions(base, normal, inverse):
    _, column, bottom, width, height, frames = world.decode_patch(normal)
    inverted = world.decode_patch(inverse)[-1]
    # Distinct guards outside the patch, including both untouched planes.
    background = bytearray(bytes(range(256)) * 128)
    targets = [background.copy() for _ in frames]
    streams = [bytearray() for _ in range(len(frames) + 1)]
    for y in range(height):
        low = bottom + y
        start = (255 - low) * world.SCREEN_SIZE + column * 8
        saved = pack(base[start:start + width * 8])
        phases = []
        for frame, other in zip(frames, inverted, strict=True):
            line = [a if a == b else None for a, b in zip(pixels(frame, y), pixels(other, y), strict=True)]
            phases.append(decal(line, 0))
        phases.append((bytes(width), bytes(2 * width)))
        for x in range(width):
            high = 0xe0 + column + x
            for p in range(2):
                index = ((high - 0x80 - p * 0x20) << 8) + low
                background[index] = saved[p * width + x]
                for target, frame in zip(targets, frames, strict=True):
                    target[index] = frame[p][x][y]
            if any(mask[x] for mask, _ in phases):
                for stream, (mask, ink) in zip(streams, phases, strict=True):
                    stream.extend((high, low, mask[x], saved[x], ink[x], saved[width + x], ink[width + x]))
    targets.append(background)
    for old, source in enumerate(targets):
        for new, stream in enumerate(streams):
            if old != new:
                yield old, new, source, stream, targets[new]


def main():
    with TemporaryDirectory() as directory:
        folder = Path(directory)
        code = assemble(folder, 'decal', HARNESS + KERNEL)
        empty = assemble(folder, 'empty', HARNESS + 'copy_pose: ret')
        rom = folder / 'probe.rom'
        overhead = _run(rom, empty, b'\0', b'', 0, bytes(0x8000), vram=bytes(0x8000))
        print(f'kernel: {len(code) - len(empty) + 1} bytes; empty harness: {overhead} cc')
        for label, room, block, base, normal, inverse in cases():
            costs = []
            for old, new, source, stream, target in transitions(base, normal, inverse):
                rom = folder / f'{label}-{old}-{new}.rom'
                cycles = _run(rom, code, stream + b'\0', b'', len(stream), target, vram=source)
                costs.append(cycles - overhead)
            print(f'{label} room {room} block {block}: {len(costs)} transitions, '
                  f'{min(costs)}..{max(costs)} cc')


if __name__ == '__main__':
    main()
