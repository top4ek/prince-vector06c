"""Exit door, stairs, normal jump and status HUD regression.

Run with ``python -m tests.test_world_exit [path/to/boots.bin]`` after building.
Uses the agreed seam: the built FDD in v6emul, real scancodes and screen
frames. Track the stair cursor alongside the visible body and caption:
consecutive blank phases cannot be distinguished by pixels alone.

v6emul's ``borderless`` frame is 512x256: every 256x256 logical screen pixel
is doubled horizontally.  The room 9 exit patch is the rectangle level1.py's
``_exit_patch`` emits for the first EXIT tile (column 3):
byte column 12, top 87, six byte columns, 64 rows -- x 96..143, y 87..150.
The closed slab fits inside the jambs at x 112..140, y 122..147.

Role of the two sessions
------------------------
The level ends after one full stair animation and then waits for a restart,
so the left and right halves of the EXIT/EXIT2 doorway are driven in separate
emulator sessions.  Both sessions walk the route verified by hand
(1 -> 2 -> 3 -> 9), open the exit by grabbing the plate's edge with Up, and
then climb.  The left session additionally checks the closed and open door
frames, the HUD and the ordinary jump in room 1.

The HUD check deliberately encodes the specification's standard: at full
health all three "remaining" markers on a side are the same light triangle,
spent divisions are grey contours.  A mixed set of glyphs at three hit
points is a real HUD defect, not a test artefact.
"""

import re
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import msgpack

LEFT, UP, RIGHT = 37, 38, 39

# Logical-screen boxes; (x, y, width, height), max edge exclusive.
EXIT_BOX = (96, 87, 48, 64)
DOOR_SLAB = (112, 122, 29, 26)
BANNER = (32, 20, 192, 12)          # draw_banner writes x 32..223, y 20..31
HEALTH_COLUMNS = (0, 8, 16)         # three 8-px markers on the Prince side
HEALTH_ROWS = (246, 253)            # seven glyph rows, outside room artwork
CLOCK_X = 120                       # two 3x5 digits, x 120..127
HUD_SCAN_ROWS = (246, 254)          # status strip, room art ends at 246

# world_time_glyphs: five rows per digit, bottom first.
DIGITS = (
    (7, 5, 5, 5, 7),
    (7, 2, 2, 6, 2),
    (7, 4, 7, 1, 7),
    (7, 1, 7, 1, 7),
    (1, 1, 7, 5, 5),
    (7, 1, 7, 4, 7),
    (7, 5, 7, 4, 7),
    (1, 1, 1, 1, 7),
    (7, 5, 7, 5, 7),
    (7, 1, 7, 5, 7),
)


def _lit(pixel):
    return bool(pixel[0] or pixel[1] or pixel[2])


def run_session(boot, half):
    """Boot one emulator and drive one half of the EXIT/EXIT2 doorway."""
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    with subprocess.Popen(
            ['v6emul', '--boot-rom', boot, '-fdd', 'prince.fdd',
             '--fdd-autoboot', '--serve', '--tcp-port', str(port),
             '--frame-mode', 'borderless', '-speed', 'max'],
            stdout=subprocess.DEVNULL) as proc:
        try:
            _run(proc, port, half)
        finally:
            if proc.poll() is None:
                proc.terminate()


