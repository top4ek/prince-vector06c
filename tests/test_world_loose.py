"""Loose floor regression: rattle, collapse, hole.

Run with ``python -m tests.test_world_loose [path/to/boots.bin]`` after building.
Uses the agreed seam: the built FDD in v6emul, drive letters and screen
frames. Memory writes only stage the Prince on the start room's bottom
story; the pass criteria are the state the player sees and the pixels in
the loose tile's box.

Room 1 block 26 is the first world loose tile (row 2, column 6). The
tile box in screen coordinates is x 152..175, y 222..245: one row of
walkway above the floor prop plus the whole 23-row block, which is the
patch rectangle level1._loose_patch emits.
"""

import re
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import msgpack

LEFT, UP, DOWN = 37, 38, 40
TILE_X = (152, 176)
TILE_Y = (222, 246)
JOLT = range(0x11, 0x1A)
FALLING = range(0x21, 0x2A)  # nine accelerated steps from room 1 to room 2
HOLE = 0xFF


def crop(frame, x_range=TILE_X, y_range=TILE_Y):
    """RGB triples of the tile box in v6emul's bordered RGBX frame."""
    pixels, width, height = frame['pixels'], frame['width'], frame['height']
    scale_x = (width - 32) // 256
    scale_y = (height - 32) // 256
    assert scale_x > 0 and scale_y > 0, (width, height)
    left = (width - 256 * scale_x) // 2
    top = (height - 256 * scale_y) // 2
    out = []
    for y in range(*y_range):
        row = (top + y * scale_y) * width * 4
        for x in range(*x_range):
            p = row + (left + x * scale_x) * 4
            out.append((pixels[p], pixels[p + 1], pixels[p + 2]))
    return out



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
            r'^\s*([0-9a-f]{4}) +[^\n]*?\b(\w+):', listing, re.M | re.I)}

        def symbol(name):
            """Address of a label or of an equate used by an lxi."""
            if name in labels:
                return labels[name]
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

        def write(name, values):
            cmd(42, addr=symbol(name), data=list(values))

        def key(scancode, down=True):
            cmd(47, scancode=scancode, action=int(down))

        def shot():
            return crop(cmd(-3))

        def place(x, row):
            # Memory staging is allowed by the spec; the floor probe still
            # has to accept the spot, and the band table keeps the sprite
            # on the chosen story.
            write('world_row', (row,))
            write('world_band_base',
                  (cmd(93, addr=symbol('world_band_table') + row, len=1)['data'][0],))
            write('placement_dx', ((x - 159) % 256,))
            frames(12)
            assert (read('world_row'), read('world_state')) == (row, 0)

        loose = 0                       # world_loose_tiles[0] is (1, 26)
        loose_state = symbol('world_loose_state')

        def board():
            return cmd(93, addr=loose_state + loose, len=1)['data'][0]

        cmd(2)
        frames(140)
        cmd(6)
        frames(400)
        try:
            # Jump on the solid neighbour; the nearby board must rattle
            # visibly and settle without losing its support.
            place(204, 2)
            # Keep the jumping sprite out of the control strip. Include the
            # full neighbouring cells below its feet and the pillar at left.
            def strip(frame):
                return (crop(frame, (128, 152), TILE_Y)
                        + crop(frame, (176, 184), TILE_Y)
                        + crop(frame, (184, 200), (235, 246))
                        + crop(frame, (152, 158), (222, 228))
                        + crop(frame, (175, 176), (242, 246)))

            before = strip(cmd(-3))
            resting_tile = shot()
            assert board() == 0, board()
            key(UP)
            phases = []
            pictures = []
            for tick in range(160):
                if tick == 16:
                    key(UP, False)
                frames(1)
                state = board()
                frame = cmd(-3)
                assert strip(frame) == before, f'masonry moved at retrace {tick + 1}'
                current = crop(frame)
                if state:
                    assert state < 0x10 and read('world_state') == 0, (tick, state)
                    if not phases or phases[-1] != state:
                        phases.append(state)
                if phases:
                    lip = crop(frame, (164, 174), (240, 246))
                    if not pictures or pictures[-1] != lip:
                        pictures.append(lip)
                    if not state and current == resting_tile:
                        break
            assert len(phases) == 4, phases
            assert state == 0 and current == resting_tile, 'rattle did not settle cleanly'
            assert len(pictures) >= 5, 'missing visible rattle phases'

            # --- Contact: walk onto the board, stop on it, let it give way.
            place(188, 2)
            intact = shot()
            samples = []
            key(LEFT)
            triggered = False
            for _ in range(120):
                frames(1)
                state = board()
                samples.append((state, read('world_state'), shot()))
                if state:
                    key(LEFT, False)
                    triggered = True
                    break
            assert triggered, 'walking left never touched the loose tile'
            assert samples[-1][0] in JOLT, samples[-1][0]

            key(DOWN)
            crouched = False
            for _ in range(160):
                frames(1)
                state = board()
                crouched |= read('world_kid_combat') == 10
                samples.append((state, read('world_state'), shot()))
                if state == HOLE:
                    break
            key(DOWN, False)
            assert crouched, 'Down did not crouch on the intact board'
            states = [s for s, _, _ in samples]
            assert any(s in JOLT for s in states), 'no contact jolt'
            assert any(s in FALLING for s in states), 'no falling frames'
            assert states[-1] == HOLE, 'the board never became a hole'

            # BREAKLOOSE starts at 1; animfloor converts phase 10 to space.
            first_fall = states.index(FALLING.start)
            countdown = [s for i, s in enumerate(states[:first_fall])
                         if s and s != states[i - 1]]
            assert countdown == list(JOLT), countdown
            assert all(w != 4 for _, w, _ in samples[:first_fall])
            assert samples[first_fall][1] == 4, 'late support loss'
            darkness = [img.count((0, 0, 0)) for _, _, img in samples[:first_fall + 1]]
            assert max(darkness[:-1]) < darkness[-1] - 100, darkness
            print('walk: contact, gap, darkest intact, gap pixels:',
                  states.index(JOLT.start) + 1, first_fall + 1, max(darkness[:-1]), darkness[-1])

            # Screen: the board must move, and the opening must be the dark
            # colour that replaces the floor.
            fall_frames = {tuple(img) for s, _, img in samples if s in FALLING}
            assert len(fall_frames) > 1, 'falling frames look identical'
            # The Prince follows this plank into room 2. Compare the opening
            # while room 1 is still on screen, not room 2's floor at the same X/Y.
            assert any(img.count((0, 0, 0)) > intact.count((0, 0, 0)) + 100
                       for img in fall_frames), 'the plank left no visible opening'

            # Room 2, column 6: the landing sprite briefly covers the middle
            # of the debris row just above the first walkway (y=150).
            def visible_chips():
                row = crop(cmd(-3), TILE_X, (149, 150))
                return [x for x, pixel in enumerate(row) if pixel == (128, 128, 128)]

            settled = visible_chips()
            assert settled == [2, 5, 8, 11, 14, 17, 20], settled
            for _ in range(40):
                frames(1)
                chips = visible_chips()
                if chips != settled:
                    assert chips == [2, 5, 17, 20], chips
                    break
            else:
                raise AssertionError('landing never covered the lower walkway debris')
            frames(40)
            assert visible_chips() == settled, 'landing damaged the debris row'

            # Leave before separation; watch the board detach behind us.
            cmd(6)
            frames(400)
            place(188, 2)
            key(LEFT)
            phases = []
            departed = False
            for tick in range(140):
                frames(1)
                state = board()
                x = (159 + read('placement_dx')) % 256
                if state in JOLT:
                    if not phases or phases[-1] != state:
                        phases.append(state)
                    if x < TILE_X[0] and not departed:
                        key(LEFT, False)
                        departed = True
                        print('left panel:', tick + 1, x, state)
                if state in FALLING:
                    assert departed and read('world_state') != 4, (tick, x, phases)
                    assert phases == list(JOLT), phases
                    assert shot().count((0, 0, 0)) > intact.count((0, 0, 0)) + 100
                    print('gap after departure:', tick + 1, x)
                    break
            else:
                raise AssertionError('leaving cancelled collapse')

            # Start a fresh level and land on the board's left edge. The
            # adjacent solid tile must not hold the Prince over the hole.
            cmd(2)
            frames(140)
            cmd(6)
            frames(400)
            place(220, 2)
            key(LEFT)
            key(UP)
            frames(20)
            key(LEFT, False)
            key(UP, False)
            saw_board = False
            fell = False
            for _ in range(160):
                frames(1)
                state = board()
                saw_board |= state in JOLT
                if saw_board and read('world_state') == 4:
                    fell = True
                    break
            assert saw_board, 'jump did not land on the loose board'
            assert fell, 'the Prince remained supported after the board fell'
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
    print('Loose floor: contact, synchronized support, falling frames, hole, rattle: OK')
