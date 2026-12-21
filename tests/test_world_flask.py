"""Exercise the level 1 health flask with the boot disk and real Shift input."""
import re
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import msgpack

from tests.room_entry import enter_room_5


def run(port):
    deadline = time.monotonic() + 5
    while True:
        try:
            sock = socket.create_connection(('127.0.0.1', port), timeout=1)
            break
        except OSError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(.025)
    sock.settimeout(20)
    with sock, sock.makefile('rb') as stream:
        def cmd(number, **data):
            payload = msgpack.packb({'cmd': number, 'data': data})
            sock.sendall(struct.pack('<I', len(payload)) + payload)
            size, = struct.unpack('<I', stream.read(4))
            reply = msgpack.unpackb(stream.read(size))
            assert reply['ok'], reply
            return reply.get('data', {})

        def frames(count):
            cmd(50, maxFrames=count, maxCycles=0, haltExit=False)

        listing = Path('build/prototype.lst').read_text()
        labels = {name: int(addr, 16) for addr, name in re.findall(
            r'^([0-9a-f]{4})\s+(?:[0-9a-f]{2}\s+)+[^\n]*?\b(\w+):', listing, re.M | re.I)}

        def write(name, *data):
            cmd(42, addr=labels[name], data=data)

        def read(name, count=1):
            return bytes(cmd(93, addr=labels[name], len=count)['data'])

        def screenshot():
            image = cmd(-3)
            assert (image['width'], image['height']) == (512, 256)
            return image['pixels']

        def flask_pixels():
            image = screenshot()
            return {tuple(image[(512*y + 2*x)*4: (512*y + 2*x)*4 + 3])
                    for y in range(218, 234) for x in range(96, 104)}

        cmd(2)
        frames(140)
        cmd(6)
        frames(400)
        try:
            enter_room_5(cmd, frames, labels, listing)
            bottle = flask_pixels()
            # The flask region only uses background tones in the old ROM.
            assert len(bottle) >= 4, f'flask is not a three-color sprite: {bottle}'
            write('world_row', 2)
            write('world_band_base', 17)
            write('placement_dx', (90 - 159) % 256)
            write('walk_direction', 1)
            write('world_life', 1)
            frames(12)
            assert read('world_life') == b'\x01', 'flask was consumed without Shift'
            cmd(47, scancode=160, action=1)
            frames(5)
            cmd(47, scancode=160, action=0)
            assert read('world_life') == b'\x01', 'healed before drinking'
            frames(100)
            assert read('world_life') == b'\x02', 'drinking did not restore one life'
            write('placement_dx', (74 - 159) % 256)
            frames(15)
            assert flask_pixels() < bottle, 'sprite pixels remain after drinking'
        finally:
            cmd(4)


if __name__ == '__main__':
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    boot = sys.argv[1] if len(sys.argv) > 1 else '/usr/share/v6emul/boot/boots.bin'
    with subprocess.Popen(['v6emul', '--boot-rom', boot, '-fdd', 'prince.fdd',
                           '--fdd-autoboot', '--serve', '--tcp-port', str(port),
                           '--frame-mode', 'borderless'], stdout=subprocess.DEVNULL) as proc:
        try:
            run(port)
        finally:
            if proc.poll() is None:
                proc.terminate()
    print('Flask: colored sprite, no automatic pickup, drink on Shift and clean removal: OK')