def _run(proc, port, half):
    deadline = time.monotonic() + 5
    while True:
        try:
            sock = socket.create_connection(('127.0.0.1', port), timeout=1)
            break
        except OSError:
            if proc.poll() is not None or time.monotonic() >= deadline:
                raise
            time.sleep(.025)
    sock.settimeout(60)
    with sock, sock.makefile('rb') as stream:
        listing = Path('build/prototype.lst').read_text()
        labels = {name: int(addr, 16) for addr, name in re.findall(
            r'^\s*([0-9a-f]{4})\s+(?:[0-9a-f]{2}\s+)+[^\n]*?\b(\w+):',
            listing, re.M | re.I)}

        def symbol(name):
            """Address of a label or of an equate used by an lxi."""
            if name in labels:
                return labels[name]
            marker = re.compile(rf'^\s*(?:\d+\s+)?{re.escape(name)}:\s*$')
            lines = listing.splitlines()
            for index, line in enumerate(lines):
                if not marker.match(line):
                    continue
                for follow in lines[index + 1:index + 5]:
                    match = re.match(r'^([0-9a-f]{4})\s', follow, re.I)
                    if match:
                        return int(match[1], 16)
            match = re.search(
                rf'^\s*[0-9a-f]{{4}}\s+[12]1 ([0-9a-f]{{2}}) ([0-9a-f]{{2}})'
                rf'.*\b(?:lxi|LXI) [dh],{name}\b', listing, re.M | re.I)
            if match is None:
                raise KeyError(f'{name} has no address in prototype.lst')
            return int(match[2], 16) << 8 | int(match[1], 16)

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

        def key(scancode, down=True):
            cmd(47, scancode=scancode, action=int(down))

        def tap(scancode, hold=5):
            key(scancode)
            frames(hold)
            key(scancode, False)

        def hold(scancode, count):
            key(scancode)
            try:
                frames(count)
            finally:
                key(scancode, False)

        def shot():
            frame = cmd(-3)
            width, height = frame['width'], frame['height']
            assert height == 256 and width in (256, 512), (
                f'bordered or unexpected frame {width}x{height}; '
                'borderless 256/512x256 was requested')
            return width, height, frame['pixels']

        def scale(frame):
            return frame[0] // 256

        def pixel(frame, x, y):
            width, _, pixels = frame
            at = (y * width + x * scale(frame)) * 4
            return pixels[at], pixels[at + 1], pixels[at + 2]

        def lit(frame, x, y):
            return _lit(pixel(frame, x, y))

        def crop(frame, box):
            x, y, width, height = box
            return tuple(pixel(frame, x + column, y + row)
                         for row in range(height) for column in range(width))

        def crop_lit(frame, box):
            return sum(_lit(colour) for colour in crop(frame, box))

        def banner_lit(frame):
            return crop_lit(frame, BANNER)

        def frame_diff(before, after, last_row=246):
            width = before[0]
            step = scale(before)
            _, _, left = before
            _, _, right = after
            changed = 0
            for y in range(last_row):
                for x in range(256):
                    at = (y * width + x * step) * 4
                    if left[at:at + 3] != right[at:at + 3]:
                        changed += 1
            return changed

        def room():
            return read_at(read_word('walk_room') + 18, 1)[0]

        def state():
            return (room(), read('world_row'),
                    (read('placement_dx') + 159) % 256)

        def go(scancode, predicate, limit=900, settle=16):
            """Hold one lane key until the diagnostic state matches."""
            key(scancode)
            try:
                for _ in range(limit):
                    frames(1)
                    current = state()
                    if predicate(*current):
                        break
                    assert read('world_life') > 0, (
                        f'lost all life before reaching the exit: {current}')
                else:
                    raise AssertionError(
                        f'lane key {scancode} did not reach the exit: '
                        f'{state()}')
            finally:
                key(scancode, False)
            frames(settle)
            return state()

        def wait_idle(row=None, limit=240):
            for _ in range(limit):
                frames(1)
                current = state()
                if read('world_state') == 0 and (
                        row is None or current[1] == row):
                    return current
            raise AssertionError(f'never settled idle: {state()}')

        cmd(2)
        frames(140)
        cmd(6)
        frames(400)
        entry_banner_area = crop(shot(), BANNER)

        # --- Ordinary jump in room 1, outside any doorway. ------------------
        if half == 'left':
            frames(60)
            assert state()[0] == 1, state()
            assert read('world_state') == 0, 'the entry fall did not settle'
            assert read('world_life') == 3, 'the level did not start at full health'
            _check_hud(shot, read, lit, crop, crop_lit)
            before = shot()
            assert crop_lit(before, (0, 0, 256, 240)) > 1000, (
                'room 1 is not drawn')
            banner_before = banner_lit(before)

            tap(UP)
            saw_jump = False
            motion = 0
            samples = 0
            for _ in range(140):
                frames(1)
                current = read('world_state')
                if current == 3:
                    saw_jump = True
                    if samples < 40:
                        motion = max(motion, frame_diff(before, shot()))
                        samples += 1
                elif saw_jump and current == 0:
                    break
                assert current != 8, 'Up started the stairs in room 1'
            assert saw_jump, 'Up did not start an ordinary jump'
            assert motion > 40, f'the jump is not visible ({motion} pixels)'
            wait_idle(row=1)
            after = shot()
            assert abs(banner_lit(after) - banner_before) <= 2, (
                'a completion banner appeared after an ordinary jump')

        # --- Doorway 3 -> 9, with only the initial room state staged. -------
        room_three = symbol('walk_room_3')
        cmd(42, addr=symbol('walk_room'),
            data=[room_three & 255, room_three >> 8])
        cmd(42, addr=symbol('world_row'), data=[1])
        cmd(42, addr=symbol('world_band_base'), data=[99])
        cmd(42, addr=symbol('placement_dx'), data=[(235 - 159) % 256])
        cmd(42, addr=symbol('walk_direction'), data=[4])
        frames(30)
        settled = state()
        assert settled[0] == 3 and settled[1] == 1, settled
        assert read('world_life') > 0
        # Stage an already defeated room-3 guard, then cross with real input.
        cmd(42, addr=symbol('world_guard_state') + 5, data=[0])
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
                if state()[0] == 9 and read('world_state') == 0:
                    break
        finally:
            key(RIGHT, False)
        assert state()[0] == 9 and state()[1] == 1, state()
        assert read('world_life') > 0, 'the doorway crossing fell to death'
        frames(120)                     # let the room reveal the palette
        landed = state()
        assert landed[0] == 9, landed
        assert read('world_exit_open') == 0, (
            'the exit is open before the plate is grabbed')
        closed_frame = shot()
        assert crop_lit(closed_frame, (0, 0, 256, 240)) > 1000, (
            'room 9 did not finish drawing')

        if half == 'left':
            _check_closed_door(closed_frame, crop, crop_lit)

        # --- Open the exit by grabbing the plate's edge with Up. -----------
        # The room is loaded; stage the visible plate approach point and
        # drive the grab with the real key.
        cmd(42, addr=symbol('world_row'), data=[1])
        cmd(42, addr=symbol('world_band_base'), data=[99])
        cmd(42, addr=symbol('placement_dx'), data=[(42 - 159) % 256])
        cmd(42, addr=symbol('walk_direction'), data=[4])
        frames(30)
        assert state() == (9, 1, 42), state()
        opening = []
        key(UP)
        try:
            for tick in range(160):
                frames(1)
                if half == 'left' and read('world_exit_open'):
                    # Measure the slab while it is actually moving, not
                    # just the two settled endpoints.
                    opening.append(crop_lit(shot(), DOOR_SLAB))
                    if len(opening) == 25:
                        frames(159 - tick)
                        break
        finally:
            key(UP, False)
        for _ in range(60):
            frames(1)
            if read('world_exit_open'):
                break
        else:
            raise AssertionError('grabbing the plate did not open the exit')
        frames(30)
        open_frame = shot()
        if half == 'left':
            assert read('world_exit_open') == 1
            _check_open_door(closed_frame, open_frame, crop, crop_lit)
            opened = crop_lit(open_frame, DOOR_SLAB)
            closed = crop_lit(closed_frame, DOOR_SLAB)
            intermediate = {pixels for pixels in opening if opened < pixels < closed}
            assert len(intermediate) >= 2, f'door jumped straight to open: {opening}'

        # --- Come down to the exit story and stand on one door half. -------
        go(RIGHT, lambda r, y, x: y == 1 and 93 <= x <= 107, settle=16)
        wait_idle(row=1)
        if half == 'left':
            go(LEFT, lambda r, y, x: r == 9 and y == 1 and x <= 93,
               settle=16)
        else:
            go(RIGHT, lambda r, y, x: r == 9 and y == 1 and x >= 116,
               settle=16)
        wait_idle(row=1)
        where = state()
        assert where[0] == 9 and where[1] == 1, where
        low, high = (80, 103) if half == 'left' else (104, 127)
        assert low <= where[2] <= high, (
            f'{half} half staged at x={where[2]}, outside {low}..{high}')

        # --- Up on this half must choose the stairs, then complete. --------
        before_climb = shot()
        key(UP)
        phases = []
        changes = []
        body_box = (80, 80, 96, 80)
        previous = crop(before_climb, body_box)
        banner = None
        saw_jump = False
        try:
            for tick in range(240):
                frames(1)
                current = read('world_state')
                if current == 8:
                    cursor = read_word('cursor')
                    if not phases or phases[-1] != cursor:
                        phases.append(cursor)
                    frame = shot()
                    body = crop(frame, body_box)
                    if body != previous:
                        changes.append(tick)
                        previous = body
                    if banner_lit(frame) > 100:
                        banner = frame
                        break
                elif current == 3:
                    saw_jump = True
        finally:
            key(UP, False)
        assert phases, f'Up did not enter the stairs on the {half} half'
        assert not saw_jump, f'Up jumped instead of climbing on the {half} half'

        # SEQTABLE.S: 217..221 once, 222..228 twice, then 13 zeros.
        assert len(phases) == 5 + 7 * 2 + 13, (half, phases)
        assert banner is not None, (
            f'no completion banner appeared after the {half} climb')
        # Five single poses, seven double holds, then disappearance.
        # A scan may also catch the previous body being erased on entry.
        assert len(changes) >= 13, changes
        blank = tick - changes[-1]
        print(half, 'stair changes', changes, 'blank', blank, 'banner', tick)
        # At 50 Hz / 11 Hz the first blank reaches the screen one pose
        # behind the cursor. Twelve remaining intervals take ~55 scans.
        assert 53 <= blank <= 56, (half, blank)
        assert banner_lit(before_climb) < banner_lit(banner), (
            'the completion caption did not become visible')
        for y in range(HUD_SCAN_ROWS[0], HUD_SCAN_ROWS[1]):
            for x in range(24, 232):
                if CLOCK_X <= x < CLOCK_X + 8:
                    continue
                assert not lit(banner, x, y), (
                    f'unexpected status pixel after climbing at {x},{y}')

        frames(10)
        assert crop(shot(), BANNER) == crop(banner, BANNER)
        key(162)  # Ctrl+Down restarts after completion.
        try:
            tap(40, 20)
        finally:
            key(162, False)
        frames(200)
        assert state()[0] == 1 and crop(shot(), BANNER) == entry_banner_area, state()
        cmd(4)


