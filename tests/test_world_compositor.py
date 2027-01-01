"""Layered moving-object compositor proof on the built disk.

Run with ``python -m tests.test_world_compositor [boots.bin]`` after building.
The scene is room 5: gate (5,5) animates while the raised button (5,6)
overlaps its projected bar strip.  The check proves old-footprint
restoration, current-underlay restoration when the button sinks, static
neighbours outside the tile, and actor occlusion by opaque gate bars.
"""

import re
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import msgpack

from tests.room_entry import enter_room_5


def check_generated_overlaps():
    """The overlap strips must come from patch geometry, masks and state maps."""
    from tools import build
    from tools import level1

    level = level1.load()
    assets = level.room_assets()
    patches = {key: patch for asset in assets.values()
               for key, patch in asset.patches.items()
               if level.rooms[key[0]].kind(key[1]) != 17}
    decorated, descriptors = build._prepare_world_overlaps(level, assets, patches)
    assert descriptors, 'no overlapping patch pair was discovered from rectangles'
    assert all(decorated[key][0] & 0x80 for key, _ in descriptors), \
        'overlapping assets lack generated descriptor markers'
    pair_keys = [key for key, _ in descriptors]
    assert len(pair_keys) == 2, pair_keys
    gates, loose, plates, spikes = build._world_selector_maps(level, patches)
    for index, (key, trailer_offset) in enumerate(descriptors):
        other = pair_keys[1] if key == pair_keys[0] else pair_keys[0]
        assert decorated[key][0] & 0x7e == index * 2
        assert decorated[key][0] & 1 == patches[key][0] & 1
        blob = decorated[key]
        assert blob[trailer_offset] == build._world_patch_selector(
            other, patches[other], level, gates, loose, plates, spikes)
        offset = int.from_bytes(blob[trailer_offset + 1:trailer_offset + 3], 'little')
        correction = blob[offset:]
        assert correction[0] == 2 and correction[2] == max(
            level1.decode_patch(patches[key])[1], level1.decode_patch(patches[other])[1])

    def correction_rect(patch_map, descriptor_list, key):
        blob = patch_map[key]
        index = [item_key for item_key, _ in descriptor_list].index(key)
        trailer = descriptor_list[index][1]
        offset = int.from_bytes(blob[trailer + 1:trailer + 3], 'little')
        return blob[offset + 7], blob[offset + 8]

    # Moving the patch rectangle changes the generated intersection strip.
    shifted_key = next(key for key in pair_keys
                       if patches[key][0] != 2 and patches[key][3] + patches[key][5] < 256)
    shifted = dict(patches)
    moved = bytearray(patches[shifted_key])
    moved[3] += 1
    shifted[shifted_key] = bytes(moved)
    decorated_shift, descriptors_shift = build._prepare_world_overlaps(level, assets, shifted)
    assert [key for key, _ in descriptors_shift] == pair_keys
    assert correction_rect(decorated_shift, descriptors_shift, shifted_key) != \
        correction_rect(decorated, descriptors, shifted_key), \
        'moving a patch did not update the generated intersection strip'

    # Re-encoding an opaque layer pixel from the artwork changes generated strips.
    art_key = next(key for key in pair_keys
                   if assets[key[0]].masks.get(key) is not None)
    bc, width, layers = build._patch_layer_frames(
        patches[art_key], assets[art_key[0]].masks[art_key])
    strip_top, strip_height = correction_rect(decorated, descriptors, art_key)
    edited_frames = []
    edited = False
    for top, height, tones, alpha in layers:
        rows = [bytearray(row) for row in tones]
        if not edited:
            for row in range(height):
                if not strip_top <= top + row < strip_top + strip_height:
                    continue
                for x in range(width * 8):
                    if alpha[row][x]:
                        rows[row][x] = (rows[row][x] + 1) & 3
                        edited = True
                        break
                if edited:
                    break
        edited_frames.append((top, height, rows))
    assert edited, 'overlap layer had no opaque pixels'
    encoded = build._encode_overlap_patch(bc, width, edited_frames)
    recoloured = dict(patches)
    recoloured[art_key] = bytes((encoded[0], patches[art_key][1])) + encoded[2:]
    decorated_art, descriptors_art = build._prepare_world_overlaps(level, assets, recoloured)
    assert [key for key, _ in descriptors_art] == pair_keys
    # The input stream itself changed; only compare appended corrections.
    def strips(blobs, entries, key):
        blob = blobs[key]
        trailer = dict(entries)[key]
        return blob[int.from_bytes(blob[trailer + 1:trailer + 3], 'little'):]

    for key in pair_keys:
        assert strips(decorated_art, descriptors_art, key) != strips(decorated, descriptors, key), key

    # A moving layer misses its neighbour in frame zero, then intersects.
    # Selecting from either direction must retain the empty frame slot.
    moving = bytearray(recoloured[art_key])
    moving[7] = 0
    mixed, entries = build._prepare_world_overlaps(
        level, assets, {**patches, art_key: bytes(moving)})
    other, = (key for key in pair_keys if key != art_key)
    assert correction_rect(mixed, entries, art_key) == (0, 0)
    assert not mixed[art_key][0] & 1
    stream = strips(mixed, entries, other)
    assert stream[7:9] == bytes(2)
    assert stream[9:11] == bytes((strip_top, strip_height))

    # Duplicate the upper rectangle so the lower patch needs two neighbours.
    lower, upper = pair_keys
    third = (lower[0], next(i for i in range(30) if (lower[0], i) not in patches))
    try:
        build._prepare_world_overlaps(level, assets, {
            lower: patches[lower], upper: patches[upper], third: patches[upper]})
    except SystemExit as error:
        assert str(error) == f'Patch {lower} overlaps more than one neighbour', error
    else:
        raise AssertionError('multi-neighbour overlap was silently accepted')
    print('Compositor generation: geometry, selectors, art and multi-overlap rejection: OK')


