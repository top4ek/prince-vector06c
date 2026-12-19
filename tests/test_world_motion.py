"""M1/M2/M3 motion regression: edge descent, ledge collision, run jump,
air input, fall classes and lethal spikes.

Run with ``python -m tests.test_world_motion [path/to/boots.bin]`` after building.

Seam: the built FDD in v6emul with real arrow keys. Memory writes stage the
room/story/position/facing and read diagnostics; success is the observable
state sequence (falling, running, crouch, life), not only a label change.
The scenarios follow spec-level1-polish:
  M1  Down at an edge starts the deliberate drop; a solid floor crouches;
      an intact loose board cannot be pulled up through from underneath.
  M2  A running jump resumes the run cycle while the lane key is held; an
      opposite key in the air does not flip the facing before landing.
  M3  One story is safe, two stories hurt, three are fatal; falling onto
      active spikes kills at full health.
"""

import re
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import msgpack

from tests.room_entry import restart_at

LEFT, UP, RIGHT, DOWN = 37, 38, 39, 40
LEFT_DIR, RIGHT_DIR = 1, 4
CROUCH = 10
DEAD = 6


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

        def read_at(addr, size):
            return cmd(93, addr=addr, len=size)['data']

        def read_word(name):
            data = read_at(symbol(name), 2)
            return data[0] | data[1] << 8

        def write(name, values):
            cmd(42, addr=symbol(name), data=list(values))

        def key(scancode, down=True):
            cmd(47, scancode=scancode, action=int(down))

        def tap(scancode, hold=6):
            key(scancode)
            frames(hold)
            key(scancode, False)

        def x_position():
            return (read('placement_dx') + 159) % 256

        def room():
            return read_at(read_word('walk_room') + 18, 1)[0]

        def stage(number, xpos, row, direction):
            restart_at(cmd, frames, listing, symbol(f'walk_room_{number}'), row, xpos, direction)
            assert room() == number, (room(), number)
            assert x_position() == xpos, (x_position(), xpos)

        def stage_drop(number, safe_x, safe_row, x):
            # Load the room on solid ground before placing the actor over
            # the shaft. A mid-air level start has its own scripted drift.
            stage(number, safe_x, safe_row, RIGHT_DIR)
            write('world_row', (0,))
            write('world_band_base', (read_at(symbol('world_band_table'), 1)[0],))
            write('placement_dx', ((x - 159) % 256,))
            frames(30)

        def wait_state(states, limit=180):
            for _ in range(limit):
                frames(1)
                if read('world_state') in states:
                    return
            raise AssertionError(
                f'never reached {states}: state {read("world_state")}')

        def settle(limit=240):
            for _ in range(limit):
                frames(1)
                if read('world_state') == 0 and read('world_kid_combat') == 0:
                    return
            raise AssertionError(
                f'the Prince never settled: state {read("world_state")} '
                f'combat {read("world_kid_combat")} frame {read("world_kid_frame")} '
                f'row {read("world_row")} room {room()} x {x_position()} life {read("world_life")}')

        cmd(2)
        frames(140)
        cmd(6)
        frames(400)
        try:
            assert read('world_life') == 3, 'the level did not start at full health'

            # --- M1: Down at the edge drops one story and is safe.
            stage(9, 49, 0, RIGHT_DIR)
            life = read('world_life')
            tap(DOWN)
            wait_state((4,), limit=60)
            settle()
            assert read('world_row') == 1, 'Down at the edge did not drop'
            assert read('world_life') == life, 'a one-story step-off hurt'

            # --- M1: Down on a solid floor crouches and stays put.
            stage(3, 60, 1, RIGHT_DIR)
            key(DOWN)
            try:
                crouched = False
                for _ in range(40):
                    frames(1)
                    if read('world_kid_combat') == CROUCH:
                        crouched = True
                        break
                assert crouched, 'Down on a solid floor did not crouch'
                assert read('world_row') == 1
            finally:
                key(DOWN, False)
            settle()

            # --- M1: an intact loose board cannot be pulled up through.
            # Room 12 story 1 under the story-0 board (blocks 1-2); facing
            # the board, the hand block is the board itself, not clear.
            stage(12, 64, 1, LEFT_DIR)
            key(UP)
            try:
                for _ in range(100):
                    frames(1)
                    assert read('world_state') != 5, (
                        'Up pulled the Prince through the intact board')
                    assert read('world_row') == 1, (
                        'the Prince climbed to the story above through the board')
            finally:
                key(UP, False)
            settle()

            # --- M1: a grab across the 2 -> 6 seam. Hanging must stay on
            # room 2's left edge; the pull-up must enter room 6 at its right
            # edge, never wrap to the far edge of the room it started in.
            seam = None
            for candidate in (14, 18, 22):
                stage(2, candidate, 1, LEFT_DIR)
                key(UP)
                for _ in range(120):
                    frames(1)
                    if read('world_state') == 5:
                        break
                if read('world_state') == 5:
                    seam = candidate
                    break
                key(UP, False)
                settle()
            assert seam is not None, 'no ledge grab across the 2 -> 6 seam'
            try:
                assert room() == 2, f'the hang changed the room: {room()}'
                hang_x = x_position()
                print('seam grab x', seam, 'hang', hang_x, 'room', room())
                assert hang_x < 40, f'the hang wrapped to the far edge: {hang_x}'
                frames(40)
                climbed = False
                for _ in range(240):
                    frames(1)
                    if read('world_state') == 0 and read('world_row') == 0:
                        climbed = True
                        break
                assert climbed, 'the 2 -> 6 seam grab did not pull the Prince up'
                assert room() == 6, f'the climb did not enter room 6: {room()}'
                edge = x_position()
                print('seam climb edge', edge, 'room', room(), 'row', read('world_row'))
                assert edge > 200, f'the climb landed at the wrong edge: {edge}'
            finally:
                key(UP, False)
            settle()

            # --- M2: a running jump resumes the run without the startup.
            # Use the unguarded corridor so the landing cannot start combat.
            stage(2, 60, 1, RIGHT_DIR)
            key(RIGHT)
            try:
                wait_state((2,), limit=40)   # running
                tap(UP)
                wait_state((3,), limit=40)   # takeoff
                # While the lane key is still held the landing must continue
                # the run: state 2 must reappear after the air phase.
                resumed = False
                for _ in range(140):
                    frames(1)
                    if read('world_state') == 2:
                        resumed = True
                        break
                assert resumed, 'the running jump did not resume the run'
            finally:
                key(RIGHT, False)
            settle()

            # --- M2: the opposite key in the air does not flip the facing.
            stage(2, 60, 1, RIGHT_DIR)
            key(RIGHT)
            try:
                wait_state((2,), limit=40)
                tap(UP)
                wait_state((3,), limit=40)
                key(LEFT)
                for _ in range(40):
                    frames(1)
                    if read('world_state') != 3:
                        break
                    assert read('walk_direction') == RIGHT_DIR, (
                        'the opposite key changed the facing in the air')
            finally:
                key(LEFT, False)
                key(RIGHT, False)
            settle()

            # --- M3: two stories hurt; the fall starts at the top story.
            stage_drop(11, 110, 2, 110)
            for _ in range(240):
                frames(1)
                if read('world_state') == 0:
                    break
            assert read('world_row') == 2, 'the two-story fall did not land'
            assert read('world_life') == 2, (
                f'a two-story fall left {read("world_life")} lives, expected 2')
            assert read('world_kid_combat') == 12, (
                'a two-story fall selected a combat pose instead of unarmed recovery')

            # --- M3: three stories are fatal without spikes or a void.
            # Room 8 story 0 column 4 is open through story 2; the bottom
            # link drops into room 11 and the landing is five stories down.
            life_before = read('world_life')
            assert life_before > 0
            stage_drop(8, 190, 0, 130)
            died = False
            for _ in range(400):
                frames(1)
                if read('world_life') == 0:
                    died = True
                    break
            assert died, (
                f'a multi-story fall left {read("world_life")} lives, '
                f'row {read("world_row")} room {room()}')
            assert read('world_kid_combat') == DEAD, 'no death pose after the fall'

            # --- M3: falling onto active spikes kills at full health.
            stage_drop(6, 68, 0, 101)
            assert read('world_life') == 3, 'spike fall did not start at full health'
            died = False
            for _ in range(300):
                frames(1)
                if read('world_life') == 0:
                    died = True
                    break
            assert died, (
                'falling onto spikes did not kill: life '
                f'{read("world_life")} state {read("world_state")}')
            assert read('world_kid_combat') == DEAD, 'no death pose after the spikes'
        finally:
            cmd(4)


if __name__ == '__main__':
    boot = sys.argv[1] if len(sys.argv) > 1 else '/usr/share/v6emul/boot/boots.bin'
    run_session(boot)
    print('M1 edge/crouch/board, M2 run jump/air input, '
          'M3 fall classes/spikes: OK')