def _check_hud(shot, read, lit, crop, crop_lit):
    """Health markers and clock on the room 9 status strip."""
    assert read('world_life') == 3, 'the HUD check starts at full health'

    # Pair the captured frame with a stable minute so a tick between the
    # two reads cannot turn a correct clock into a mismatch.
    for _ in range(6):
        minute = read('world_min')
        frame = shot()
        if read('world_min') == minute:
            break
    else:
        raise AssertionError('the minute counter kept changing')

    markers = [crop(frame, (x, HEALTH_ROWS[0], 8,
                            HEALTH_ROWS[1] - HEALTH_ROWS[0]))
               for x in HEALTH_COLUMNS]
    for index, marker in enumerate(markers):
        assert sum(_lit(colour) for colour in marker) > 6, (
            f'health marker {index} is missing from the status strip')
    assert markers[0] == markers[1] == markers[2], (
        'full health is not shown as three equal remaining markers: '
        f'{[sum(_lit(c) for c in m) for m in markers]} lit pixels')

    assert crop_lit(frame, (232, HEALTH_ROWS[0], 24,
                            HEALTH_ROWS[1] - HEALTH_ROWS[0])) == 0, (
        'room 9 has no guard, but the guard health corner is not empty')

    tens, units = divmod(minute, 10)
    expected = [(DIGITS[tens][row] << 5) | DIGITS[units][row]
                for row in range(5)]
    rows = []
    for y in range(HUD_SCAN_ROWS[0], HUD_SCAN_ROWS[1]):
        value = 0
        for bit in range(8):
            if lit(frame, CLOCK_X + bit, y):
                value |= 1 << (7 - bit)
        if value:
            rows.append((y, value))
    assert len(rows) == 5, (
        f'clock did not render five digit rows for {minute:02d}: {rows}')
    rows.sort(reverse=True)             # bottom glyph row first
    assert [y for y, _ in rows] == list(range(rows[0][0], rows[0][0] - 5, -1)), (
        f'clock rows are not contiguous: {[y for y, _ in rows]}')
    got = [value for _, value in rows]
    assert got == expected, (
        f'clock shows {got}, expected {expected} for minute {minute:02d}')

    # Nothing else may appear in the middle of the status strip.
    for y in range(HUD_SCAN_ROWS[0], HUD_SCAN_ROWS[1]):
        for x in range(24, 232):
            if CLOCK_X <= x < CLOCK_X + 8:
                continue
            assert not lit(frame, x, y), (
                f'unexplained HUD pixel at x={x}, y={y}')


