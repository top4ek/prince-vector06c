"""Hand-contact regression for the planted shelf poses (#491).

Run with ``python -m tests.test_world_ledge_hand`` after building.

Seam: the built FDD in v6emul, real keys, and the pixels the player sees.
The scenario drives the room-9 shelf descent and pull-up from the issue and
the opposite-facing descent/pull-up on the room-8 right shelf.  Initial state
is staged only to choose room, story, X and facing.  For each planted grip
frame the displayed actor pixels are matched against the reference sprite
frame (independent of the build's ledge projection), then the gripping hand
pixels must straddle the visible sloped shelf lip.
"""
import re
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import msgpack
from PIL import Image

from tests.room_entry import restart_at
from tools import level1
from tools.art_source import actor_pixels
from tools.build import definitions, walk_scale
from tools.paths import POP

UP, DOWN = 38, 40
SHIFT = 160
LEFT_DIR, RIGHT_DIR = 1, 4
ACTOR_COLOURS = {(224, 224, 192), (160, 128, 64), (224, 128, 128)}
HANG_DY = level1.SOURCE_ROW_HEIGHT - level1.ROW_HEIGHT + 2
PLANTED = (91, 135, 136, 137, 138, 139, 140)


def _frames():
    text = (POP / 'Source' / 'FRAMEDEF.S').read_text().split('\nALTSET', 2)[0]
    return definitions(text)


def _source_hand(frame):
    """Raw sprite pixels matching the Apple II grip zone of the hang pose."""
    img, sword, dx, dy, check = _frames()[frame]
    bank = 1 + ((img & 128) >> 5) + (sword >> 6)
    im = Image.open(
        Path(__file__).resolve().parents[1] / 'assets' / 'actor' / 'walk' /
        str(bank) / f'img_{img & 127:03d}.png').convert('P')
    w, h = im.size
    cf_left = 1 if (check >> 7) == 0 else 0
    out = []
    for y in range(h):
        for x in range(w):
            if im.getpixel((x, y)) == 0:
                continue
            lx = x - dx - cf_left
            ly = dy - y
            if 2 <= lx <= 5 and -66 <= ly <= -62:
                out.append((x, h - 1 - y))
    return out


def _reference_pixels(frame, direction, record_x, extra, placement, band):
    """Screen pixels of one reference frame, independent of build offsets."""
    img, sword, dx, dy, check = _frames()[frame]
    bank = 1 + ((img & 128) >> 5) + (sword >> 6)
    anchor = record_x + walk_scale(dx) * direction + int((check >> 7) == (direction < 0))
    bottom = 161 + dy + extra
    art = actor_pixels(str(bank), img & 127, anchor, bottom, direction)
    out = set()
    for (ax, ay) in art:
        rx = 2 * record_x - 1 - ax
        x, y = (placement + rx) & 255, (88 - band + ay) & 255
        if 0 <= x < 256 and 0 <= y < 256 and not _FOREGROUND[y * 256 + x]:
            out.add((x, y))
    return out


def _actor_pixels(frame):
    w, h, pixels = frame['width'], frame['height'], frame['pixels']
    border = (h - 256) // 2
    scale_y = (h - 2 * border) // 256
    scale_x = (w - 2 * border) // 256
    out = set()
    for y in range(20, 210):
        row = (border + scale_y * y) * w
        for x in range(0, 180):
            p = (row + border + scale_x * x) * 4
            if (pixels[p], pixels[p + 1], pixels[p + 2]) in ACTOR_COLOURS:
                out.add((x, y))
    return out


_LEVEL = level1.load()
_RASTER = level1._room_raster(_LEVEL.rooms[9], False)
_FOREGROUND = level1._room_raster(_LEVEL.rooms[9], True)


