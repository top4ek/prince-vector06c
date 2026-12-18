"""Plain horizontal run through room seams, phase/direction and real gap drops.

Run with ``python -m tests.test_world_seam_run [path/to/boots.bin]`` after building.
The built disk is driven in v6emul with real arrow keys.  Memory writes only
stage the starting room, story, anchor and facing; after the run key goes down
the test only reads state diagnostics.

Scenarios follow docs/level1-fidelity.md A08 and D2:
  * Running right from room 2 across the seam enters room 3 on its floor
    still running right on story 1, and keeps moving after the room load.
  * The mirrored run left from room 3 enters room 2 still running left.
  * A seam whose destination has no floor at the entry side (room 5 story 0
    into room 1 story 0) still falls to the story below rather than snapping
    to supported ground.
"""

import re
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import msgpack

LEFT, RIGHT = 37, 39
LEFT_DIR, RIGHT_DIR = 1, 4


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
            r'^\s*([0-9a-f]{4})\s+(?:[0-9a-f]{2}\s+)+[^\n]*?\b(\w+):',
            listing, re.M | re.I)}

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

        def write(name, values):
            cmd(42, addr=symbol(name), data=list(values))

        def key(scancode, down=True):
            cmd(47, scancode=scancode, action=int(down))

        def x_position():
            return (read('placement_dx') + 159) % 256

        def room():
            return cmd(93, addr=read_word('walk_room') + 18, len=1)['data'][0]

        def state():
            return (room(), read('world_row'), read('world_state'),
                    x_position(), read('walk_direction'), read('world_life'))

        def boot():
            cmd(2)
            frames(140)
            cmd(6)
            frames(400)
            assert state()[2] == 0 and state()[5] == 3

        def stage(number, x, row, direction):
            room_label = symbol(f'walk_room_{number}')
            write('walk_room', (room_label & 255, room_label >> 8))
            write('world_row', (row,))
            write('world_band_base',
                  (cmd(93, addr=symbol('world_band_table') + row,
                       len=1)['data'][0],))
            write('placement_dx', ((x - 159) % 256,))
            write('walk_direction', (direction,))
            frames(12)
            assert state() == (number, row, 0, x, direction, 3), state()

        boot()
        try:
            # --- Room 2 story 1 → room 3 story 1, running right.
            stage(2, 225, 1, RIGHT_DIR)
            key(RIGHT)
            try:
                entered_x = None
                for _ in range(130):
                    frames(1)
                    current = state()
                    if current[0] == 3:
                        if entered_x is None:
                            entered_x = current[3]
                            assert current[1:5] == (1, 2, entered_x, RIGHT_DIR), (
                                f'phase/direction lost entering room 3: {current}')
                        elif current[3] != entered_x:
                            assert current[1:3] == (1, 2), (
                                f'run failed after crossing room 2 → 3: {current}')
                            assert current[3] > entered_x, (
                                f'room 3 run moved backward: {current}')
                            break
                    else:
                        assert current[2] in (0, 2), (
                            f'unexpected state before room 3: {current}')
                else:
                    raise AssertionError('room 3 run did not resume after loading')
            finally:
                key(RIGHT, False)

            # --- Mirrored room 3 story 1 → room 2 story 1, running left.
            boot()
            stage(3, 20, 1, LEFT_DIR)
            key(LEFT)
            try:
                entered_x = None
                for _ in range(130):
                    frames(1)
                    current = state()
                    if current[0] == 2:
                        if entered_x is None:
                            entered_x = current[3]
                            assert current[1:5] == (1, 2, entered_x, LEFT_DIR), (
                                f'phase/direction lost entering room 2: {current}')
                            assert entered_x <= 241, (
                                f'room 2 run entered in the right bleed at X={entered_x}')
                        elif current[3] != entered_x:
                            assert current[1:3] == (1, 2), (
                                f'run failed after crossing room 3 → 2: {current}')
                            assert current[3] < entered_x, (
                                f'room 2 run moved backward: {current}')
                            break
                    else:
                        assert current[2] in (0, 2), (
                            f'unexpected state before room 2: {current}')
                else:
                    raise AssertionError('room 2 run did not resume after loading')
            finally:
                key(LEFT, False)

            # --- Real unsupported seam: room 3 story 1 → room 9 story 1
            # enters left of room 9's floor and must still fall.
            boot()
            stage(3, 230, 1, RIGHT_DIR)
            key(RIGHT)
            try:
                crossed = fell = False
                for _ in range(150):
                    frames(1)
                    current = state()
                    if current[0] == 9 and not crossed:
                        crossed = True
                        assert current[1:5] == (1, 2, current[3], RIGHT_DIR), (
                            f'phase/direction lost entering room 9: {current}')
                        assert current[3] < 34, (
                            f'room 9 entry was snapped onto its floor: {current}')
                    if crossed and current[2] == 4:
                        fell = True
                        break
                assert crossed, 'did not cross the unsupported room 3 → 9 seam'
                assert fell, 'unsupported neighbor floor did not drop the Prince'
            finally:
                key(RIGHT, False)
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
    print('Room seam runs preserve phase/direction; unsupported seam gaps fall: OK')
