"""Cold-boot right-run regression: support reaches the visible platform edge.

Run with ``python -m tests.test_world_start [path/to/boots.bin]`` after building.

Seam: the built FDD in v6emul, real RIGHT key, no state writes.  The test
loads the disk through its normal cold boot, holds only RIGHT on every
vblank and reads state diagnostics.  The expected platform edge comes
from the canonical LEVEL1 tiles using CTRLSUBS.S CMPSPACE's floor rule,
not from a hardcoded screen X or from the build's support table.
"""

import re
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import msgpack

RIGHT = 39


def run_session(boot):
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    with subprocess.Popen(['v6emul', '--boot-rom', boot, '-fdd', 'prince.fdd',
                           '--fdd-autoboot', '--serve', '--tcp-port', str(port)],
                          stdout=subprocess.DEVNULL) as proc:
        try:
            _check(proc, port)
        finally:
            if proc.poll() is None:
                proc.terminate()


def _check(proc, port):
    from tools import level1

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

        def read_at(addr, size):
            return cmd(93, addr=addr, len=size)['data']

        def read_word(name):
            data = read_at(labels[name], 2)
            return data[0] | data[1] << 8

        def key(scancode, down=True):
            cmd(47, scancode=scancode, action=int(down))

        def room():
            return read_at(read_word('walk_room') + 18, 1)[0]

        def x_position():
            return (read('placement_dx') + 159) % 256

        def foot_x():
            return read('world_foot_x')

        cmd(2)
        frames(140)
        cmd(6)
        frames(400)
        try:
            assert read('world_life') == 3, 'cold boot lost the initial health'
            assert room() == 1, 'cold boot did not start in room 1'
            start_row = read('world_row')
            assert read('world_state') == 0, 'entry did not settle idle'

            # Original CMPSPACE floor support on this row, read from LEVEL1.
            level = level1.load()
            tiles = [level.rooms[1].kind(start_row * 10 + col)
                     for col in range(10)]

            def has_floor(kind):
                return 1 <= kind < 26 and kind not in (9, 12, 20)

            start_foot = foot_x()
            start_col = ((start_foot - level1.ROOM_X) // level1.TILE_WIDTH)
            assert 0 <= start_col < 10 and has_floor(tiles[start_col]), (
                f'start foot {start_foot} is not on a floor tile: {tiles}')
            last = start_col
            while last + 1 < 10 and has_floor(tiles[last + 1]):
                last += 1
            assert last + 1 < 10 and not has_floor(tiles[last + 1]), (
                f'row {start_row} has no real edge after the starting platform')
            edge = (level1.ROOM_X
                    + level1.TILE_WIDTH * (last + 1) - 1)

            key(RIGHT)
            try:
                previous = None
                fall = None
                landed = None
                supported = []
                for tick in range(1, 161):
                    frames(1)
                    current = (room(), read('world_row'), x_position(),
                               read('world_state'), foot_x(),
                               read('world_life'))
                    assert current[5] == 3, (
                        f'holding RIGHT from cold boot killed the Prince at '
                        f'vblank {tick}: {current}')
                    if fall is None:
                        if current[3] != 4:
                            assert current[0] == 1 and current[1] == start_row, (
                                f'left the platform before falling: {current}')
                            assert current[4] <= edge, (
                                f'support extended past the visible platform '
                                f'edge X={edge}: {current}')
                            supported.append(current)
                        else:
                            assert current[0] == 1 and current[1] == start_row, (
                                f'fall began after leaving the room: {current}')
                            assert previous is not None and previous[3] != 4
                            assert previous[4] <= edge < current[4], (
                                'fall began before the visible platform edge '
                                f'X={edge} or was already past it: '
                                f'{previous} -> {current}')
                            assert current[2] > previous[2], (
                                f'fall did not follow rightward motion: '
                                f'{previous} -> {current}')
                            fall = (tick, previous, current)
                    elif landed is None:
                        if current[3] != 4:
                            assert current[0] == 1 and current[1] == start_row + 1, (
                                f'fall did not land on the lower story: {current}')
                            landed = (tick, current)
                    else:
                        assert current[0] == 1 and current[1] == start_row + 1, (
                            f'post-landing run left the platform: {current}')
                        assert current[3] != 4, (
                            f'post-landing run fell again at vblank {tick}: {current}')
                    previous = current

                assert fall is not None, (
                    'holding RIGHT from cold boot never reached the real edge')
                assert landed is not None, (
                    'falling past the platform edge missed the lower ledge')
                assert len(supported) > 1 and supported[-1][2] > supported[0][2], (
                    'continuous frames never showed a supported right run')
            finally:
                key(RIGHT, False)
            assert read('world_life') == 3, 'cold boot run ended dead'
            assert room() == 1 and read('world_row') == start_row + 1, (
                f'cold boot run ended at room {room()} row {read("world_row")}')
        finally:
            cmd(4)


if __name__ == '__main__':
    boot = sys.argv[1] if len(sys.argv) > 1 else '/usr/share/v6emul/boot/boots.bin'
    run_session(boot)
    print('Cold boot RIGHT: support to visible platform edge, real edge falls: OK')
