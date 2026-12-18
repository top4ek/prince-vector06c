"""Exercise the room 5 gate on the built disk: python -m tests.test_world_gate [boot ROM]."""

import re
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import msgpack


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
            r'^([0-9a-f]{4})\s+(?:[0-9a-f]{2}\s+)+[^\n]*?\b(\w+):',
            listing, re.M | re.I)}
        room5 = int(re.search(r'walk_room_5:\s*\n([0-9a-f]{4})',
                              listing, re.I)[1], 16)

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
            return cmd(93, addr=labels[name], len=1)['data'][0]

        def write(name, data):
            cmd(42, addr=labels[name], data=data)

        def room():
            pointer = cmd(93, addr=labels['walk_room'], len=2)['data']
            return cmd(93, addr=(pointer[0] | pointer[1] << 8) + 18,
                       len=1)['data'][0]

        def x():
            return (read('placement_dx') + 159) % 256

        def hold_until(key, predicate, limit=300):
            cmd(47, scancode=key, action=1)
            try:
                for _ in range(limit):
                    frames(1)
                    if predicate():
                        return
                raise AssertionError(f'key {key} did not reach the target: room {room()}, x {x()}')
            finally:
                cmd(47, scancode=key, action=0)

        def gate_pixels():
            frame = cmd(-3)
            assert (frame['width'], frame['height']) == (512, 256)
            pixels = frame['pixels']
            return bytes(channel for y in range(68) for column in range(152, 160)
                         for channel in pixels[(y * 512 + column * 2) * 4:
                                               (y * 512 + column * 2) * 4 + 3])

        cmd(2)
        frames(140)
        cmd(6)
        frames(400)
        try:
            # Initial staging on room 5's visible floor, before the gate.
            write('walk_room', [room5 & 255, room5 >> 8])
            write('world_row', [0])
            write('world_band_base', [181])
            write('placement_dx', [(50 - 159) % 256])
            write('walk_direction', [4])
            frames(12)
            assert room() == 5, 'staging did not enter room 5'
            frames(50)
            closed = gate_pixels()
            hold_until(39, lambda: x() >= 112)
            frames(100)
            opened = gate_pixels()
            assert sum(a != b for a, b in zip(closed, opened)) > 200, 'gate did not visibly open'
            hold_until(39, lambda: x() >= 170)
            frames(300)
            closed_again = gate_pixels()
            assert sum(a != b for a, b in zip(closed, closed_again)) < 100, 'gate did not close again'
            cmd(47, scancode=37, action=1)
            frames(120)
            cmd(47, scancode=37, action=0)
            assert room() == 5 and x() > 151, 'Prince passed through the closed gate'
            # Stage an overlap that collision normally prevents. The actor
            # must be visible in holes, but never overwrite an opaque bar.
            baseline = gate_pixels()
            write('placement_dx', [(156 - 159) % 256])
            frames(40)
            overlap = gate_pixels()
            covered_changes = open_changes = 0
            for y in range(16, 68):
                for x in range(8):
                    i = (8*y + x) * 3
                    if baseline[i:i+3] != overlap[i:i+3]:
                        if x % 4 < 2 or y % 8 == 0:
                            covered_changes += 1
                        else:
                            open_changes += 1
            assert covered_changes == 0, f'actor painted over {covered_changes} bar pixels'
            assert open_changes > 10, 'the gate occluded the actor through the holes'
        finally:
            cmd(4)


if __name__ == '__main__':
    boot = sys.argv[1] if len(sys.argv) > 1 else '/usr/share/v6emul/boot/boots.bin'
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    with subprocess.Popen(['v6emul', '--boot-rom', boot, '-fdd', 'prince.fdd',
                           '--fdd-autoboot', '--serve', '--tcp-port', str(port),
                           '--frame-mode', 'borderless'], stdout=subprocess.DEVNULL) as proc:
        try:
            run(proc, port)
        finally:
            if proc.poll() is None:
                proc.terminate()
    print('Gate: visible opening and closing, open passage and closed barrier: OK')
