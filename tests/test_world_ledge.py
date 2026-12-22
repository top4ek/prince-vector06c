"""Ledge grab, pull-up, let-go and the exit plate's grabbable edge.

Run with ``python -m tests.test_world_ledge [path/to/boots.bin]`` after building.

Seam: the built FDD in v6emul, real arrow keys, and the picture the player
sees. Memory writes stage the starting room, story, position and facing and
read diagnostics; the pass criteria are the sprites and the exit arch.

Room 9 is the exit room. Its exit plate is block 0 (story 0, column 0):
``world_plate_tiles`` lists (9,0) and ``world_button_links`` lists
(9,0,0,+1), so pressing that tile calls ``world_activate_exit``. Story 1
below the plate is walkable; one story above is the plate's walkable lip.
The world geometry is ROOM_X=8, TILE_WIDTH=24 and story landings
68/150/232. On story 1 the visible floor starts at x=34. The right-facing
jump from x=42 and the mirrored left-facing jump from x=36 reach the same
hand column (x-4 or x+2) and both put the grabbed foot on column 0, the
tile linked to the exit. ``world_ledge_found`` presses the plate with
``world_press_tile`` before the pull-up starts.

Shift holds a hang; releasing it (or a fresh Down) lets go, and Up pulls
up. Down with the back to an exposed shelf edge climbs down into a hang
without immediately moving to the lower story. The game screen is sampled
in its own 256x256 coordinates; the emulator frame may add a border and
repeat pixels horizontally, so the region helper derives the border and
scale from the frame dimensions.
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
SHIFT = 160
LEFT_DIR, RIGHT_DIR = 1, 4

# Game-screen boxes (x0, x1, y0, y1).
EXIT_BOX = (96, 144, 87, 151)    # room 9 exit patch, 48x64 at row 1
LOWER_BOX = (4, 64, 60, 152)     # hanging / standing on story 1
UPPER_BOX = (2, 80, 2, 68)       # standing on story 0 after the pull-up
PLATE_BOX = (8, 32, 68, 77)      # room 9 block 0 plate patch, 24x9

RIGHT_GRAB_X = 42  # keyboard-verified: exit opens and the Prince climbs
LEFT_GRAB_X = 36   # same hand column facing the other way


def crop(frame, box):
    """RGB triples of a game-screen box, mapped into the emulator frame."""
    x0, x1, y0, y1 = box
    width, height = frame['width'], frame['height']
    pixels = frame['pixels']
    border = (height - 256) // 2
    scale_y = (height - 2 * border) // 256
    scale_x = (width - 2 * border) // 256
    assert border >= 0 and scale_x >= 1 and scale_y >= 1, frame
    out = []
    for y in range(y0, y1):
        row = (border + scale_y * y) * width
        for x in range(x0, x1):
            p = (row + border + scale_x * x) * 4
            out.append((pixels[p], pixels[p + 1], pixels[p + 2]))
    return tuple(out)


def differences(first, second):
    return sum(1 for a, b in zip(first, second, strict=True) if a != b)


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
        lines = listing.splitlines()
        labels = {name: int(addr, 16) for addr, name in re.findall(
            r'^\s*([0-9a-f]{4})\s+(?:[0-9a-f]{2}\s+)+[^\n]*?\b(\w+):',
            listing, re.M | re.I)}

        def symbol(name):
            """Address of a label, including labels printed on their own line."""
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
            raise KeyError(f'{name} has no address in prototype.lst')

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

        def frame():
            return cmd(-3)

        def region(box):
            return crop(frame(), box)

        def settled(box, step=6, limit=20):
            """Wait for the palette reveal / patch stream to stop changing."""
            previous = region(box)
            for _ in range(limit):
                frames(step)
                current = region(box)
                if current == previous:
                    return current
                previous = current
            return previous

        def x_position():
            return (read('placement_dx') + 159) % 256

        def room():
            pointer = read_word('walk_room')
            return cmd(93, addr=pointer + 18, len=1)['data'][0]

        def stage(x, row, direction):
            # Initial conditions only: put the Prince on the room-9 story
            # and facing used by the scenario. The interactions themselves
            # are driven by arrow keys.
            write('world_row', (row,))
            write('world_band_base',
                  (cmd(93, addr=symbol('world_band_table') + row,
                       len=1)['data'][0],))
            write('placement_dx', ((x - 159) % 256,))
            write('walk_direction', (direction,))
            frames(12)
            assert read('world_state') == 0, 'staging left the Prince busy'
            assert read('world_row') == row, 'staging lost the story'
            assert x_position() == x, (x_position(), x)

        def wait_idle(row, limit=120):
            for _ in range(limit):
                if read('world_state') == 0:
                    return
                frames(1)
            raise AssertionError(
                f'no idle on story {row}: state {read("world_state")}')

        def enter_exit_room():
            """Cross a real doorway into room 9 so its art is staged."""
            room_three = symbol('walk_room_3')
            write('walk_room', (room_three & 255, room_three >> 8))
            stage(235, 1, RIGHT_DIR)
            key(RIGHT)
            for _ in range(60):
                frames(1)
                if read('world_state') == 2:
                    break
            key(UP)
            frames(4)
            key(UP, False)
            try:
                for _ in range(180):
                    frames(1)
                    if room() == 9 and read('world_state') == 0:
                        break
            finally:
                key(RIGHT, False)
            assert room() == 9, 'the right seam did not lead to room 9'
            assert read('world_row') == 1, 'the doorway changed the story'
            assert read('world_life') > 0, 'the doorway crossing fell to death'
            wait_idle(1)
            # show_walk_room hides the picture until the new actor commit;
            # let the palette reveal finish before sampling the exit box.
            frames(40)

        def grab(expected_exit):
            """Hold Up until the hanging state appears; release Up at once."""
            key(UP)
            try:
                for _ in range(120):
                    frames(1)
                    if read('world_state') == 5:
                        break
                else:
                    raise AssertionError('Up never produced a hanging grab')
                # world_find_ledge moves world_row to the target story while
                # it scans; a read during the jump can catch that temporary
                # value, so only the settled hang is checked here.
                assert read('world_row') == 1, 'the grab did not return to story 1'
                assert read('world_exit_open') == expected_exit, (
                    'the grabbed edge did not press the exit plate')
            finally:
                key(UP, False)
            frames(1)

        def descend(side, row):
            # SEQTABLE.S climbdown uses selected frames from the 135..149
            # bank. Sample every retrace, collapsing only held poses.
            scene = Path('build/scene.inc').read_text()
            climb = int(re.search(rf'^world_climb_{side} = (\d+)$', scene, re.M)[1])
            stride = int(re.search(r'^pose_size = (\d+)$', scene, re.M)[1])
            descent = []
            key(SHIFT)
            key(DOWN)
            for _ in range(120):
                frames(1)
                state = read('world_state')
                if state == 5:
                    break
                if state == 10:
                    pose, remainder = divmod(read_word('cursor') - climb, stride)
                    assert not remainder
                    sample = 135 + pose, read('world_row') - row
                    if not descent or descent[-1] != sample:
                        descent.append(sample)
            else:
                raise AssertionError(('no hang', side, descent))
            assert descent == [(148, 0), (145, 0), (144, 0), (143, 0),
                               (142, 0), (141, 0), (140, 1), (138, 1),
                               (136, 1)], descent
            assert read('world_row') == row + 1

        cmd(2)
        frames(140)
        cmd(6)
        frames(400)
        try:
            # --- Story 1, room 9: closed exit, plate edge above column 0.
            enter_exit_room()
            assert read('world_exit_open') == 0, 'the exit started open'

            # --- Facing right (the keyboard-verified spot): the jump-up
            # hand meets the plate lip and opens the exit before any pull-up.
            stage(RIGHT_GRAB_X, 1, RIGHT_DIR)
            standing_right = settled(LOWER_BOX)
            closed = settled(EXIT_BOX)
            plate_released = settled(PLATE_BOX)
            key(SHIFT)
            grab(expected_exit=1)
            # Hold the hang. The deferred erase and hang commit settle in
            # about 30 frames; sampling before that can catch the erased
            # standing pose instead of the plate.
            frames(40)
            assert read('world_state') == 5, 'the grab ended too early'
            hang_right = settled(LOWER_BOX)
            open_at_grab = settled(EXIT_BOX)
            plate_hang = settled(PLATE_BOX, step=10)
            assert read('world_state') == 5, 'the hang did not hold'
            # The press must stay on screen while the Prince hangs, before
            # any pull-up. The released and pressed plate frames differ at
            # 41 pixels in this box; the hanging hand can only add to that.
            plate_delta = differences(plate_released, plate_hang)
            assert plate_delta > 30, (
                'the pressed exit plate is not visible while hanging',
                plate_delta)
            assert differences(standing_right, hang_right) > 300, (
                'no right-facing hanging sprite')
            assert differences(closed, open_at_grab) > 200, (
                'the exit arch stayed closed on the screen')

            # Climb up on the right-facing grab so the Prince returns to
            # story 0 idle before the mirrored story-1 setup.
            key(UP)
            try:
                climbed_right = False
                interrupted = set()
                for _ in range(180):
                    frames(1)
                    if read('world_state') == 6 and read('world_row') not in interrupted:
                        # Releasing the grip and pressing Down cannot abort
                        # a committed climb on either side of UP.
                        interrupted.add(read('world_row'))
                        key(SHIFT, False)
                        key(UP, False)
                        key(DOWN)
                        try:
                            frames(5)
                            assert read('world_state') == 6
                        finally:
                            key(DOWN, False)
                    if read('world_row') == 0 and read('world_state') == 0:
                        climbed_right = True
                        break
            finally:
                key(UP, False)
            assert interrupted == {0, 1} and climbed_right, 'input cancelled the committed pull-up'
            frames(30)
            assert read('world_row') == 0 and read('world_state') == 0
            assert read('world_kid_combat') == 0, 'Down was buffered into a crouch'

            # --- Facing left: the mirrored grab uses the other hand and
            # landing path; holding Up then pulls the Prince onto story 0.
            stage(LEFT_GRAB_X, 1, LEFT_DIR)
            standing_left = settled(LOWER_BOX)
            key(SHIFT)
            grab(expected_exit=1)
            assert read('world_state') == 5, 'the left grab ended too early'
            hang_left = settled(LOWER_BOX)
            upper_hang = settled(UPPER_BOX)
            assert differences(standing_left, hang_left) > 300, (
                'no left-facing hanging sprite')

            key(UP)                 # pull up; the climb ignores fine input
            try:
                climbed = False
                for _ in range(180):
                    frames(1)
                    if read('world_row') == 0 and read('world_state') == 0:
                        climbed = True
                        break
            finally:
                key(UP, False)
            assert climbed, 'holding Up on the ledge did not pull the Prince up'
            key(SHIFT, False)
            assert room() == 9, 'the pull-up changed the room'
            upper_climbed = settled(UPPER_BOX)
            assert differences(upper_hang, upper_climbed) > 300, (
                'the Prince is not visible on the upper story after the pull-up')
            assert read('world_exit_open') == 1, 'the exit closed after the climb'
            open_after_climb = settled(EXIT_BOX)
            assert differences(open_after_climb, open_at_grab) <= 16, (
                'the open exit frame changed after the climb')

            # --- Down with the back to an exposed edge: climb down and
            # hang from the shelf lip instead of stepping off into a fall.
            # Holding Down through the transition must not repeat or drop;
            # Shift keeps the hang and Up pulls back onto the story above.
            stage(35, 0, LEFT_DIR)
            standing_shelf = settled(LOWER_BOX)
            life = read('world_life')
            descend('left', 0)
            try:
                # Keep Down held: the fresh press was consumed once and the
                # Shift-held hang must persist.
                frames(15)
                assert read('world_state') == 5, 'holding Down repeated the climb-down'
            finally:
                key(DOWN, False)
            frames(20)
            assert read('world_state') == 5, 'the climb-down hang ended too early'
            hang_shelf = settled(LOWER_BOX)
            assert differences(standing_shelf, hang_shelf) > 300, (
                'no visible hanging sprite after the climb-down')
            key(UP)
            try:
                climbed_down = False
                for _ in range(180):
                    frames(1)
                    if read('world_row') == 0 and read('world_state') == 0:
                        climbed_down = True
                        break
            finally:
                key(UP, False)
                key(SHIFT, False)
            assert climbed_down, 'Up did not pull up from the climbed-down hang'
            assert 18 <= x_position() <= 41, (
                'the climb-down return left the shelf', x_position())
            assert read('world_exit_open') == 1, 'the climb-down closed the exit'

            # --- Releasing Shift from the climb-down hang lets go and lands
            # on the lower story without an extra story of damage.
            stage(35, 0, LEFT_DIR)
            life = read('world_life')
            key(SHIFT)
            key(DOWN)
            try:
                for _ in range(240):
                    frames(1)
                    if read('world_state') == 5:
                        break
                else:
                    raise AssertionError('the back-edge descent did not hang')
            finally:
                key(DOWN, False)
            frames(10)
            key(SHIFT, False)
            landed = False
            for _ in range(120):
                frames(1)
                if read('world_state') == 0 and read('world_row') == 1:
                    landed = True
                    break
            assert landed, 'releasing Shift did not drop to the lower story'
            assert read('world_life') == life, 'the short drop from the hang hurt'

            # --- A fresh Down while Shift holds releases the hang too.
            stage(35, 0, LEFT_DIR)
            key(SHIFT)
            key(DOWN)
            try:
                for _ in range(240):
                    frames(1)
                    if read('world_state') == 5:
                        break
                else:
                    raise AssertionError('the back-edge descent did not hang again')
            finally:
                key(DOWN, False)
            frames(10)
            key(DOWN)
            try:
                landed = False
                for _ in range(120):
                    frames(1)
                    if read('world_state') == 0 and read('world_row') == 1:
                        landed = True
                        break
            finally:
                key(DOWN, False)
                key(SHIFT, False)
            assert landed, 'a fresh Down did not release the climb-down hang'

            # --- Release Shift on the plate edge without pulling up. The
            # pillar below is not visible floor, so the Prince falls rather
            # than standing inside it; the opened exit stays open during the fall.
            stage(RIGHT_GRAB_X, 1, RIGHT_DIR)
            key(SHIFT)
            grab(expected_exit=1)
            frames(20)
            key(SHIFT, False)
            fell = False
            for _ in range(120):
                frames(1)
                if read('world_state') == 4:
                    fell = True
                    break
            assert fell, 'releasing Shift on the plate edge did not start a fall'
            assert read('world_exit_open') == 1, 'releasing closed the exit'

            # The two sides of the gap in room 8: the right lip is solid,
            # the left lip (block 13) detaches even with Shift held.
            for x, direction, side in ((149, RIGHT_DIR, 'right'), (107, LEFT_DIR, 'left')):
                restart_at(cmd, frames, listing, symbol('walk_room_8'), 1, x, direction)
                frames(1)
                assert room() == 8
                descend(side, 1)
                key(DOWN, False)
                if direction == RIGHT_DIR:
                    frames(15)
                    assert read('world_state') == 5
                    key(SHIFT, False)
                for _ in range(20):
                    frames(1)
                    if read('world_state') == 4:
                        break
                else:
                    raise AssertionError(('no fall from lip', side))
                key(SHIFT, False)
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
    print('Ledge: left and right grab at the plate lip, exit opens on the '
          'grab, stays open after release, pull-up lands on the upper story: OK')