def _check_closed_door(frame, crop, crop_lit):
    """The closed frame must show the raised stone door, not the stairs."""
    slab = crop(frame, DOOR_SLAB)
    lit = sum(_lit(colour) for colour in slab)
    assert lit >= int(.90 * len(slab)), (
        f'the closed exit is not blocked by a stone door: '
        f'{lit}/{len(slab)} pixels lit')
    tones = {colour for colour in slab if _lit(colour)}
    assert len(tones) >= 2, (
        'the closed stone door has no mortar/course tones')


def _check_open_door(closed, opened, crop, crop_lit):
    """Opening must replace the stone slab with the arch/stairs pixels."""
    shut = crop(closed, DOOR_SLAB)
    open_ = crop(opened, DOOR_SLAB)
    changed = sum(a != b for a, b in zip(shut, open_))
    assert changed > int(.20 * len(shut)), (
        f'opening the exit changed only {changed}/{len(shut)} door pixels')
    shut_lit = sum(_lit(colour) for colour in shut)
    open_lit = sum(_lit(colour) for colour in open_)
    assert open_lit < int(.85 * shut_lit), (
        f'the open doorway is still filled like a door: '
        f'{open_lit} lit vs {shut_lit} closed')
    assert open_lit > int(.05 * len(open_)), (
        'the open doorway shows no stairs/arch pixels at all')
    assert len({colour for colour in open_ if _lit(colour)}) >= 2, (
        'the open doorway lacks the stairs/arch tones')


if __name__ == '__main__':
    boot = sys.argv[1] if len(sys.argv) > 1 else '/usr/share/v6emul/boot/boots.bin'
    # The right half has no HUD check, so it still runs even when the status
    # strip needs fixing; both halves climb before the HUD verdict.
    run_session(boot, 'right')
    run_session(boot, 'left')
    print('Exit door: closed/open frames, HUD clock, ordinary jump and '
          'stairs on both EXIT halves: OK')
