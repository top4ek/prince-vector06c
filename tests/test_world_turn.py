"""Run with `python -m tests.test_world_turn [path/to/boots.bin]` after building."""

import re
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import msgpack


ACTOR_COLORS = {b'\xe0\xe0\xc0', b'\xe0\x80\x80', b'\xa0\x80\x40'}


def check_turns(proc, port):
    deadline = time.monotonic() + 5
    while True:
        try:
            sock = socket.create_connection(('127.0.0.1', port), timeout=1)
            break
        except OSError:
            if proc.poll() is not None or time.monotonic() >= deadline:
                raise
            time.sleep(.025)
    sock.settimeout(10)
    with sock, sock.makefile('rb') as stream:
        listing = Path('build/prototype.lst').read_text()
        labels = {name: int(addr, 16) for addr, name in re.findall(
            r'^\s*([0-9a-f]{4})\s+(?:[0-9a-f]{2}\s+)+[^\n]*?\b(\w+):',
            listing, re.M | re.I)}

        def symbol(name):
            if name in labels:
                return labels[name]
            lines = listing.splitlines()
            marker = re.compile(rf'^\s*(?:\d+\s+)?{re.escape(name)}:\s*$')
            for index, line in enumerate(lines):
                if not marker.match(line):
                    continue
                for follow in lines[index + 1:index + 5]:
                    match = re.match(r'^([0-9a-f]{4})\s', follow, re.I)
                    if match:
                        return int(match[1], 16)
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
            return cmd(93, addr=labels[name], len=1)['data'][0]

        def place(x, row=1):
            cmd(42, addr=labels['world_row'], data=[row])
            cmd(42, addr=labels['world_band_base'], data=[(181, 99, 17)[row]])
            cmd(42, addr=labels['placement_dx'], data=[(x - 159) % 256])
            frames(12)
            assert (read('world_row'), read('world_state')) == (row, 0), x

        def tap(key):
            cmd(47, scancode=key, action=1)
            frames(5)
            cmd(47, scancode=key, action=0)

        def x_position():
            return (read('placement_dx') + 159) % 256

        def boot():
            cmd(2)
            frames(140)
            cmd(6)
            frames(400)

        def leave_ledge(key):
            cmd(47, scancode=key, action=1)
            try:
                for _ in range(60):
                    frames(1)
                    if read('world_state') == 4:
                        return
                raise AssertionError(f'key {key} did not leave the ledge (anchor {x_position()})')
            finally:
                cmd(47, scancode=key, action=0)

        def turn(key, expected_x, facing, row=1):
            tap(key)
            assert read('world_state') == 7, 'did not enter the standing turn'
            for _ in range(45):
                frames(1)
                assert read('world_row') == row, 'fell to the lower story'
                assert read('world_state') in (0, 7), 'left the turn for a fall'
            state = (read('world_state'), read('walk_direction'),
                     (read('placement_dx') + 159) % 256)
            assert state == (0, facing, expected_x), state

        boot()
        try:
            # Opposite ledge orientations on two stories. Set up the anchors,
            # then drive each turn through real keyboard input.
            place(93)
            turn(37, 79, 1)
            place(85, row=0)
            turn(39, 99, 4, row=0)
            turn(37, 85, 1, row=0)
            tap(40)
            frames(60)
            assert read('world_row') == 1, 'intentional drop no longer works'

            # Room 1, story 1: run and Down from the last supported point
            # (right-facing foot on the visible ledge edge at X=103)
            # must leave the platform rather than freeze in place.
            for key in (39, 40):
                boot()
                place(111)
                leave_ledge(key)

            # The opposite open edge must also remain a regular step-off.
            boot()
            place(99, row=0)
            turn(37, 85, 1, row=0)
            leave_ledge(37)

            # The solid wall at X=200 on the top story is not a gap.
            # Going all the way up to it must keep the Prince on the floor.
            boot()
            place(160, row=0)
            cmd(47, scancode=39, action=1)
            try:
                frames(120)
                assert read('world_row') == 0 and 190 <= x_position() < 200
            finally:
                cmd(47, scancode=39, action=0)

            # At the lower right wall, the last run-start pose used to
            # lose its face to the mask. The same pose on clear floor has
            # 464 actor pixels; the old wall version has at most 451.
            boot()
            place(219, row=2)
            cmd(47, scancode=39, action=1)
            try:
                peak = 0
                for _ in range(32):
                    frames(1)
                    frame = cmd(-3)
                    assert (frame['width'], frame['height']) == (512, 256)
                    pixels = bytes(frame['pixels'])
                    visible = sum(
                        pixels[i:i + 3] in ACTOR_COLORS
                        for y in range(170, 234)
                        for i in range((512 * y + 320) * 4, (512 * y + 448) * 4, 8)
                    )
                    peak = max(peak, visible)
                assert peak >= 455, f'wall hides part of the running pose ({peak} pixels)'
            finally:
                cmd(47, scancode=39, action=0)

            # Left masonry wall with its visible side face: holding Left
            # must stop the body at the stone instead of stepping through
            # the narrow painted gap into a fall.
            boot()
            room4 = symbol('walk_room_4')
            cmd(42, addr=labels['walk_room'], data=[room4 & 255, room4 >> 8])
            cmd(42, addr=labels['walk_direction'], data=[1])
            place(140, row=2)
            cmd(47, scancode=37, action=1)
            try:
                frames(60)
                assert read('world_row') == 2 and read('world_state') != 4, (
                    'left wall did not stop the run',
                    x_position(), read('world_state'))
                assert read('world_life') == 3, 'left wall contact killed the Prince'
                assert 115 <= x_position() <= 122, x_position()
            finally:
                cmd(47, scancode=37, action=0)
            frames(30)
            assert read('world_state') == 0 and read('world_row') == 2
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
                          stdout=subprocess.DEVNULL) as proc:
        try:
            check_turns(proc, port)
        finally:
            if proc.poll() is None:
                proc.terminate()
    print('Standing turns, intentional drop, run-off and continuous wall silhouette: OK')
