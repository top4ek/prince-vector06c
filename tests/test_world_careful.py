"""Careful edge approach, foot test, repeated step-off and edge motion.

Run with ``python -m tests.test_world_careful [path/to/boots.bin]`` after building.
The built disk is driven in v6emul with real arrow and Shift keys.  Memory
writes stage only the initial room, story, anchor and facing; diagnostics
and screen captures show the careful approach, edge probe, held command,
turn and deliberate step-off.

Scenarios follow docs/level1-fidelity.md D3, A02 and A03:
  * Shift+Right approaches the right edge, probes it with the foot in place,
    ignores continued holding, survives a turn, and steps off on a fresh
    command; the left edge is mirrored.
  * A run from either last support leaves the platform without an invisible
    stop; a standing jump and a running jump have different horizontal
    travel and neither freezes at the edge.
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

        def tap(scancode, hold=4):
            key(scancode)
            frames(hold)
            key(scancode, False)

        def shot():
            return bytes(cmd(-3)['pixels'])

        def differs(first, second):
            return sum(a != b for a, b in zip(first, second, strict=True)) > 20

        def x_position():
            return (read('placement_dx') + 159) % 256

        def room():
            return cmd(93, addr=read_word('walk_room') + 18, len=1)['data'][0]

        def state():
            return (room(), read('world_row'), read('world_state'),
                    x_position(), read('world_life'))

        def boot():
            cmd(2)
            frames(140)
            cmd(6)
            frames(400)
            assert read('world_life') == 3 and read('world_state') == 0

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
            assert state() == (number, row, 0, x, 3), state()

        def wait_idle(limit=120):
            for _ in range(limit):
                if read('world_state') == 0:
                    return
                frames(1)
            raise AssertionError(f'never settled: {state()}')

        def wait_row(row, limit=240):
            for _ in range(limit):
                frames(1)
                if read('world_state') == 0 and read('world_row') == row:
                    return
            raise AssertionError(f'never landed on story {row}: {state()}')

        def turn_to(keycode, facing, row, expected_x):
            saw_turn = False
            key(keycode)
            frames(4)
            key(keycode, False)
            for _ in range(110):
                frames(1)
                current = read('world_state')
                if current == 7:
                    saw_turn = True
                assert read('world_row') == row, 'turn left the supporting story'
                assert current in (0, 7), 'turn left its animation unexpectedly'
                if saw_turn and current == 0:
                    break
            assert saw_turn, 'did not enter the standing turn'
            assert read('walk_direction') == facing, read('walk_direction')
            assert x_position() == expected_x, (x_position(), expected_x)

        def careful_edge(number, row, start, edge_anchor, direction, keycode,
                         mirror_keycode, mirror_facing, with_turn):
            boot()
            stage(number, start, row, direction)
            key(SHIFT)
            key(keycode)
            try:
                # A held cautious approach walks to the edge and performs
                # exactly one foot probe there.
                for _ in range(240):
                    frames(1)
                    if read('world_foot_tested'):
                        break
                else:
                    raise AssertionError(
                        f'edge {edge_anchor} was never foot-tested: {state()}')
                assert read('world_state') == 1, 'foot probe has no animation'
                assert x_position() == edge_anchor, (
                    'foot probe moved the anchor', x_position(), edge_anchor)
                first = shot()
                frames(8)
                second = shot()
                assert differs(first, second), 'foot probe animation is not visible'
                for _ in range(160):
                    frames(1)
                    assert state()[:3] == (number, row, read('world_state'))
                    assert x_position() == edge_anchor
                    assert read('world_life') == 3
                    if read('world_state') == 0:
                        break
                else:
                    raise AssertionError('foot probe never returned to idle')
                assert read('world_foot_tested') == 1

                # Holding the same Shift+lane command must not repeat the
                # probe or turn it into a deliberate step off.
                frames(55)
                assert state() == (number, row, 0, edge_anchor, 3), state()
            finally:
                key(SHIFT, False)
                key(keycode, False)
            frames(6)

            if with_turn:
                # Turning does not drop the Prince or discard the checked edge.
                turn_to(LEFT, LEFT_DIR, row, edge_anchor - 14)
                turn_to(RIGHT, RIGHT_DIR, row, edge_anchor)

            # A fresh separate command now commits the step over the edge.
            key(SHIFT)
            key(keycode)
            try:
                for _ in range(160):
                    frames(1)
                    if read('world_state') == 4:
                        break
                else:
                    raise AssertionError(
                        f'a fresh careful step did not leave the edge: {state()}')
                assert read('world_life') == 3, 'one-story step-off hurt'
            finally:
                key(SHIFT, False)
                key(keycode, False)
            wait_row(row + 1)
            assert state() == (number, row + 1, 0, x_position(), 3), state()

        # Right edge, story 1 (visible lip 8..114; right-facing anchor = foot + 8).
        careful_edge(1, 1, 100, 122, RIGHT_DIR, RIGHT, LEFT, LEFT_DIR, True)
        # Mirrored left edge, story 0 (support 91..200; left-facing anchor = foot - 6).
        careful_edge(1, 0, 95, 85, LEFT_DIR, LEFT, RIGHT, RIGHT_DIR, False)

        # --- Unsupported room seam 3 -> 9 on story 1: the first careful
        # command must stop and probe the tested edge instead of stepping
        # across the seam into room 9's missing floor entry.
        boot()
        stage(3, 245, 1, RIGHT_DIR)
        key(SHIFT)
        key(RIGHT)
        try:
            for _ in range(300):
                frames(1)
                assert state()[:2] == (3, 1) and read('world_life') == 3, (
                    f'first careful command crossed the unsupported 3 -> 9 seam: '
                    f'{state()}')
                if read('world_foot_tested'):
                    break
            else:
                raise AssertionError(
                    f'careful approach never probed the 3 -> 9 edge: {state()}')
            assert read('world_state') == 1, 'edge probe has no animation'
            assert x_position() == 255, (
                f'edge probe did not stop at the room 3 foot edge: {x_position()}')
            first = shot()
            frames(8)
            assert differs(first, shot()), 'edge probe animation is not visible'
            for _ in range(160):
                frames(1)
                assert state()[:2] == (3, 1) and x_position() == 255
                assert read('world_life') == 3
                if read('world_state') == 0:
                    break
            else:
                raise AssertionError('3 -> 9 edge probe never returned to idle')
            assert read('world_foot_tested') == 1
            frames(55)
            assert state() == (3, 1, 0, 255, 3), state()
        finally:
            key(SHIFT, False)
            key(RIGHT, False)
        frames(6)

        # A fresh separate command may commit the deliberate step across
        # the unsupported seam; the destination void still drops him.
        key(SHIFT)
        key(RIGHT)
        try:
            crossed = fell = False
            for _ in range(200):
                frames(1)
                current = state()
                if current[0] == 9:
                    crossed = True
                    assert current[1] == 1 and current[4] == 3, (
                        f'second careful step moved story or lost health at 3 -> 9: '
                        f'{current}')
                    assert read('walk_direction') == RIGHT_DIR, (
                        f'second careful step lost facing at 3 -> 9: {current}')
                if crossed and current[2] == 4:
                    fell = True
                    break
            assert crossed, 'separate second careful command did not cross 3 -> 9'
            assert fell, 'unsupported 3 -> 9 destination did not drop the Prince'
        finally:
            key(SHIFT, False)
            key(RIGHT, False)

        # --- Supported seam works in both directions: careful stride may
        # cross when the destination floor supports the landing anchor.
        for number, start, row, direction, keycode, target in (
                (2, 245, 1, RIGHT_DIR, RIGHT, 3),
                (3, 15, 1, LEFT_DIR, LEFT, 2)):
            boot()
            stage(number, start, row, direction)
            key(SHIFT)
            key(keycode)
            try:
                for _ in range(30):
                    frames(1)
                    if read('world_state') == 1:
                        break
                else:
                    raise AssertionError(
                        f'careful step from room {number} did not start: {state()}')
            finally:
                key(SHIFT, False)
                key(keycode, False)
            wait_idle()
            assert room() == target, (
                f'supported careful seam {number} -> {target} did not cross: '
                f'{state()}')
            assert read('world_row') == row and read('world_life') == 3
            assert read('world_foot_tested') == 0, (
                'supported seam was mistaken for an unsupported edge probe')

        # --- A02: run from the last support, both facings, then jumps.
        for number, row, edge_anchor, direction, keycode in (
                (1, 1, 122, RIGHT_DIR, RIGHT),
                (1, 0, 85, LEFT_DIR, LEFT)):
            boot()
            stage(number, edge_anchor, row, direction)
            key(keycode)
            running = falling = False
            try:
                for _ in range(100):
                    frames(1)
                    current = read('world_state')
                    running |= current == 2
                    if current == 4:
                        falling = True
                        break
                assert running, 'a run did not start from the last support'
                assert falling, 'a run from the last support froze at the edge'
            finally:
                key(keycode, False)
            wait_row(row + 1)
            assert read('world_life') == 3, 'a run-off hurt on one story'

        # Standing jump from the right edge: direction + a fresh Up.
        boot()
        stage(1, 122, 1, RIGHT_DIR)
        key(RIGHT)
        key(UP)
        standing = None
        peak = 122
        jumped = falling = False
        try:
            for _ in range(100):
                frames(1)
                current = read('world_state')
                peak = max(peak, x_position())
                jumped |= current == 3
                if current == 4:
                    falling = True
                    break
            assert jumped, 'standing jump at the edge never entered the jump'
            assert falling, 'standing jump at the edge froze instead of falling'
        finally:
            key(RIGHT, False)
            key(UP, False)
        wait_row(2)
        assert read('world_life') == 3, 'standing edge jump was lethal'
        standing = peak - 122

        # Running jump toward the same edge, holding the lane from farther in.
        boot()
        stage(1, 100, 1, RIGHT_DIR)
        key(RIGHT)
        running = False
        peak = 100
        jumped = falling = False
        try:
            for _ in range(40):
                frames(1)
                if read('world_state') == 2:
                    running = True
                    break
            assert running, 'run did not begin before the jump'
            frames(8)
            key(UP)
            frames(4)
            key(UP, False)
            for _ in range(100):
                frames(1)
                current = read('world_state')
                peak = max(peak, x_position())
                jumped |= current == 3
                if current == 4:
                    falling = True
                    break
            assert jumped, 'running jump never entered the jump'
            assert falling, 'running jump did not leave the edge'
        finally:
            key(RIGHT, False)
        wait_row(2)
        assert read('world_life') == 3, 'running edge jump was lethal'
        running_travel = peak - 100
        assert running_travel > standing, (
            f'run and standing jump trajectories do not differ: '
            f'{running_travel} vs {standing}')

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
    print('Careful edge approach/foot test/hold/turn/step-off and edge runs/jumps: OK')
