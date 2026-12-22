"""Two-story fall recovery holds the stable crouch pose and releases input.

Run with ``python -m tests.test_world_recovery [path/to/boots.bin]`` after building.
The built disk is driven in v6emul with real keys.  Memory writes stage only
the initial room/story/anchor/facing; landing, recovery, crouch entry and
falling are produced by the game. Compare the held-Down handoff with
a normal crouch at the same floor anchor.
"""

import re
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import msgpack

LEFT, UP, RIGHT, DOWN, SHIFT = 37, 38, 39, 40, 160
LEFT_DIR, RIGHT_DIR = 1, 4
RECOVER = 12
CROUCH = 10
DEAD = 6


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
        lines = listing.splitlines()
        labels = {name: int(addr, 16) for addr, name in re.findall(
            r'^\s*([0-9a-f]{4})\s+(?:[0-9a-f]{2}\s+)+[^\n]*?\b(\w+):',
            listing, re.M | re.I)}

        def symbol(name):
            if name in labels:
                return labels[name]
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
            return cmd(93, addr=symbol(name), len=1)['data'][0]

        def write(name, values):
            cmd(42, addr=symbol(name), data=list(values))

        def key(scancode, down=True):
            cmd(47, scancode=scancode, action=int(down))

        def x_position():
            return (read('placement_dx') + 159) % 256

        def state():
            return (read('world_row'), read('world_state'),
                    read('world_kid_combat'), read('world_kid_frame'),
                    read('world_life'))

        def boot():
            cmd(2)
            frames(140)
            cmd(6)
            frames(400)
            assert state()[1] == 0 and state()[4] == 3, state()

        def stage(room, xpos, row, direction):
            room_label = symbol(f'walk_room_{room}')
            write('walk_room', (room_label & 255, room_label >> 8))
            write('world_row', (row,))
            write('world_band_base',
                  (cmd(93, addr=symbol('world_band_table') + row,
                       len=1)['data'][0],))
            write('placement_dx', ((xpos - 159) % 256,))
            write('walk_direction', (direction,))
            frames(30)
            assert x_position() == xpos, (x_position(), xpos)

        def settle(limit=260):
            for _ in range(limit):
                frames(1)
                if read('world_state') == 0 and read('world_kid_combat') == 0:
                    return
            raise AssertionError(f'never settled: {state()}')

        def field():
            frame = cmd(-3)
            width, height = frame['width'], frame['height']
            pixels = frame['pixels']
            border = (height - 256) // 2
            scale_y = (height - 2 * border) // 256
            scale_x = (width - 2 * border) // 256
            out = []
            for y in range(246):
                row = (border + scale_y * y) * width
                for x in range(256):
                    p = (row + border + scale_x * x) * 4
                    out.append((pixels[p], pixels[p + 1], pixels[p + 2]))
            return tuple(out)

        boot()

        # --- Two-story fall: hurts once and lands in recovery posture.
        stage(11, 160, 0, RIGHT_DIR)
        for _ in range(260):
            frames(1)
            if read('world_state') == 0 and read('world_kid_combat') == RECOVER:
                break
        else:
            raise AssertionError(f'two-story fall did not recover: {state()}')
        landing_x = x_position()
        assert read('world_row') == 2, 'two-story fall landed on the wrong story'
        assert read('world_life') == 2, 'two-story fall did not take one life'
        assert read('world_kid_combat') == RECOVER, state()
        key(DOWN)
        for _ in range(180):
            frames(1)
            if read('world_kid_combat') == CROUCH:
                break
        else:
            raise AssertionError(f'landing never handed off to crouch: {state()}')
        frames(6)
        assert read('world_kid_frame') == 2 and x_position() == landing_x
        recovery_field = field()
        key(DOWN, False)
        settle()
        stage(11, 160, 0, RIGHT_DIR)
        for _ in range(260):
            frames(1)
            if read('world_kid_combat') == RECOVER:
                break
        else:
            raise AssertionError(state())

        # A held lane key is ignored during recovery, then normal movement
        # resumes from the same landing spot once the hold finishes.
        key(RIGHT)
        try:
            frames(8)
            assert read('world_kid_combat') == RECOVER, state()
            assert x_position() == landing_x, (
                'input moved the Prince during fall recovery', x_position())
            resumed = False
            for _ in range(280):
                frames(1)
                if (read('world_kid_combat') == 0
                        and read('world_state') in (1, 2)
                        and x_position() != landing_x):
                    resumed = True
                    break
            assert resumed, f'input did not resume after recovery: {state()}'
        finally:
            key(RIGHT, False)
        settle()

        # --- Real crouch entry reaching pose 109 at the same anchor.
        stage(11, landing_x, 2, RIGHT_DIR)
        key(DOWN)
        try:
            for _ in range(90):
                frames(1)
                if (read('world_kid_combat') == CROUCH
                        and read('world_kid_frame') == 2):
                    break
            else:
                raise AssertionError('crouch entry never held pose 109')
            assert x_position() == landing_x, (x_position(), landing_x)
            frames(5)  # Allow the first complete pose 109 raster to reach the screen.
            assert (read('world_kid_combat'), read('world_kid_frame')) == (CROUCH, 2)
            crouch_field = field()
        finally:
            key(DOWN, False)
        settle()
        diff = sum(a != b for a, b in zip(recovery_field, crouch_field, strict=True))
        assert diff == 0, (
            f'recovery posture differs from stable pose 109 at {diff} pixels')

        # --- Fall classes remain distinct: one story is safe, three fatal.
        boot()
        stage(9, 49, 0, RIGHT_DIR)
        key(DOWN)
        frames(5)
        key(DOWN, False)
        for _ in range(120):
            frames(1)
            if read('world_state') == 4:
                break
        settle()
        assert read('world_row') == 1 and read('world_life') == 3, state()
        assert read('world_kid_combat') != RECOVER, state()

        boot()
        stage(8, 130, 0, RIGHT_DIR)
        for _ in range(400):
            frames(1)
            if read('world_life') == 0:
                break
        else:
            raise AssertionError(f'three-story fall did not kill: {state()}')
        assert read('world_kid_combat') == DEAD, state()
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
            run(proc, port)
        finally:
            if proc.poll() is None:
                proc.terminate()
    print('Recovery: two-story landing holds pose 109, resumes input, fall classes kept: OK')