def run(proc, port):
    deadline = time.monotonic() + 5
    while True:
        try:
            sock = socket.create_connection(('127.0.0.1', port), timeout=1)
            break
        except OSError:
            if proc.poll() is not None or time.monotonic() >= deadline:
                raise
            time.sleep(.025)
    sock.settimeout(20)
    with sock, sock.makefile('rb') as stream:
        listing = Path('build/prototype.lst').read_text()
        labels = {name: int(addr, 16) for addr, name in re.findall(
            r'^([0-9a-f]{4})\s+(?:[0-9a-f]{2}\s+)+[^\n]*?\b(\w+):', listing,
            re.M | re.I)}

        def cmd(number, **data):
            payload = msgpack.packb({'cmd': number, 'data': data})
            sock.sendall(struct.pack('<I', len(payload)) + payload)
            size, = struct.unpack('<I', stream.read(4))
            reply = msgpack.unpackb(stream.read(size))
            assert reply['ok'], reply
            return reply.get('data', {})

        def frames(count):
            cmd(50, maxFrames=count, maxCycles=0, haltExit=False)

        def symbol(name):
            if name in labels:
                return labels[name]
            match = re.search(
                rf'^\s*[0-9a-f]{{4}}\s+[12]1 ([0-9a-f]{{2}}) ([0-9a-f]{{2}})'
                rf'.*\b(?:lxi|LXI) [dh],{name}\b', listing, re.M | re.I)
            if match is None:
                raise KeyError(name)
            return int(match[2], 16) << 8 | int(match[1], 16)

        def read(name):
            return cmd(93, addr=symbol(name), len=1)['data'][0]

        def write(name, values):
            cmd(42, addr=symbol(name), data=list(values))

        def frame():
            reply = cmd(-3)
            assert (reply['width'], reply['height']) == (512, 256)
            pixels = reply['pixels']
            out = []
            for y in range(256):
                row = []
                base = y * 512 * 4
                for x in range(256):
                    i = base + x * 8
                    row.append((pixels[i], pixels[i + 1], pixels[i + 2]))
                out.append(row)
            return out

        def region(image, x0, y0, x1, y1):
            return tuple(image[y][x] for y in range(y0, y1)
                         for x in range(x0, x1))

        def place(x):
            write('placement_dx', [((x - 159) % 256)])

        cmd(2)
        frames(140)
        cmd(6)
        frames(400)
        try:
            enter_room_5(cmd, frames, labels, listing)
            place(50)
            write('walk_direction', [4])
            frames(600)  # Let the gate close after landing on its opener.
            base = frame()

            # Pixels outside the overlapping gate/plate columns belong to
            # the neighbouring stonework and must stay untouched all cycle.
            neighbour = region(base, 176, 60, 200, 76)
            # Raised plate has a bright lip, then walking surface and seam.
            assert base[65][160] != base[66][160] or base[66][160] != base[67][160]

            # Plate (5,4) opens gate (5,5) while the raised plate (5,6)
            # overlaps the bottom of the gate's projected strip.
            place(112)
            frames(60)
            opened = frame()
            assert region(opened, 176, 60, 200, 76) == neighbour
            # Outside the sloped tread the moving gate remains visible.
            for y, left in enumerate((157, 156, 155, 154, 154, 154), 65):
                assert opened[y][left:left + 17] == base[y][left:left + 17], \
                    'gate animation disturbed the raised neighbouring plate'
            raised_lip = region(opened, 155, 65, 159, 68)
            joint = region(opened, 152, 65, 154, 71)
            assert region(opened, 152, 20, 173, 62) != region(base, 152, 20, 173, 62), \
                'gate did not visibly open'

            # Stand on the opener plate (5,6): its raised slab disappears and
            # must reveal the current (open) gate underlay, not baked bars.
            place(168)
            frames(20)
            pressed = frame()
            assert region(pressed, 176, 60, 200, 76) == neighbour
            # The inset lip disappears, but the left joint stays put.
            assert region(pressed, 155, 65, 159, 68) != raised_lip
            assert region(pressed, 152, 65, 154, 71) == joint

            # Leave the opener: the slab returns over the same open underlay.
            place(140)
            frames(100)
            released = frame()
            assert region(released, 176, 60, 200, 76) == neighbour
            assert region(released, 165, 65, 176, 71) == region(opened, 165, 65, 176, 71)

            # Far side of the room, let the gate close: full region must
            # return exactly to the starting composite (no past footprint).
            place(50)
            frames(600)
            restored = frame()
            assert region(restored, 148, 60, 200, 80) == region(base, 148, 60, 200, 80), \
                'cycle did not restore the old object footprint'

            # Actor overlap with the closed gate: opaque bars stay bar
            # pixels while the actor remains visible through the openings.
            place(168)
            frames(40)
            overlap = frame()
            covered_changes = open_changes = 0
            for y in range(16, 64):
                for x in range(8):
                    if region(overlap, 152 + x, y, 153 + x, y + 1) == \
                            region(restored, 152 + x, y, 153 + x, y + 1):
                        continue
                    if x % 4 < 2 or y % 8 == 0:
                        covered_changes += 1
                    else:
                        open_changes += 1
            assert covered_changes == 0, f'actor painted over {covered_changes} bar pixels'
            assert open_changes > 10, 'gate bars hid the actor through the openings'
        finally:
            cmd(4)


if __name__ == '__main__':
    check_generated_overlaps()
    boot = sys.argv[1] if len(sys.argv) > 1 else '/usr/share/v6emul/boot/boots.bin'
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    with subprocess.Popen(['v6emul', '--boot-rom', boot, '-fdd', 'prince.fdd',
                           '--fdd-autoboot', '--serve', '--tcp-port', str(port),
                           '--frame-mode', 'borderless'],
                          stdout=subprocess.DEVNULL) as proc:
        try:
            run(proc, port)
        finally:
            if proc.poll() is None:
                proc.terminate()
    print('Compositor: footprint restore, current underlay, static neighbours, actor overlap: OK')
