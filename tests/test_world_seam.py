"""Key-driven 2 -> 6 seam grab, hold, pull-up and visible room-6 landing.

Run with ``python -m tests.test_world_seam [path/to/boots.bin]`` after building.
Only the initial room/row/anchor/facing is staged; the grab, Shift-held
hang and pull-up use real keys. The screen is the pass criterion. The hang
keeps its hand contact at the edge; the pull-up lands a readable standing
pose on the room-6 surface, not a sliver inside the post.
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

LEFT, UP, RIGHT, DOWN = 37, 38, 39, 40
SHIFT = 160
ACTOR = {(224, 224, 192), (224, 128, 128), (160, 128, 64)}


def actor_metrics(image):
    px = image.load()
    pts = [(x, y) for y in range(246) for x in range(256)
           if px[x, y] in ACTOR]
    if not pts:
        return None
    xs = [x for x, _ in pts]
    ys = [y for _, y in pts]
    return {'bbox': [min(xs), min(ys), max(xs), max(ys)],
            'top': (ys[0], min(x for x, y in pts if y == ys[0]),
                    max(x for x, y in pts if y == ys[0]))}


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
    sock.settimeout(30)
    with sock, sock.makefile('rb') as stream:
        listing = Path('build/prototype.lst').read_text()
        labels = {name: int(addr, 16) for addr, name in re.findall(
            r'^\s*([0-9a-f]{4})\s+(?:[0-9a-f]{2}\s+)+[^\n]*?\b(\w+):',
            listing, re.M | re.I)}

        def cmd(number, **data):
            payload = msgpack.packb({'cmd': number, 'data': data})
            sock.sendall(struct.pack('<I', len(payload)) + payload)
            size, = struct.unpack('<I', stream.read(4))
            reply = msgpack.unpackb(stream.read(size))
            assert reply['ok'], reply
            return reply.get('data', {})

        def frames(count):
            cmd(50, maxFrames=count, maxCycles=0, haltExit=False)

        def read8(name):
            return cmd(93, addr=labels[name], len=1)['data'][0]

        def read16(name):
            data = cmd(93, addr=labels[name], len=2)['data']
            return data[0] | data[1] << 8

        def symbol(name):
            if name in labels:
                return labels[name]
            marker = re.compile(rf'^\s*(?:\d+\s+)?{re.escape(name)}:\s*$')
            for index, line in enumerate(listing.splitlines()):
                if not marker.match(line):
                    continue
                for follow in listing.splitlines()[index + 1:index + 5]:
                    match = re.match(r'^([0-9a-f]{4})\s', follow, re.I)
                    if match:
                        return int(match[1], 16)
            raise KeyError(name)

        def key(code, down=True):
            cmd(47, scancode=code, action=int(down))

        def shot():
            frame = cmd(-3)
            raw = frame['pixels']
            data = raw if isinstance(raw, bytes) else bytes(raw)
            image = Image.frombytes('RGB', (frame['width'], frame['height']),
                                    data, 'raw', 'RGBX')
            if image.size == (512, 256):
                image = image.resize((256, 256), Image.Resampling.NEAREST)
            return image

        def diag():
            pointer = read16('walk_room')
            return {
                'anchor': (read8('placement_dx') + 159) % 256,
                'row': read8('world_row'),
                'state': read8('world_state'),
                'dir': read8('walk_direction'),
                'room': cmd(93, addr=pointer + 18, len=1)['data'][0],
            }

        cmd(2)
        frames(140)
        cmd(6)
        frames(400)
        try:
            # Initial staging only: room 2, story 1, facing the left seam.
            room_two = symbol('walk_room_2')
            cmd(42, addr=labels['walk_room'],
                data=[room_two & 255, room_two >> 8])
            cmd(42, addr=labels['world_row'], data=[1])
            cmd(42, addr=labels['world_band_base'], data=[99])
            cmd(42, addr=labels['placement_dx'], data=[(14 - 159) % 256])
            cmd(42, addr=labels['walk_direction'], data=[1])
            frames(40)
            assert diag()['room'] == 2 and diag()['row'] == 1

            key(SHIFT, True)
            key(UP, True)
            for _ in range(150):
                frames(1)
                if diag()['state'] == 5:
                    break
            else:
                raise AssertionError('Up did not produce the seam hang')
            key(UP, False)
            frames(40)
            hang = diag()
            assert (hang['room'], hang['row'], hang['state']) == (2, 1, 5)
            hang_img = shot()
            hang_metrics = actor_metrics(hang_img)
            assert hang_metrics is not None, 'the Prince is invisible while hanging'
            y, left, right = hang_metrics['top']
            assert y == 68 and 7 <= left <= right <= 9, (y, left, right)

            key(UP, True)
            for _ in range(300):
                frames(1)
                d = diag()
                if d['room'] == 6 and d['row'] == 0 and d['state'] == 0:
                    break
            else:
                raise AssertionError('Up did not pull the Prince into room 6')
            key(UP, False)
            key(SHIFT, False)
            for _ in range(180):
                frames(10)
                probe = shot()
                nonblack = sum(1 for y in range(246) for x in range(256)
                               if probe.getpixel((x, y)) != (0, 0, 0))
                if nonblack > 2000:
                    break
            frames(40)
            settled = diag()
            assert (settled['room'], settled['row'], settled['state'],
                    settled['dir']) == (6, 0, 0, 1)
            landed = shot()
            metrics = actor_metrics(landed)
            assert metrics is not None, 'the Prince is invisible after pulling up'
            left, top, right, bottom = metrics['bbox']
            assert right - left + 1 >= 10 and bottom - top + 1 >= 35, metrics
            assert bottom == 68 and right <= 229, metrics
        finally:
            cmd(4)


if __name__ == '__main__':
    boot = sys.argv[1] if len(sys.argv) > 1 else '/usr/share/v6emul/boot/boots.bin'
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    with subprocess.Popen(['v6emul', '--boot-rom', boot, '-fdd', 'prince.fdd',
                           '--fdd-autoboot', '--serve', '--tcp-port', str(port),
                           '--frame-mode', 'borderless'],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
        try:
            run(proc, port)
        finally:
            if proc.poll() is None:
                proc.terminate()
    print('Seam 2->6: natural grab, hand contact and visible landing: OK')