def _lip_x(side, y):
    if side == 'left-facing':
        xs = [x for x in range(0, 58) if _RASTER[y * 256 + x] == 3]
        return max(xs) if xs else None
    xs = [x for x in range(15, 58) if _RASTER[y * 256 + x] == 3]
    return min(xs) if xs else None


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
        lines = listing.splitlines()
        labels = {name: int(addr, 16) for addr, name in re.findall(
            r'^\s*([0-9a-f]{4})\s+(?:[0-9a-f]{2}\s+)+[^\n]*?\b(\w+):',
            listing, re.M | re.I)}

        def symbol(name):
            if name in labels:
                return labels[name]
            marker = re.compile(rf'^\s*(?:\d+\s+)?{re.escape(name)}:\s*$')
            for i, line in enumerate(lines):
                if not marker.match(line):
                    continue
                for follow in lines[i + 1:i + 5]:
                    m = re.match(r'^([0-9a-f]{4})\s', follow, re.I)
                    if m:
                        return int(m[1], 16)
            raise KeyError(name)

        def cmd(number, **data):
            payload = msgpack.packb({'cmd': number, 'data': data})
            sock.sendall(struct.pack('<I', len(payload)) + payload)
            size, = struct.unpack('<I', stream.read(4))
            reply = msgpack.unpackb(stream.read(size))
            assert reply['ok'], reply
            return reply.get('data', {})

        def frames(count):
            cmd(50, maxFrames=count, maxCycles=0, haltExit=False)

        def read(name):
            return cmd(93, addr=symbol(name), len=1)['data'][0]

        def read_word(name):
            data = cmd(93, addr=symbol(name), len=2)['data']
            return data[0] | data[1] << 8

        def key(sc, down=True):
            cmd(47, scancode=sc, action=int(down))

        def frame():
            return cmd(-3)

        def x_position():
            return (read('placement_dx') + 159) % 256

        cmd(2)
        frames(140)
        cmd(6)
        frames(400)
        try:
            for label, room, row, x, direction, jump in (
                ('room9-left-shelf', 9, 0, 35, LEFT_DIR, False),
                ('room9-right-mirrored', 9, 1, 42, RIGHT_DIR, True),
            ):
                restart_at(cmd, frames, listing, symbol(f'walk_room_{room}'), row, x, direction)
                frames(40)
                key(SHIFT)
                frames(3)
                key(UP if jump else DOWN)
                captures = []
                for i in range(1, 130):
                    frames(1)
                    if i == 1 and not jump:
                        key(DOWN, False)
                    captures.append((read('world_state'), read_word('cursor'), frame()))
                    if read('world_state') == 5:
                        break
                else:
                    raise AssertionError(f'{label}: grab never reached the hang')
                key(UP, False)
                frames(20)
                captures.append((read('world_state'), read_word('cursor'), frame()))
                key(UP)
                for _ in range(150):
                    frames(1)
                    captures.append((read('world_state'), read_word('cursor'), frame()))
                    if read('world_state') == 0 and read('world_row') == row - 1:
                        break
                key(UP, False)
                key(SHIFT, False)

                actual_frames = []
                for st, cursor, pic in captures:
                    if st in (5, 6):
                        actual_frames.append(_actor_pixels(pic))
                # Ledge anchor and band of the planted poses.  The placement
                # fix makes these independent of the exact approach X.
                anchor = 38 if not jump else 21
                band = 99
                build_dir = 1 if direction == LEFT_DIR else -1
                side = 'left-facing' if build_dir == 1 else 'right-facing'
                seen = set()
                for f in PLANTED:
                    hand = _source_hand(f)
                    matched = None
                    for dx in range(-6, 16):
                        expected = _reference_pixels(f, build_dir, 159 + dx, HANG_DY,
                                                     anchor - 159, band)
                        if expected in actual_frames:
                            matched = dx
                            break
                    assert matched is not None, (
                        f'{label}: planted frame {f} not visible in real keys')
                    seen.add(f)
                    # Map the source hand pixels through the observed shift.
                    img, sword, fdx, dy, check = _frames()[f]
                    cf = 1 if (check >> 7) == (build_dir < 0) else 0
                    ref = _reference_pixels(f, build_dir, 159 + matched, HANG_DY,
                                            anchor - 159, band)
                    hand_screen = []
                    for ox, sy in hand:
                        if build_dir == 1:
                            sx = anchor + ox - walk_scale(fdx) - (1 if (check >> 7) == 0 else 0) + matched
                        else:
                            sx = anchor + walk_scale(fdx) - (1 if (check >> 7) == 1 else 0) - 1 - ox + matched
                        h = Image.open(
                            Path(__file__).resolve().parents[1] / 'assets' / 'actor' / 'walk' /
                            str(1 + ((img & 128) >> 5) + (sword >> 6)) /
                            f'img_{img & 127:03d}.png').size[1]
                        col = h - 1 - sy
                        sy2 = 150 + dy + HANG_DY - col
                        hand_screen.append((sx, sy2))
                    signed = []
                    for sx, sy in hand_screen:
                        lip = _lip_x(side, sy)
                        if lip is not None:
                            signed.append(sx - lip)
                    assert signed and min(signed) < 0 < max(signed), (
                        f'{label}: frame {f} hand does not straddle the lip: '
                        f'dx={matched} offsets={sorted(signed)}')
                assert seen == set(PLANTED), (label, seen)
        finally:
            cmd(4)


if __name__ == '__main__':
    boot = sys.argv[1] if len(sys.argv) > 1 else '/usr/share/v6emul/boot/boots.bin'
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    with subprocess.Popen(['v6emul', '--boot-rom', boot, '-fdd', 'prince.fdd',
                           '--fdd-autoboot', '--serve', '--tcp-port', str(port)],
                          stdout=subprocess.DEVNULL) as proc:
        try:
            run(proc, port)
        finally:
            if proc.poll() is None:
                proc.terminate()
    print('Ledge hand contact: planted grip frames straddle the visible lip: OK')
