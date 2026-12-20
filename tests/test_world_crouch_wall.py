"""F05 crouch and wall reactions, checked through the built disk in v6emul.

Run with ``python -m tests.test_world_crouch_wall [path/to/boots.bin]`` after building.
The scenarios use real arrow/Shift keys and screen captures; memory writes
only stage the starting room/story/position or a falling start scene.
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

LEFT, UP, RIGHT, DOWN, SHIFT = 37, 38, 39, 40, 160
LEFT_DIR, RIGHT_DIR = 1, 4
SOFT_BUMP, HARD_BUMP = 14, 15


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
        scene = Path('build/scene.inc').read_text()
        fall_cursor = {}
        for side in ('left', 'right'):
            for suffix in ('', '_end'):
                name = f'world_fall_{side}{suffix}'
                fall_cursor[name] = int(re.search(rf'^{name} = (\d+)', scene, re.M)[1])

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

        def key(code, down=True):
            cmd(47, scancode=code, action=int(down))

        def tap(code, hold=4):
            key(code)
            frames(hold)
            key(code, False)

        def shot():
            return bytes(cmd(-3)['pixels'])

        def differs(first, second):
            return sum(a != b for a, b in zip(first, second, strict=True)) > 20

        def x_position():
            return (read('placement_dx') + 159) % 256

        def state():
            return (x_position(), read('world_state'), read('world_kid_combat'),
                    read('world_kid_frame'), read('world_row'), read('world_life'))

        def boot():
            cmd(2)
            frames(140)
            cmd(6)
            frames(400)

        def stage(room, x, row, direction):
            room_label = symbol(f'walk_room_{room}')
            write('walk_room', (room_label & 255, room_label >> 8))
            write('world_row', (row,))
            write('world_band_base',
                  (cmd(93, addr=symbol('world_band_table') + row, len=1)['data'][0],))
            write('placement_dx', ((x - 159) % 256,))
            write('walk_direction', (direction,))
            frames(12)
            assert state()[1:] == (0, 0, 0, row, 3), state()

        def wait_idle(limit=180):
            for _ in range(limit):
                frames(1)
                if read('world_state') == 0 and read('world_kid_combat') == 0:
                    return
            raise AssertionError(f'did not settle: {state()}')

        # --- Entry, hold, forward crawl and stand-up frames.
        boot()
        stage(3, 60, 1, RIGHT_DIR)
        standing = shot()
        key(DOWN)
        entry = {}
        entry_x = {}
        for _ in range(70):
            frames(1)
            combat, frame = read('world_kid_combat'), read('world_kid_frame')
            if combat == 10 and frame not in entry:
                # The held pose must finish drawing before the stability comparison.
                frames(5 if frame == 2 else 2)
                entry[frame] = shot()
                entry_x[frame] = x_position()
            if combat == 10 and frame == 2 and 1 in entry:
                break
        assert [entry.get(i) is not None for i in range(3)] == [True, True, True], entry
        assert [entry_x[i] for i in range(3)] == [62, 65, 65], entry_x
        assert differs(entry[0], entry[1]) and differs(entry[1], entry[2]) and differs(standing, entry[2])
        hold = shot()
        frames(80)
        assert state()[:4] == (65, 0, 10, 2), state()
        assert shot() == hold, 'holding Down restarted the crouch cycle'

        key(RIGHT)
        crawl = {}
        crawl_x = {}
        for _ in range(60):
            frames(1)
            combat, frame = read('world_kid_combat'), read('world_kid_frame')
            if combat == 10 and frame in range(3, 8) and frame not in crawl:
                frames(2)
                crawl[frame] = shot()
                crawl_x[frame] = x_position()
            if 7 in crawl and read('world_kid_frame') == 2:
                break
        assert sorted(crawl) == [3, 4, 5, 6, 7], crawl
        assert [crawl_x[i] for i in range(3, 8)] == [67, 67, 70, 74, 77], crawl_x
        assert differs(crawl[3], crawl[5]) and differs(crawl[5], crawl[7])
        key(RIGHT, False)
        frames(40)
        assert state()[:4] == (77, 0, 10, 2), state()
        stable = shot()
        frames(30)
        assert state()[:4] == (77, 0, 10, 2), state()
        assert shot() == stable, 'held forward repeated the crawl'

        key(DOWN, False)
        stand = {}
        stand_x = {}
        for _ in range(90):
            frames(1)
            combat, frame = read('world_kid_combat'), read('world_kid_frame')
            if combat == 13 and frame not in stand:
                frames(2)
                stand[frame] = shot()
                stand_x[frame] = x_position()
            if combat == 0 and read('world_state') == 0 and len(stand) == 10:
                break
        assert sorted(stand) == list(range(10)), sorted(stand)
        expected_x = [79, 79, 82, 82, 84, 84, 84, 77, 77, 77]
        assert [stand_x[i] for i in range(10)] == expected_x, stand_x
        assert len(set(stand.values())) >= 2, 'stand-up poses are not visible'
        assert state()[:4] == (77, 0, 0, 0), state()

        # A short tap still completes the full original crouch/stand sequences.
        stage(3, 60, 1, RIGHT_DIR)
        key(DOWN)
        frames(2)
        key(DOWN, False)
        seen = set()
        for _ in range(150):
            frames(1)
            seen.add((read('world_kid_combat'), read('world_kid_frame')))
            if read('world_state') == 0 and read('world_kid_combat') == 0:
                break
        assert (10, 0) in seen and (10, 2) in seen and all((13, i) in seen for i in range(10)), seen
        assert state()[:4] == (65, 0, 0, 0), state()

        # --- Crouch and stand-up beside masonry and beside an edge.
        stage(1, 197, 0, RIGHT_DIR)
        key(DOWN)
        for _ in range(50):
            frames(1)
            if read('world_kid_combat') == 10 and read('world_kid_frame') == 2:
                break
        assert x_position() == 199, x_position()
        frames(20)
        assert state()[:6] == (199, 0, 10, 2, 0, 3), state()
        key(DOWN, False)
        wait_idle()
        assert state()[:6] == (199, 0, 0, 0, 0, 3), state()

        stage(3, 48, 1, LEFT_DIR)
        key(DOWN)
        for _ in range(50):
            frames(1)
            if read('world_kid_combat') == 10 and read('world_kid_frame') == 2:
                break
        assert x_position() == 43, x_position()
        frames(20)
        assert state()[:6] == (43, 0, 10, 2, 1, 3), state()
        key(DOWN, False)
        wait_idle()
        assert state()[:6] == (43, 0, 0, 0, 1, 3), state()

        # --- Ordinary stop plays the brake sequence, not a wall bump.
        stage(3, 60, 1, RIGHT_DIR)
        key(RIGHT)
        for _ in range(40):
            frames(1)
            if read('world_state') == 2:
                break
        key(RIGHT, False)
        brake_seen = False
        for _ in range(70):
            frames(1)
            st = read('world_state')
            assert read('world_kid_combat') not in (SOFT_BUMP, HARD_BUMP)
            if st == 11:
                brake_seen = True
            if brake_seen and st == 0 and read('world_kid_combat') == 0:
                break
        assert brake_seen, 'releasing a run did not play the brake sequence'
        assert read('world_life') == 3

        # --- Soft recoil on both masonry sides; holding does not repeat it.
        boot()
        stage(1, 180, 0, RIGHT_DIR)
        key(RIGHT)
        bump = None
        before = x_position()
        for _ in range(100):
            frames(1)
            if read('world_kid_combat') == SOFT_BUMP:
                bump = x_position()
                assert bump == before - 7, (before, bump)
                break
            before = x_position()
        assert bump is not None, 'running into the right wall did not bump'
        assert bump < 200, bump
        for _ in range(80):
            frames(1)
        assert read('world_kid_combat') == 0 and read('world_state') == 0
        assert x_position() == bump, (bump, x_position())
        held = x_position()
        frames(40)
        assert x_position() == held and read('world_kid_combat') == 0
        key(RIGHT, False)
        wait_idle()
        assert read('world_life') == 3 and read('world_row') == 0

        boot()
        room4 = symbol('walk_room_4')
        write('walk_room', (room4 & 255, room4 >> 8))
        stage(4, 140, 2, LEFT_DIR)
        key(LEFT)
        bump = None
        before = x_position()
        for _ in range(100):
            frames(1)
            if read('world_kid_combat') == SOFT_BUMP:
                bump = x_position()
                assert bump == before + 7, (before, bump)
                break
            before = x_position()
        assert bump is not None, 'running into the left wall did not bump'
        for _ in range(80):
            frames(1)
        assert read('world_kid_combat') == 0 and read('world_state') == 0
        assert x_position() == bump, (bump, x_position())
        held = x_position()
        frames(40)
        assert x_position() == held and read('world_kid_combat') == 0
        key(LEFT, False)
        wait_idle()
        assert read('world_life') == 3 and read('world_row') == 2

        # --- Switching straight to the opposite held lane after a wall
        # bump keeps collision-side lockout but reverses without an empty
        # held-lane sample between the two arrow commands.
        for room, x, row, hold, other, facing, away in (
                (1, 180, 0, RIGHT, LEFT, RIGHT_DIR, -1),
                (4, 140, 2, LEFT, RIGHT, LEFT_DIR, 1)):
            boot()
            target = symbol(f'walk_room_{room}')
            restart_at(cmd, frames, listing, target, row, x, facing)
            assert read_word('walk_room') == target

            # REG05: switch on contact, not after the collision lock expires.
            key(hold)
            for approach in range(1, 101):
                frames(1)
                if read('world_kid_combat') == SOFT_BUMP:
                    break
            else:
                raise AssertionError((room, 'no wall contact', state()))
            bump = x_position()
            key(hold, False)
            key(other)
            phases = []
            for elapsed in range(15):
                pos, motion, reaction, phase, story, life = state()
                assert (story, life) == (row, 3)
                if reaction == 0:
                    # The first eligible update must be the standing turn.
                    assert (motion, pos, read('walk_direction')) == (
                        7, bump + 14 * away, LEFT_DIR if other == LEFT else RIGHT_DIR)
                    break
                assert (motion, reaction, pos) == (0, SOFT_BUMP, bump)
                if not phases or phases[-1] != phase:
                    phases.append(phase)
                frames(1)
            else:
                raise AssertionError((room, 'late wall turn', state()))
            assert phases == [0, 1, 2], phases
            key(other, False)
            wait_idle()
            assert state() == (bump + 14 * away, 0, 0, 0, row, 3)
            print(f'REG05 room {room}: contact {approach} X={bump}, '
                  f'turn +{elapsed} retraces X={x_position()}')

            # Keep the separate sustained-lock case.
            restart_at(cmd, frames, listing, target, row, x, facing)
            key(hold)
            bump = None
            for _ in range(100):
                frames(1)
                if read('world_kid_combat') == SOFT_BUMP:
                    bump = x_position()
                    break
            assert bump is not None, (room, 'did not bump')
            for _ in range(80):
                frames(1)
            assert read('world_kid_combat') == 0 and read('world_state') == 0
            assert x_position() == bump, (bump, x_position())
            frames(20)
            assert x_position() == bump, 'held collision lane was not locked'
            key(hold, False)
            key(other)
            for _ in range(100):
                frames(1)
                if (x_position() - bump) * away > 0:
                    break
            else:
                raise AssertionError(
                    f'wall lock blocked immediate reverse in room {room}: '
                    f'x {bump} -> {x_position()} state {state()}')
            key(other, False)
            wait_idle()
            assert read('world_life') == 3 and read('world_row') == row

        # --- Careful step into a wall also bumps.
        boot()
        stage(1, 185, 0, RIGHT_DIR)
        key(SHIFT)
        key(RIGHT)
        for _ in range(120):
            frames(1)
            if read('world_kid_combat') == SOFT_BUMP:
                break
        else:
            raise AssertionError('careful step into the wall did not bump')
        key(RIGHT, False)
        key(SHIFT, False)
        wait_idle()
        assert read('world_life') == 3 and read('world_row') == 0 and x_position() < 200

        # --- Hard ground bump at a strong jump phase, and air bump into a
        # wall over a gap.
        boot()
        stage(1, 120, 0, RIGHT_DIR)
        key(RIGHT)
        frames(8)
        tap(UP)
        hard_frames = {}
        for _ in range(110):
            frames(1)
            combat, frame = read('world_kid_combat'), read('world_kid_frame')
            if combat == HARD_BUMP and frame not in hard_frames:
                frames(2)
                hard_frames[frame] = shot()
            if hard_frames and combat == 0:
                break
        assert len(hard_frames) == 14, sorted(hard_frames)
        assert len(set(hard_frames.values())) >= 4, 'hard bump poses are not visible'
        key(RIGHT, False)
        wait_idle()
        assert read('world_life') == 3 and read('world_row') == 0 and x_position() < 200

        boot()
        stage(1, 88, 1, RIGHT_DIR)
        key(RIGHT)
        frames(8)
        tap(UP)
        air_hit = False
        last_x = x_position()
        for _ in range(100):
            frames(1)
            if read('world_state') == 4:
                air_hit = True
                assert read('world_kid_combat') not in (SOFT_BUMP, HARD_BUMP)
                assert read('world_life') == 3
                break
            last_x = x_position()
        key(RIGHT, False)
        assert air_hit, 'running jump into a wall over a gap did not fall'

        # --- Staged falling start: a floored wall gives the hard ground
        # bump; open air bounces off both sides and keeps falling.
        def stage_fall(room, x, row, direction, side, drift):
            room_label = symbol(f'walk_room_{room}')
            write('walk_room', (room_label & 255, room_label >> 8))
            write('world_row', (row,))
            write('world_band_base',
                  (cmd(93, addr=symbol('world_band_table') + row, len=1)['data'][0],))
            write('placement_dx', ((x - 159) % 256,))
            write('walk_direction', (direction,))
            write('world_state', (4,))
            write('world_kid_combat', (0,))
            write('world_kid_frame', (0,))
            write('world_fall_drift', (drift & 255,))
            write('world_fall_depth', (0,))
            write('world_fall_step_px', (0,))
            write('world_fall_rem', (0,))
            write('world_start_fall', (0,))
            write('world_wall_hit', (0,))
            write('cursor', (fall_cursor[f'world_fall_{side}'] & 255,
                             fall_cursor[f'world_fall_{side}'] >> 8))
            write('world_end', (fall_cursor[f'world_fall_{side}_end'] & 255,
                                fall_cursor[f'world_fall_{side}_end'] >> 8))

        boot()
        stage_fall(1, 199, 0, RIGHT_DIR, 'right', 2)
        for _ in range(30):
            frames(1)
            if read('world_kid_combat') == HARD_BUMP:
                break
        else:
            raise AssertionError('falling against a floored wall did not hard-bump')
        assert read('world_row') == 0 and read('world_life') == 3

        for room, x, row, direction, side, drift in (
                (1, 121, 1, RIGHT_DIR, 'right', 2),
                (4, 108, 2, LEFT_DIR, 'left', -2)):
            boot()
            room_label = symbol(f'walk_room_{room}')
            write('walk_room', (room_label & 255, room_label >> 8))
            stage_fall(room, x, row, direction, side, drift)
            start = x_position()
            bounced = False
            for _ in range(50):
                frames(1)
                if read('world_fall_drift') == 0 and read('world_state') == 4:
                    bounced = True
                    stable = x_position()
                    assert stable != start
                    break
            assert bounced, f'falling into the {side} wall did not bounce'
            for _ in range(6):
                frames(1)
                if read('world_state') == 4:
                    assert read('world_fall_drift') == 0
                    assert x_position() == stable, 'repeated bounce in place'
                    break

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
    print('F05 crouch entry/hold/crawl/stand, wall braking and soft/hard/air reactions: OK')
