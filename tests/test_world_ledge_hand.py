"""Hand-contact regression for the planted shelf poses (#491).

Run with ``python -m tests.test_world_ledge_hand`` after building.

Seam: the built FDD in v6emul, real keys, and the pixels the player sees.
The scenario drives the room-9 left shelf back descent, the mirrored room-8
right shelf back descent and the room-9 jump grab/pull-up.  Initial state is
staged only to choose room, story, X and facing.  For each planted grip frame
the displayed actor pixels are matched against the reference sprite frame
(independent of the build's ledge projection and foreground mask); the
visible unmasked hand pixels must then straddle the visible sloped shelf lip
in their state's own captures: descent state 10, hang state 5 and pull-up
state 6 are checked separately.
"""
from functools import lru_cache
import shutil
import tempfile
from pathlib import Path

from PIL import Image

from tests.room_entry import restart_at
from tools import level1, replay
from tools.art_source import actor_pixels
from tools.build import definitions, walk_scale
from tools.paths import POP
from tools.profile_world import boot, start

UP, DOWN = 38, 40
SHIFT = 160
LEFT_DIR, RIGHT_DIR = 1, 4
ACTOR_COLOURS = {(224, 224, 192), (160, 128, 64), (224, 128, 128)}
HANG_DY = level1.SOURCE_ROW_HEIGHT - level1.ROW_HEIGHT + 2
PLANTED = (91, 135, 136, 137, 138, 139, 140)
DESCENT_PLANTED = (136, 138, 140)
PULLUP_PLANTED = (135, 136, 137, 138, 139, 140)
HANG_PLANTED = (91,)
DEFAULT_DX = range(-6, 16)

SCENARIOS = (
    dict(name='room9-left-descent', room=9, row=0, x=35, direction=LEFT_DIR,
         mode='descent', shelf_row=0, side='left-facing'),
    dict(name='room8-right-descent', room=8, row=1, x=149, direction=RIGHT_DIR,
         mode='descent', shelf_row=1, side='right-facing'),
    dict(name='room9-jump-pullup', room=9, row=1, x=42, direction=RIGHT_DIR,
         mode='jump', shelf_row=0, side='right-facing'),
)


@lru_cache(maxsize=None)
def _frames():
    text = (POP / 'Source' / 'FRAMEDEF.S').read_text().split('\nALTSET', 2)[0]
    return definitions(text)


@lru_cache(maxsize=None)
def _sprite(frame):
    img, sword, dx, dy, check = _frames()[frame]
    bank = 1 + ((img & 128) >> 5) + (sword >> 6)
    image = Image.open(
        Path(__file__).resolve().parents[1] / 'assets' / 'actor' / 'walk' /
        str(bank) / f'img_{img & 127:03d}.png').convert('P')
    return img, bank, dx, dy, check, image


@lru_cache(maxsize=None)
def _source_hand(frame):
    """Source image pixels (x, row from the top) in the Apple II grip zone."""
    img, bank, dx, dy, check, image = _sprite(frame)
    width, height = image.size
    cf_left = 1 if (check >> 7) == 0 else 0
    out = []
    for y in range(height):
        for x in range(width):
            if image.getpixel((x, y)) == 0:
                continue
            lx = x - dx - cf_left
            ly = dy - y
            if 2 <= lx <= 5 and -66 <= ly <= -62:
                out.append((x, y))
    return tuple(out)


def _reference_frame(frame, build_dir, dx_offset, placement, band, foreground):
    """Visible actor and hand screen pixels of one raw reference frame."""
    img, bank, fdx, dy, check, _ = _sprite(frame)
    record_x = 159 + dx_offset
    anchor = record_x + walk_scale(fdx) * build_dir + int((check >> 7) == (build_dir < 0))
    bottom = 161 + dy + HANG_DY
    art = actor_pixels(str(bank), img & 127, anchor, bottom, build_dir, walk=True)

    def screen(ax, ay):
        return (placement + 2 * record_x - 1 - ax) & 255, (88 - band + ay) & 255

    visible = set()
    for ax, ay in art:
        x, y = screen(ax, ay)
        if not foreground[y * 256 + x]:
            visible.add((x, y))
    hands = set()
    for sx, sy in _source_hand(frame):
        ax = anchor + sx if build_dir < 0 else anchor - 1 - sx
        ay = bottom - sy
        x, y = screen(ax, ay)
        if not foreground[y * 256 + x]:
            hands.add((x, y))
    return visible, hands


