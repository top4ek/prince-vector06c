"""Stack neutrality of pose transitions checked at the main-loop HLT.

Run with ``python -m tests.test_world_stack [path/to/boots.bin]`` after building.
The game is driven with real Shift/arrow keys; memory writes only stage the
starting room/story/anchor/facing.  At the main loop's HLT instruction the
stack pointer must be the reset value: a leaked return address from a
terminal handler shows up as SP drift across equivalent safe boundaries.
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
STACK_TOP = 0x8000
SOFT_BUMP = 14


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

        def read(name, size=1):
            return bytes(cmd(93, addr=symbol(name), len=size)['data'])

        def write(name, values):
            cmd(42, addr=symbol(name), data=list(values))

        def key(code, down=True):
            cmd(47, scancode=code, action=int(down))

        def regs():
            return cmd(11)

        # `pace_wait` names the EI immediately before the main-loop HLT.
        hlt = symbol('pace_wait') + 1

        def safe_sp():
            """Advance to the main-loop HLT and return its stack pointer."""
            for _ in range(80):
                current = regs()
                if current['pc'] == hlt:
                    return current['sp']
                frames(1)
            raise AssertionError(
                f'never reached main-loop HLT {hlt:04x}: '
                f'pc={current["pc"]:04x} sp={current["sp"]:04x}')

        def x_position():
            return (read('placement_dx')[0] + 159) % 256

        def state():
            return (x_position(), read('world_state')[0],
                    read('world_kid_combat')[0], read('world_kid_frame')[0],
                    read('world_row')[0], read('world_life')[0])

        def boot():
            cmd(2)
            frames(140)
            cmd(6)
            frames(400)
            assert state()[1:3] == (0, 0), state()

        def wait_idle(limit=240):
            for _ in range(limit):
                frames(1)
                if read('world_state')[0] == 0 and read('world_kid_combat')[0] == 0:
                    return
            raise AssertionError(f'did not settle: {state()}')

        def stage(room, x, row, direction):
            room_label = symbol(f'walk_room_{room}')
            write('walk_room', (room_label & 255, room_label >> 8))
            write('world_row', (row,))
            write('world_band_base',
                  (cmd(93, addr=symbol('world_band_table') + row,
                       len=1)['data'][0],))
            write('placement_dx', ((x - 159) % 256,))
            write('walk_direction', (direction,))
            frames(12)
            assert state()[1:] == (0, 0, 0, row, 3), state()

        def assert_stack(label):
            sp = safe_sp()
            assert sp == STACK_TOP, (
                f'{label}: SP {sp:#06x} below stack top {STACK_TOP:#06x} '
                f'by {STACK_TOP - sp} bytes')

        # --- Cold boot and a sustained Shift-held hang at the 2 -> 6 seam.
        boot()
        assert_stack('cold boot')
        stage(2, 14, 1, LEFT_DIR)
        assert_stack('seam staging')
        key(SHIFT)
        key(UP)
        try:
            for _ in range(150):
                frames(1)
                if read('world_state')[0] == 5:
                    break
            else:
                raise AssertionError('Up did not produce the seam hang')
        finally:
            key(UP, False)
        assert_stack('grab')
        for sample in range(5):
            frames(20)
            assert read('world_state')[0] == 5, 'the Shift-held hang ended early'
            assert_stack(f'sustained hang {sample}')

        # Releasing Shift drops from the hang; no return address from the
        # hang may remain on the stack while the fall finishes.
        key(SHIFT, False)
        for _ in range(180):
            frames(1)
            if read('world_state')[0] == 0:
                break
        else:
            raise AssertionError(f'release did not settle: {state()}')
        assert_stack('hang release')

        # Repeated grab / pull-up transitions return to room 6 idle.
        boot()
        for cycle in range(3):
            stage(2, 14, 1, LEFT_DIR)
            key(SHIFT)
            key(UP)
            try:
                for _ in range(150):
                    frames(1)
                    if read('world_state')[0] == 5:
                        break
                else:
                    raise AssertionError(f'cycle {cycle}: no hang')
            finally:
                key(UP, False)
            assert_stack(f'cycle {cycle} grab')
            frames(8)
            key(UP)
            try:
                for _ in range(300):
                    frames(1)
                    if (read('world_state')[0] == 0
                            and read('world_row')[0] == 0):
                        break
                else:
                    raise AssertionError(f'cycle {cycle}: no pull-up')
            finally:
                key(UP, False)
                key(SHIFT, False)
            assert read('world_life')[0] == 3, state()
            assert_stack(f'cycle {cycle} pull-up')

        # --- Careful step into a wall and careful edge probe / step-off.
        boot()
        assert_stack('wall boot')
        for cycle in range(2):
            stage(1, 185, 0, RIGHT_DIR)
            key(SHIFT)
            key(RIGHT)
            try:
                for _ in range(130):
                    frames(1)
                    if read('world_kid_combat')[0] == SOFT_BUMP:
                        break
                else:
                    raise AssertionError('careful step into the wall did not bump')
            finally:
                key(RIGHT, False)
                key(SHIFT, False)
            wait_idle()
            assert read('world_life')[0] == 3 and read('world_row')[0] == 0
            assert x_position() < 200, x_position()
            assert_stack(f'careful wall {cycle}')

        # Careful approach probes the right edge once; a fresh separate
        # command then steps off.  Both paths must stay stack neutral.
        boot()
        stage(1, 100, 1, RIGHT_DIR)
        key(SHIFT)
        key(RIGHT)
        try:
            for _ in range(240):
                frames(1)
                if read('world_foot_tested')[0]:
                    break
            else:
                raise AssertionError('careful approach did not test the edge')
            assert x_position() == 111, x_position()
        finally:
            key(RIGHT, False)
            key(SHIFT, False)
        wait_idle()
        assert_stack('careful foot test')
        key(SHIFT)
        key(RIGHT)
        try:
            for _ in range(160):
                frames(1)
                if read('world_state')[0] == 4:
                    break
            else:
                raise AssertionError('the repeated careful step did not leave')
        finally:
            key(RIGHT, False)
            key(SHIFT, False)
        for _ in range(240):
            frames(1)
            if read('world_state')[0] == 0 and read('world_row')[0] == 2:
                break
        else:
            raise AssertionError(f'step-off did not land: {state()}')
        assert read('world_life')[0] == 3, state()
        assert_stack('careful step-off')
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
    print('Stack neutrality: cold boot, sustained hang/up/drop, careful wall and edge: OK')