def _frame_actor_pixels(frame):
    width, height, pixels = frame
    border = (height - 256) // 2
    scale_y = (height - 2 * border) // 256
    scale_x = (width - 2 * border) // 256
    assert border >= 0 and scale_x >= 1 and scale_y >= 1, (width, height)
    out = set()
    for y in range(0, 246):
        row = (border + scale_y * y) * width
        for x in range(256):
            p = (row + border + scale_x * x) * 4
            if (pixels[p], pixels[p + 1], pixels[p + 2]) in ACTOR_COLOURS:
                out.add((x, y))
    assert out, 'actor not visible in captured frame'
    return out


def _sample(session, symbols):
    def read(name, size=1):
        return int.from_bytes(session.read(symbols.address(name), size), 'little')

    actor = _frame_actor_pixels(session.frame())
    return dict(
        state=read('world_state'), row=read('world_row'),
        placement=read('placement_dx'), band=read('world_band_base'),
        pixels=actor)


_LEVEL = level1.load()
_ROOM_DATA = {}


def _room_data(number):
    if number not in _ROOM_DATA:
        room = _LEVEL.rooms[number]
        _ROOM_DATA[number] = (
            level1._room_raster(room),
            level1._room_raster(room, True),
            tuple(level1.room_support_spans(room, row) for row in range(3)))
    return _ROOM_DATA[number]


def _foreground(number):
    return _room_data(number)[1]


def _lip_x(number, shelf_row, side, y, anchor):
    raster, _, spans_by_row = _room_data(number)
    span = next((a, b) for a, b in spans_by_row[shelf_row] if a <= anchor <= b)
    if side == 'left-facing':
        low, high = span[0], min(255, span[1] + 16)
    else:
        low, high = max(0, span[0] - 4), span[1]
    xs = [x for x in range(low, high + 1) if raster[y * 256 + x] == 3]
    if not xs:
        return None
    return max(xs) if side == 'left-facing' else min(xs)


def _check_captures(label, spec, captures):
    room = spec['room']
    foreground = _foreground(room)
    build_dir = 1 if spec['direction'] == LEFT_DIR else -1
    cache = {}

    def reference(frame, dx, placement, band):
        key = (frame, dx, placement, band)
        if key not in cache:
            cache[key] = _reference_frame(frame, build_dir, dx, placement, band, foreground)
        return cache[key]

    phases = {
        'descent': (10, PLANTED),
        'hang': (5, HANG_PLANTED),
        'pullup': (6, PLANTED),
    }
    seen = {name: set() for name in phases}
    checked = set()
    previous = None
    for capture in captures:
        # The emulator presents the previous pose for the frame whose state
        # has just advanced, so pair rendered pixels with the prior retrace's
        # state and placement.
        if previous is None:
            previous = capture
            continue
        meta = previous
        previous = capture
        phase = next((name for name, (state, _) in phases.items()
                      if meta['state'] == state), None)
        if phase is None:
            continue
        actual = capture['pixels']
        matched = None
        for dx in DEFAULT_DX:
            for frame in PLANTED:
                visible, hands = reference(frame, dx, meta['placement'], meta['band'])
                if actual == visible:
                    matched = frame, dx, visible, hands
                    break
            if matched:
                break
        if matched is None:
            continue
        frame, dx, visible, hands = matched
        assert frame in phases[phase][1], (
            f'{label}: frame {frame} appeared in {phase} state {meta["state"]}')
        assert hands <= actual, (
            f'{label}: frame {frame} hand pixels are not in the rendered frame')
        assert hands, f'{label}: frame {frame} has no visible unmasked hand pixels'
        anchor = (meta['placement'] + 159) & 255
        signed = []
        for x, y in hands:
            lip = _lip_x(room, spec['shelf_row'], spec['side'], y, anchor)
            assert lip is not None, f'{label}: frame {frame} lip missing at y={y}'
            signed.append(x - lip)
        assert min(signed) < 0 < max(signed), (
            f'{label}: frame {frame} visible hand does not straddle the lip: '
            f'dx={dx} offsets={sorted(signed)}')
        seen[phase].add(frame)
        checked.add((phase, frame))

    if spec['mode'] == 'descent':
        assert seen['descent'] == set(DESCENT_PLANTED), (
            f'{label}: descent planted poses {sorted(seen["descent"])} '
            f'!= {list(DESCENT_PLANTED)}')
    else:
        assert not seen['descent'], (label, sorted(seen['descent']))
    assert seen['hang'] == set(HANG_PLANTED), (
        f'{label}: hang planted poses {sorted(seen["hang"])} != {list(HANG_PLANTED)}')
    assert seen['pullup'] - set(HANG_PLANTED) == set(PULLUP_PLANTED), (
        f'{label}: pull-up planted poses {sorted(seen["pullup"])} '
        f'!= {list(PULLUP_PLANTED)}')
    return len(checked)


def _key(session, code, down=True):
    session.request(47, scancode=code, action=int(down))


def _capture_descent(session, symbols, text, spec):
    restart_at(session.request, session.run_frames, text,
               symbols.address(f'walk_room_{spec["room"]}'),
               spec['row'], spec['x'], spec['direction'])
    session.run_frames(40)
    captures = []
    _key(session, SHIFT)
    session.run_frames(3)
    _key(session, DOWN)
    try:
        for i in range(1, 130):
            session.run_frames(1)
            if i == 1:
                _key(session, DOWN, False)
            captures.append(_sample(session, symbols))
            if captures[-1]['state'] == 5:
                break
        else:
            raise AssertionError(f'{spec["name"]}: grab never reached the hang')
        session.run_frames(20)
        captures.append(_sample(session, symbols))
        _key(session, UP)
        for _ in range(150):
            session.run_frames(1)
            captures.append(_sample(session, symbols))
            last = captures[-1]
            if last['state'] == 0 and last['row'] == spec['row']:
                break
        else:
            raise AssertionError(f'{spec["name"]}: pull-up never settled')
    finally:
        _key(session, DOWN, False)
        _key(session, UP, False)
        _key(session, SHIFT, False)
    return captures


def _capture_jump(session, symbols, text, spec):
    restart_at(session.request, session.run_frames, text,
               symbols.address(f'walk_room_{spec["room"]}'),
               spec['row'], spec['x'], spec['direction'])
    session.run_frames(40)
    captures = []
    _key(session, SHIFT)
    session.run_frames(3)
    _key(session, UP)
    try:
        for _ in range(130):
            session.run_frames(1)
            captures.append(_sample(session, symbols))
            if captures[-1]['state'] == 5:
                break
        else:
            raise AssertionError(f'{spec["name"]}: jump never caught the ledge')
        _key(session, UP, False)
        session.run_frames(20)
        captures.append(_sample(session, symbols))
        _key(session, UP)
        for _ in range(150):
            session.run_frames(1)
            captures.append(_sample(session, symbols))
            last = captures[-1]
            if last['state'] == 0 and last['row'] == spec['row'] - 1:
                break
        else:
            raise AssertionError(f'{spec["name"]}: pull-up never settled')
    finally:
        _key(session, UP, False)
        _key(session, SHIFT, False)
    return captures


def run():
    text = replay.DEFAULT_LISTING.read_text()
    symbols = replay.Listing(text)
    with tempfile.TemporaryDirectory() as temp:
        disk = shutil.copyfile(replay.DEFAULT_DISK, Path(temp) / 'prince.fdd')
        with boot(disk) as session:
            start(session, symbols, text, 1, 0, 0)
            total = 0
            for spec in SCENARIOS:
                if spec['mode'] == 'descent':
                    captures = _capture_descent(session, symbols, text, spec)
                else:
                    captures = _capture_jump(session, symbols, text, spec)
                total += _check_captures(spec['name'], spec, captures)
            print(f'Ledge hand contact: {total} planted phase poses straddle the lip: OK')


if __name__ == '__main__':
    run()
