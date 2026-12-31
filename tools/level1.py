"""Canonical Apple II LEVEL1 data and Vector room assets.

The level file is the in-memory ``blueprnt`` image used by the original
source (EQ.S)::

    0x000  BLUETYPE   24*30   raw tile bytes (type in bits 0-4)
    0x2D0  BLUESPEC   24*30   per-tile gadget state or LINKLOC index
    0x5A0  LINKLOC     256    target block + room low bits + last flag
    0x6A0  LINKMAP     256    target room high bits + plate timer
    0x7A0  MAP       24*4     left, right, up, down room links
    0x800  INFO       256     start positions, then per-room guards

Everything here is derived from the original bytes or from ``assets/rooms``.
Nothing is synthetic at map level: all 24 rooms are the authentic level-1
rooms, including the objects that live in them.

Room assets
-----------
The 240x189 source PNG keeps its ten 24-pixel tile columns. The outer
pixels bleed into the edges of the screen; the three wall apertures
are expanded vertically, leaving the floor artwork and status strip intact.
Background and foreground coverage use the same projection.

Foreground coverage is emitted for all 256 VRAM rows: 32 columns, each a
run count followed by ``(start_row, length, mask)`` triples in VRAM order
(low address = bottom scanline).  Dynamic-object rectangles are cleared
from the baked mask so a closed gate/exit/loose floor never permanently
occludes actors.

Dynamic patches
---------------
``RoomAsset.patches`` maps ``(room_number, block)`` to a ``bytes`` patch.
Linked debris uses ``(room_number, source_room, source_block)`` instead::

    u8 version = 1 or 2
    u8 kind          1 gate, 2 exit, 3 sword, 4 board, 6 spikes, 7 plate, 8 debris
    u8 dest_byte_col 0..31
    u8 dest_top_row  VRAM low byte (increasing addresses)
    u8 width_cols
    u8 height_rows
    u8 frame_count
    frames...

Version 1 frames are plane-major then column-major; every plane column is
a run-length list of ``(u8 count, u8 value)`` covering ``height_rows`` rows.
Gate frames append a third plane for actor occlusion.
Version 2 (loose boards) has per-frame rectangles: the header's
``dest_top_row`` and ``height_rows`` are zero, and each frame starts with
``dest_top_row`` and ``height_rows`` before its column streams. This lets
the plank and the clean-opening/debris frame use small, different boxes.
Destination address for column ``c``, plane ``p``, row ``j``::

    0x8000 + p*0x2000 + (dest_byte_col + c)*256 + dest_top_row + j

Frame semantics:
  * gate: frames 0..6 = lifting bars, 7 = fully open
  * exit: frames 0..3 = door rising, 4 = fully open (PNG stairs)
  * sword: frame 0 = present, 1 = taken
  * board: frame 0 = intact floor, 1..6 = falling plank, 7 = clean hole
    with rubble on the first real support, 8/9 = rattle
  * spikes: frame 0 = retracted, 1 = extending, 2 = raised
  * plate: frame 0 = raised slab, 1 = pressed flush
  * linked debris: frame 0 = absent, 1 = fragments on the receiving floor
"""

from dataclasses import dataclass
from functools import lru_cache
import itertools
from pathlib import Path

from PIL import Image

from .paths import ART, LEVEL1_PATH, ROOMS_ART
from .room_codec import pack_room

ROOM_IMAGE_SIZE = (240, 189)
ROOM_X = 8
ROOM_TOP = 0
TILE_WIDTH = 24
SOURCE_ROW_HEIGHT = 63
# At the landing scanline the DOS floor edge is offset from the tile's
# front face by the perspective lip (the source art is already 24 px/tile).
FLOOR_CONTACT_X = 9
# The SDLPoP room export crops scanlines 0..2 out of the 192-line viewport.
# Keep both the landing line (data.h) and tile overlays in that coordinate space.
SOURCE_CROP_TOP = 3
SOURCE_LANDING_Y = 55 - SOURCE_CROP_TOP
ROW_HEIGHT = 82
STATUS_TOP = 3 * ROW_HEIGHT
LANDING_Y = (SOURCE_LANDING_Y * ROW_HEIGHT + SOURCE_ROW_HEIGHT // 2) // SOURCE_ROW_HEIGHT
# A closed gate reaches the walkway surface; the strip below the landing line
# is the floor front face.
GATE_HEIGHT = LANDING_Y
# Loose floor, plates and flasks still use the old 45-source-row floor anchor;
# their own geometry is outside the gate fix.
FLOOR_PROP_TOP = (45 * ROW_HEIGHT + SOURCE_ROW_HEIGHT // 2) // SOURCE_ROW_HEIGHT
FLOOR_PROP_THICKNESS = ROW_HEIGHT - FLOOR_PROP_TOP
FLOOR_Y_SHIFT = LANDING_Y - SOURCE_LANDING_Y
SCREEN_SIZE = 256

DOS_PALETTE = {(0, 0, 0): 0, (32, 32, 64): 1,
               (128, 128, 128): 2, (64, 96, 128): 3}

# BGDATA.S tile ids.
SPACE, FLOOR, GATE, DPRESS, PRESS, LOOSE = 0, 1, 4, 5, 6, 11
RUBBLE, UPRESS, EXIT, EXIT2 = 14, 15, 16, 17
FLASK, SWORD = 10, 22
PLATE_SOURCES = (DPRESS, PRESS, RUBBLE, UPRESS)

GATE_CLOSED, GATE_OPEN = 0, 188     # gminval / gmaxval


# --------------------------------------------------------------------------
# Level model
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class TileRef:
    room: int
    block: int
    col: int
    row: int
    kind: int


@dataclass(frozen=True)
class Guard:
    block: int
    face: int           # raw GdStartFace; 0xFF is left, 0x00 is right
    prog: int
    seq_l: int
    seq_h: int

    @property
    def col(self):
        return self.block % 10

    @property
    def row(self):
        return self.block // 10

    @property
    def direction(self):
        return -1 if self.face & 0x80 else 1


@dataclass(frozen=True)
class Gate:
    block: int
    col: int
    row: int
    initial_state: int      # 0..188, 188 fully open
    spec: int

    @property
    def initially_open(self):
        return self.initial_state >= GATE_OPEN


@dataclass(frozen=True)
class Exit:
    block: int
    col: int
    row: int
    kind: int               # EXIT (16) or EXIT2 (17)


@dataclass(frozen=True)
class Event:
    source_room: int
    source_block: int
    target_room: int
    target_block: int
    action: int             # +1 open/raise, -1 close/lower


@dataclass(frozen=True)
class Start:
    room: int
    block: int
    col: int
    row: int
    file_face: int          # byte stored in INFO (0xFF in LEVEL1)
    face: int               # STARTKID applies eor #$FF -> 0x00 here

    @property
    def direction(self):
        return -1 if self.face & 0x80 else 1


@dataclass(frozen=True)
class Room:
    number: int
    tiles: tuple            # 30 raw BLUETYPE bytes, row-major
    specs: tuple            # 30 BLUESPEC bytes
    left: int
    right: int
    up: int
    down: int
    exit_x: int             # column of the first EXIT tile, 0 if none
    guard: object           # Guard or None
    gates: tuple
    exits: tuple
    pickups: tuple
    events: tuple

    def kind(self, block):
        return self.tiles[block] & 0x1F

    def col(self, block):
        return block % 10

    def row(self, block):
        return block // 10

    @property
    def loose(self):
        return tuple(TileRef(self.number, b, b % 10, b // 10, LOOSE)
                     for b in range(30) if self.kind(b) == LOOSE)

    @property
    def swords(self):
        return tuple(t for t in self.pickups if t.kind == SWORD)


@dataclass(frozen=True)
class RoomAsset:
    room: int
    background: bytes       # pack_room RLE for draw_background
    coverage: bytes         # full-256-row foreground blob
    patches: dict           # (room, block) -> patch bytes
    masks: dict             # (room, block) -> per-frame row-major opacity rows


@dataclass(frozen=True)
class Level:
    rooms: dict             # 1..24 -> Room
    start: Start
    sword: object           # TileRef or None
    data: bytes

    @property
    def events(self):
        return tuple(e for r in self.rooms.values() for e in r.events)

    @property
    def gates(self):
        return tuple(g for r in self.rooms.values() for g in r.gates)

    def room_assets(self):
        """Return ``{room: RoomAsset}`` for all 24 rooms."""
        return {number: self._room_asset(room) for number, room in self.rooms.items()}

    def _room_asset(self, room):
        inherited = tuple(g for g in self.rooms[room.left].gates if g.col == 9) if room.left else ()
        incoming = []
        for source in self.rooms.values():
            for loose in source.loose:
                row = _loose_support_row(source, loose)
                dest = source
                visited = {source.number}
                while row is None and dest.down and dest.down not in visited:
                    dest = self.rooms[dest.down]
                    visited.add(dest.number)
                    row = next((r for r in range(3)
                                if dest.kind(10 * r + loose.col) not in (SPACE, 20)), None)
                if row is not None and dest.number == room.number != source.number:
                    incoming.append((loose, row))
        return build_room_asset(room, inherited, tuple(incoming))

    @property
    def patches(self):
        out = {}
        for room in self.rooms.values():
            out.update(self._room_asset(room).patches)
        return out

    def room_patches(self, room):
        return self._room_asset(self.rooms[room]).patches


def load(path=LEVEL1_PATH):
    """Parse an Apple II LEVEL1 file (default: the original in this repo)."""
    data = Path(path).read_bytes()
    if len(data) != 24 * 30 * 2 + 256 * 2 + 24 * 4 + 256:
        raise ValueError(f'{path}: expected the 2304-byte blueprnt image')

    info = 2048
    kid_room = data[info + 64]
    kid_block = data[info + 65]
    kid_face = data[info + 66]
    if kid_room < 1 or kid_room > 24 or kid_block >= 30:
        raise ValueError('LEVEL1 has no usable KidStart')
    start = Start(kid_room, kid_block, kid_block % 10, kid_block // 10,
                  kid_face, kid_face ^ 0xFF)

    guard_blocks = data[info + 71:info + 95]
    guard_faces = data[info + 95:info + 119]
    guard_prog = data[info + 167:info + 191]
    guard_seql = data[info + 143:info + 167]
    guard_seqh = data[info + 191:info + 215]

    rooms = {}
    sword = None
    for number in range(1, 25):
        base = (number - 1) * 30
        tiles = tuple(data[base:base + 30])
        specs = tuple(data[720 + base:720 + base + 30])
        gates = []
        exits = []
        pickups = []
        for block, raw in enumerate(tiles):
            kind = raw & 0x1F
            if kind == GATE:
                spec = specs[block]
                state = GATE_OPEN if spec == 1 else GATE_CLOSED
                gates.append(Gate(block, block % 10, block // 10, state, spec))
            elif kind in (EXIT, EXIT2):
                exits.append(Exit(block, block % 10, block // 10, kind))
            elif kind in (SWORD, FLASK):
                pickups.append(TileRef(number, block, block % 10,
                                       block // 10, kind))
        guard = None
        block = guard_blocks[number - 1]
        if block < 30:
            guard = Guard(block, guard_faces[number - 1],
                          guard_prog[number - 1],
                          guard_seql[number - 1], guard_seqh[number - 1])
        entry = 1952 + (number - 1) * 4
        left, right, up, down = data[entry:entry + 4]
        exit_x = next((t.col for t in exits if t.kind == EXIT), 0)
        events = _room_events(number, data)
        for pickup in pickups:
            if pickup.kind == SWORD and sword is None:
                sword = pickup
        rooms[number] = Room(number, tiles, specs, left, right, up, down,
                             exit_x, guard, tuple(gates), tuple(exits),
                             tuple(pickups), events)
    return Level(rooms, start, sword, data)


def _room_events(room, data):
    """Pressplate/rubble -> linked gate or exit events (MOVER.S trigger)."""
    events = []
    base = (room - 1) * 30
    for block in range(30):
        kind = data[base + block] & 0x1F
        if kind not in PLATE_SOURCES:
            continue
        index = data[720 + base + block]
        seen = set()
        while index < 256 and index not in seen:
            seen.add(index)
            loc = data[1440 + index]
            bits = data[1696 + index]
            if loc == 0xFF:
                break
            target_block = loc & 0x1F
            target_room = ((bits & 0xE0) >> 3) + ((loc & 0x60) >> 5)
            if target_room and target_block < 30:
                # Ugly pressplates raise; rubble jams a gate open; the
                # depressable plates lower it (MOVER.S triggate).
                action = 1 if kind in (UPRESS, RUBBLE) else -1
                events.append(Event(room, block, target_room, target_block,
                                    action))
            if loc & 0x80:
                break
            index += 1
    return tuple(events)


# --------------------------------------------------------------------------
# Room artwork
# --------------------------------------------------------------------------

@lru_cache(maxsize=None)
def _room_tiles(room, foreground):
    suffix = '-foreground' if foreground else ''
    path = ROOMS_ART / f'{room}{suffix}.png'
    with Image.open(path) as image:
        if image.size != ROOM_IMAGE_SIZE:
            raise ValueError(f'{path}: expected {ROOM_IMAGE_SIZE}, got {image.size}')
        if foreground:
            gray = image.convert('L')
            raw = gray.tobytes()
            if not set(raw) <= {0, 255}:
                raise ValueError(f'{path}: foreground must be black and white')
            raster = gray.point([0] * 255 + [1])
        else:
            colors = iter(image.convert('RGB').tobytes())
            try:
                pixels = bytes(DOS_PALETTE[c]
                               for c in zip(colors, colors, colors, strict=True))
            except KeyError as error:
                raise ValueError(f'{path}: unsupported room colour {error.args[0]}')
            raster = Image.frombytes('L', image.size, pixels)
    # Scale the original tile rows, including their overlapping art, on the
    # same integer story boundaries used by the game and dynamic overlays.
    return raster.resize((10 * TILE_WIDTH, STATUS_TOP), Image.Resampling.NEAREST)


def room_support_spans(room, row):
    """Return visible platform intervals (screen X, inclusive).

    Original CTRLSUBS.S CMPSPACE gives every kind from 1 to 25 except
    pillartop, panelwof and block a floor.  Posts and rubble are floor
    pieces whose blue top can be hidden by foreground art.  A visible
    floor fragment starts a contiguous floor run through those occluded
    cells; a trailing post/rubble carries the platform to the end of its
    tile and, at an exposed drop, across its painted perspective lip in
    the following empty cell.  A leading pillar with no visible top of
    its own remains air.
    """
    pixels = _room_raster(room)
    y = LANDING_Y + row * ROW_HEIGHT
    kinds = [room.kind(row * 10 + col) for col in range(10)]

    def floor_kind(kind):
        return 1 <= kind < 26 and kind not in (9, 12, 20)

    occluders = (3, 14)
    runs = []
    start = None
    for col, kind in enumerate(kinds):
        if floor_kind(kind):
            if start is None:
                start = col
        elif start is not None:
            runs.append((start, col - 1))
            start = None
    if start is not None:
        runs.append((start, 9))

    spans = []
    for first, last in runs:
        left_x = ROOM_X + TILE_WIDTH * first
        right_x = ROOM_X + TILE_WIDTH * (last + 1) - 1
        supported = []
        for x in range(left_x, right_x + 1):
            col = (x - ROOM_X) // TILE_WIDTH
            kind = kinds[col]
            if kind == 4:       # a gate is a barrier over a full floor cell
                supported.append(x)
            elif pixels[y * SCREEN_SIZE + x] == 3:
                supported.append(x)
        pieces = []
        for x in supported:
            if not pieces or x > pieces[-1][1] + 2:
                pieces.append([x, x])
            else:
                pieces[-1][1] = x
        visible = [(a, b) for a, b in pieces if b - a + 1 >= 5]
        if not visible:
            continue
        left = visible[0][0]
        right = visible[-1][1]
        if kinds[last] in occluders:
            # The floor continues behind the foreground post/rubble to
            # the end of its cell.  When that cell ends at a drop, the
            # painted perspective lip can continue into the following
            # empty cell after a short shadow gap.
            right = right_x
            if last + 1 < len(kinds) and kinds[last + 1] == 0:
                limit = min(ROOM_X + 10 * TILE_WIDTH - 1, right_x + 11)
                x = right_x + 1
                gap = 0
                while x <= limit:
                    if pixels[y * SCREEN_SIZE + x] == 3:
                        right = x
                        gap = 0
                    elif gap < 2:
                        gap += 1
                    else:
                        break
                    x += 1
        else:
            # A painted perspective lip may extend into the next cell.
            limit = min(ROOM_X + 10 * TILE_WIDTH - 1, right_x + 11)
            x = right + 1
            while x <= limit and pixels[y * SCREEN_SIZE + x] == 3:
                right = x
                x += 1
        if right - left + 1 >= 5:
            spans.append((left, right))
    return tuple(spans)


def _room_raster(room, foreground=False):
    screen = Image.new('L', (SCREEN_SIZE, SCREEN_SIZE))
    raster = _room_tiles(room.number, foreground)
    screen.paste(raster, (ROOM_X, ROOM_TOP))
    # The extra eight pixels on either side are a view into the linked
    # room, not reflected stonework or extra collision columns.
    if room.left:
        tiles = _room_tiles(room.left, foreground)
        screen.paste(tiles.crop((tiles.width - ROOM_X, 0, tiles.width, STATUS_TOP)),
                     (0, ROOM_TOP))
    if room.right:
        tiles = _room_tiles(room.right, foreground)
        screen.paste(tiles.crop((0, 0, ROOM_X, STATUS_TOP)), (ROOM_X + raster.width, ROOM_TOP))
    return screen.tobytes()


def _planes(pixels, planes):
    """Column-major, bottom scanline first; same layout as walk backgrounds."""
    return bytes(sum(((pixels[y * 256 + column + bit] >> plane) & 1) << (7 - bit)
                     for bit in range(8))
                 for plane in range(planes) for column in range(0, 256, 8)
                 for y in range(255, -1, -1))


def _packed_mask(mask, rects):
    """Full 256-row coverage; dynamic rectangles are removed from the mask."""
    mask = bytearray(mask)
    for x, top, width, height in rects:
        for y in range(max(0, top), min(256, top + height)):
            base = y * 256 + x
            for i in range(width):
                if base + i < len(mask):
                    mask[base + i] = 0
    out = bytearray()
    for column in range(32):
        runs = bytearray()
        start = 0
        values = (sum(((mask[(255 - row) * 256 + column * 8 + bit]) & 1) << (7 - bit)
                      for bit in range(8))
                  for row in range(256))
        for value, group in itertools.groupby(values):
            length = sum(1 for _ in group)
            for offset in range(0, length, 255):
                part = min(length - offset, 255)
                if value:
                    runs.extend((start + offset, part, value))
            start += length
        out.append(len(runs) // 3)
        out.extend(runs)
    return bytes(out)


def _pack_column_plane(values):
    """RLE for one VRAM column plane: (count, value) pairs."""
    out = bytearray()
    for value, group in itertools.groupby(values):
        count = sum(1 for _ in group)
        while count:
            part = min(count, 255)
            out.extend((part, value))
            count -= part
    return out


def _frame_from_screen(pixels, byte_col, top, width, height):
    """Two-plane frame bytes in VRAM order (bottom scanline first).

    Layout matches :func:`decode_patch`: all plane-0 columns, then all
    plane-1 columns.
    """
    out = bytearray()
    for plane in range(2):
        for column in range(width):
            values = []
            for row in range(height):
                y = top + height - 1 - row
                value = 0
                for bit in range(8):
                    x = (byte_col + column) * 8 + bit
                    pixel = (pixels[y * 256 + x] >> plane) & 1
                    value |= pixel << (7 - bit)
                values.append(value)
            out.extend(_pack_column_plane(values))
    return bytes(out)



def _patch(kind, byte_col, top, width, height, frames):
    if not (0 <= byte_col and byte_col + width <= 32):
        raise ValueError('patch crosses the VRAM column range')
    dest_top = 255 - (top + height - 1)
    if not (0 <= dest_top and dest_top + height <= 256):
        raise ValueError('patch crosses the VRAM row range')
    return bytes((1, kind, byte_col, dest_top, width, height, len(frames))) + b''.join(frames)


def _patch_rects(kind, byte_col, width, frames):
    """Version-2 patch: every frame carries its own VRAM top row and height.

    ``frames`` is ``[(screen_top, height, column_rle), ...]``.  The loose
    floor uses this to draw a small moving plank rectangle and one tall
    clean-opening/debris rectangle without paying for the whole shaft in
    every frame.
    """
    if not (0 <= byte_col and byte_col + width <= 32):
        raise ValueError('patch crosses the VRAM column range')
    out = bytearray((2, kind, byte_col, 0, width, 0, len(frames)))
    for top, height, data in frames:
        if not 0 <= height <= 255:
            raise ValueError('patch frame height out of range')
        dest_top = 255 - (top + height - 1)
        if not (0 <= dest_top and dest_top + height <= 256):
            raise ValueError('patch crosses the VRAM row range')
        out.extend((dest_top, height))
        out.extend(data)
    return bytes(out)


def decode_patch(patch):
    """Return ``(kind, byte_col, top, width, height, frames)``.

    Version 1 frames contain two color planes (plus coverage for gates).
    Version 2 frames are ``(top_row, height, planes)``; their header's
    top and height are returned as ``None``.
    """
    version, kind, byte_col, top, width, height, count = patch[:7]
    if version < 128 and version not in (0, 1, 2, 3):
        raise ValueError(f'unsupported patch version {version}')
    offset = 7
    frames = []
    planes_per_frame = 3 if version != 2 and kind == 1 else 2
    for _ in range(count):
        if version == 2:
            frame_top, frame_height = patch[offset], patch[offset + 1]
            offset += 2
        else:
            frame_top, frame_height = top, height
        planes = []
        for _plane in range(planes_per_frame):
            columns = []
            for _column in range(width):
                values = []
                while len(values) < frame_height:
                    run, value = patch[offset], patch[offset + 1]
                    offset += 2
                    values.extend((value,) * run)
                if len(values) != frame_height:
                    raise ValueError('patch row run overflows height')
                columns.append(bytes(values))
            planes.append(tuple(columns))
        planes = tuple(planes)
        frames.append((frame_top, frame_height, planes)
                      if version == 2 else planes)
    if version == 2:
        return kind, byte_col, None, width, None, tuple(frames)
    return kind, byte_col, top, width, height, tuple(frames)


def write_patch(vram, patch, frame=0, base=0x8000):
    """Blit one decoded frame into a bytearray-like 0x8000..0xFFFF VRAM."""
    kind, byte_col, top, width, height, frames = decode_patch(patch)
    if top is None:
        top, height, planes = frames[frame]
    else:
        planes = frames[frame]
    for plane, columns in enumerate(planes):
        for column, values in enumerate(columns):
            address = base + plane * 0x2000 + (byte_col + column) * 256 + top
            vram[address - base:address - base + height] = values


# --------------------------------------------------------------------------
# Dynamic patches
# --------------------------------------------------------------------------

GATE_FRAMES = 8


def _gate_bars(bars_width, height):
    """Portcullis tones for the full closed gate, one byte per pixel.

    Vertical bars every four pixels and horizontal rungs every eight keep the
    gate solid between the baked stone posts; the bar mask is the part that
    must move up into the ceiling.
    """
    out = bytearray(bars_width * height)
    for y in range(height):
        for x in range(bars_width):
            if x % 4 < 2 or y % 8 == 0:
                out[y * bars_width + x] = 3 if x % 4 == 0 and y % 8 == 0 else 2
    return bytes(out)


def _gate_patch(pixels, byte_col, top, bars_width, initially_closed, backdrop=None):
    """Animate the gate bars between the baked door posts.

    The baked art provides the solid posts; only the ``bars_width`` columns
    between them move.  A gate on the right wall has its bars in the eight
    pixel view of the neighbouring room, so only that strip is patched.

    ``initially_closed`` says whether the baked room art shows this gate down.
    When it does not, the pixels behind the bars are the real background and
    must be kept in every frame; when it does, the dark corridor behind the
    bars has to be restored from the adjacent walkway before drawing them.

    A room-edge gate is baked into the *neighbour* room's first eight pixels,
    so its own bake is bars too.  ``backdrop`` is the eight-pixel strip just
    past those bars in the doorway's room art: it replaces the baked bars in
    every frame, including the fully open one, on both sides of the seam.
    """
    height = GATE_HEIGHT
    width = (bars_width + 7) // 8
    x = byte_col * 8
    open_pixels = bytearray(pixels)
    if backdrop is not None:
        stride = len(backdrop) // height
        for y in range(height):
            start = (top + y) * 256 + x
            row = backdrop[y * stride:(y + 1) * stride]
            open_pixels[start:start + stride] = row
    elif initially_closed:
        for y in range(top, top + height):
            start = y * 256 + x
            tone = pixels[start + bars_width + 8]
            open_pixels[start:start + bars_width] = bytes((tone,)) * bars_width
    bars = _gate_bars(bars_width, height)
    frames = []
    for frame in range(GATE_FRAMES):
        image = open_pixels.copy()
        coverage = bytearray(width * height)
        if frame < GATE_FRAMES - 1:
            lift = frame * 10
            for y in range(height - lift):
                source = y + lift
                for bit in range(bars_width):
                    tone = bars[source * bars_width + bit]
                    if tone:
                        image[(top + y) * 256 + x + bit] = tone
                        coverage[y * width + bit // 8] |= 128 >> (bit & 7)
        mask_columns = b''.join(
            _pack_column_plane(coverage[y * width + col] for y in range(height - 1, -1, -1))
            for col in range(width)
        )
        frames.append(_frame_from_screen(image, byte_col, top, width, height) + mask_columns)
    return _patch(1, byte_col, top, width, height, frames)


EXIT_FRAMES = 5
# The baked arch leaves a 29-pixel doorway between its jambs.  Its lintel
# ends 35 rows into the 64-row exit patch and the threshold is three rows
# above the patch bottom; the slab stays inside that opening so it never
# paints over the casing or the arch stone.
EXIT_DOOR_WIDTH = 29
EXIT_ARCH_LEFT = 16
EXIT_ARCH_TOP = 35
EXIT_ARCH_BOTTOM = 3


def _door_tones(width, height):
    """Staggered stone courses so the raised slab reads as a wall.

    Every pixel is lit; the mortar lines only change the tone.  Wide courses
    and alternating vertical joints avoid the stair-tread look of evenly
    spaced horizontal bars.
    """
    out = bytearray(width * height)
    course_height = 14
    for y in range(height):
        course = y // course_height
        joint = width // 2 if course % 2 else 0
        for x in range(width):
            tone = 2
            if y % course_height == 0:
                tone = 1
            elif y % course_height == 1:
                tone = 3
            elif x == joint or (course % 2 == 0 and x == width - 1):
                tone = 1
            out[y * width + x] = tone
    return bytes(out)


def _exit_patch(pixels, byte_col, top, width=6, height=64):
    """Raise the stone door into the arch, revealing the baked stairs."""
    door_left = byte_col * 8 + EXIT_ARCH_LEFT
    door_top = top + EXIT_ARCH_TOP
    door_bottom = top + height - EXIT_ARCH_BOTTOM
    door_height = door_bottom - door_top
    door = _door_tones(EXIT_DOOR_WIDTH, door_height)
    frames = []
    for frame in range(EXIT_FRAMES):
        lift = frame * door_height // (EXIT_FRAMES - 1)
        image = bytearray(pixels)
        if frame < EXIT_FRAMES - 1:
            for source in range(door_height):
                y = door_top + source - lift
                if y < door_top:
                    continue
                start = y * 256 + door_left
                row = source * EXIT_DOOR_WIDTH
                image[start:start + EXIT_DOOR_WIDTH] = door[row:row + EXIT_DOOR_WIDTH]
        frames.append(_frame_from_screen(image, byte_col, top, width, height))
    return _patch(2, byte_col, top, width, height, frames)


def _sword_patch(pixels, byte_col, top, width=4, height=18):
    present = _frame_from_screen(pixels, byte_col, top, width, height)
    changed = bytearray(pixels)
    left = byte_col * 8
    # Blade and raised hilt span four raster lines. Copy the clear floor
    # above them, preserving the decoration in the adjacent patch byte.
    landing = top + 12
    above = (landing - 1) * SCREEN_SIZE + left
    floor = pixels[above:above + TILE_WIDTH]
    for y in range(landing, landing + 4):
        start = y * SCREEN_SIZE + left
        changed[start:start + TILE_WIDTH] = floor
    absent = _frame_from_screen(changed, byte_col, top, width, height)
    return _patch(3, byte_col, top, width, height, (present, absent))


def _erase_baked_flasks(pixels, room, mask=None):
    """Keep the original floor/air behind the separate flask sprite.

    The room PNG bakes the bottle into both layers.  Remove it from the
    background so the sprite is the only bottle, and clear the matching
    foreground silhouette so an empty pickup point cannot clip the Prince.
    """
    for flask in room.pickups:
        if flask.kind != FLASK:
            continue
        x = ROOM_X + TILE_WIDTH * flask.col
        row_top = ROOM_TOP + ROW_HEIGHT * flask.row
        for y in range(row_top + FLOOR_PROP_TOP - 12, row_top + FLOOR_PROP_TOP + 16):
            start = y * SCREEN_SIZE + x
            for dx in range(15, 24):
                if pixels[start + dx] == 2:
                    pixels[start + dx] = pixels[start + 14]
            if mask is not None:
                for dx in range(14, 24):
                    mask[start + dx] = 0


# DOS draws the loose floor as its own foreground object (FRAMEADV.S
# drawlooseb/drawloosed); the baked room art only has the plain floor.
# Keep its editable pixels separate from the room and animate them here.
#
# Frame layout (version-2 per-frame rectangles):
#   0        intact floor / plank
#   1..6     plank falling; each frame covers the previous plank position
#   7        clean hole plus debris on the first real support below
#   8/9      rattle up/down
LOOSE_BOARD_ROWS = 6
LOOSE_FALL_STEPS = 6
LOOSE_HOLE_FRAME = 1 + LOOSE_FALL_STEPS
LOOSE_RATTLE_FRAME = LOOSE_HOLE_FRAME + 1
LOOSE_FRAMES = LOOSE_RATTLE_FRAME + 2

@lru_cache(maxsize=1)
def _loose_board_pixels():
    path = ART / 'dungeon' / 'loose.png'
    with Image.open(path) as image:
        if image.size != (TILE_WIDTH, LOOSE_BOARD_ROWS):
            raise ValueError(f'{path}: expected {(TILE_WIDTH, LOOSE_BOARD_ROWS)}, got {image.size}')
        colors = iter(image.convert('RGB').tobytes())
        try:
            return bytes(DOS_PALETTE[color]
                         for color in zip(colors, colors, colors, strict=True))
        except KeyError as error:
            raise ValueError(f'{path}: unsupported room colour {error.args[0]}') from error


def _loose_support_row(room, loose):
    """First non-space story below this board in the same room, if any."""
    for row in range(loose.row + 1, 3):
        if room.kind(row * 10 + loose.col) != SPACE:
            return row
    return None


def _loose_rect(pixels, byte_col, top, width, height):
    out = bytearray()
    for y in range(top, top + height):
        start = y * SCREEN_SIZE + byte_col * 8
        out.extend(pixels[start:start + width * 8])
    return out


def _loose_rattle(rest, offset):
    """Move the blue deck and grey lip, leaving dark masonry in place."""
    tile = bytearray(rest)
    stride = offset * TILE_WIDTH
    end = (1 + FLOOR_PROP_THICKNESS) * TILE_WIDTH
    for i, color in enumerate(rest):
        if color == 1:  # pillar, diagonal edge or vertical mortar joint
            continue
        src = i - stride
        if TILE_WIDTH <= src < end and rest[src] in (2, 3):
            tile[i] = rest[src]
        elif TILE_WIDTH <= i < end and color in (2, 3):
            tile[i] = 0
    return tile


def _loose_draw_board(tile, tile_top, board_top, width, board):
    tile_rows = len(tile) // (width * 8)
    for row in range(LOOSE_BOARD_ROWS):
        y = board_top + row
        if tile_top <= y < tile_top + tile_rows:
            dest = (y - tile_top) * width * 8
            src = row * width * 8
            tile[dest:dest + width * 8] = board[src:src + width * 8]


def _tile_frame(tile, byte_col, top, width, height):
    """Frame bytes for a tile-sized raster, without a full-screen copy."""
    screen = bytearray(SCREEN_SIZE * SCREEN_SIZE)
    for row in range(height):
        start = (top + row) * SCREEN_SIZE + byte_col * 8
        screen[start:start + width * 8] = tile[row * width * 8:(row + 1) * width * 8]
    return _frame_from_screen(screen, byte_col, top, width, height)


def _loose_patch(pixels, foreground, room, loose, intact):
    """Intact floor, rattle, and a plank falling to the real support below.

    The room background has the loose block cut out already, so frame 0
    restores the intact tile and every other frame can leave the hole bare.
    Frames use their own rectangles: a falling frame starts at the previous
    plank top so it erases the old pixels, and the hole frame spans the shaft
    down to the first real floor (or to the bottom of the screen when the
    board leaves this room).
    """
    width = 3
    top = ROOM_TOP + ROW_HEIGHT * loose.row + FLOOR_PROP_TOP
    canvas_top = top - 1
    byte_col = (ROOM_X + TILE_WIDTH * loose.col) // 8
    support = _loose_support_row(room, loose)
    if support is None:
        bottom = STATUS_TOP
        landing = bottom - LOOSE_BOARD_ROWS
    else:
        surface = ROOM_TOP + ROW_HEIGHT * support + LANDING_Y
        bottom = surface
        landing = surface - LOOSE_BOARD_ROWS
    for y in range(top, top + FLOOR_PROP_THICKNESS):
        start = y * SCREEN_SIZE + byte_col * 8
        foreground[start:start + width * 8] = bytes(width * 8)

    board = _loose_board_pixels()
    frames = []

    def add(frame_top, frame_bottom, tile):
        frames.append((frame_top, frame_bottom - frame_top,
                       _tile_frame(tile, byte_col, frame_top, width,
                                   frame_bottom - frame_top)))

    # 0: intact floor, drawn over the baked hole.
    rest_bottom = min(top + FLOOR_PROP_THICKNESS + 1, STATUS_TOP)
    rest = _loose_rect(pixels, byte_col, canvas_top, width, rest_bottom - canvas_top)
    rest[TILE_WIDTH:TILE_WIDTH + len(intact)] = intact
    add(canvas_top, rest_bottom, rest)

    # 1..6: the plank falls; frame 0 covers the whole old floor, later frames
    # start at the previous plank top to erase it before drawing the new one.
    previous = canvas_top
    distance = landing - top
    for step in range(LOOSE_FALL_STEPS):
        board_top = top + distance * (step + 1) // LOOSE_FALL_STEPS
        frame_top = previous
        frame_bottom = board_top + LOOSE_BOARD_ROWS
        if step == 0:
            frame_bottom = max(frame_bottom, rest_bottom)
        frame_bottom = min(frame_bottom, bottom)
        if frame_bottom <= frame_top:
            frame_bottom = frame_top + 1
        tile = _loose_rect(pixels, byte_col, frame_top, width,
                           frame_bottom - frame_top)
        _loose_draw_board(tile, frame_top, board_top, width, board)
        add(frame_top, frame_bottom, tile)
        previous = board_top

    # 7: clean hole down to the receiving floor, with rubble only on it.
    tile = _loose_rect(pixels, byte_col, canvas_top, width, bottom - canvas_top)
    if support is not None:
        for x in range(2, width * 8, 3):
            tile[(surface - 1 - canvas_top) * width * 8 + x] = 2
        for x in range(1, width * 8, 4):
            tile[(surface - 2 - canvas_top) * width * 8 + x] = 3
    add(canvas_top, bottom, tile)

    # 8/9: use the intact frame as the stationary backdrop in both phases.
    for offset in (-1, 1):
        add(canvas_top, rest_bottom, _loose_rattle(rest, offset))

    return _patch_rects(4, byte_col, width, frames)


def _incoming_loose_patch(pixels, loose, support_row):
    """Frames for a board that falls into the room below.

    The owner room's patch shows the plank leave its surface and the clean
    hole; this companion patch shares the same loose state frames and shows
    the plank entering from the top of the receiving room, falling all the
    way to the first real support, then leaving debris on it.  Frames used
    before and after the fall keep one untouched scanline so the stream
    always has a valid rectangle.
    """
    width = 3
    byte_col = (ROOM_X + TILE_WIDTH * loose.col) // 8
    surface = ROOM_TOP + ROW_HEIGHT * support_row + LANDING_Y
    rest = surface - LOOSE_BOARD_ROWS
    board = _loose_board_pixels()
    frames = []

    def add(frame_top, frame_bottom, tile):
        frames.append((frame_top, frame_bottom - frame_top,
                       _tile_frame(tile, byte_col, frame_top, width,
                                   frame_bottom - frame_top)))

    empty = (ROOM_TOP, 1, _tile_frame(
        _loose_rect(pixels, byte_col, ROOM_TOP, width, 1),
        byte_col, ROOM_TOP, width, 1))
    frames.append(empty)                    # 0: the board is still upstairs
    previous = ROOM_TOP
    for step in range(1, LOOSE_FALL_STEPS + 1):
        board_top = (ROOM_TOP + (rest - ROOM_TOP) * (step - 1)
                     // (LOOSE_FALL_STEPS - 1))
        frame_bottom = min(board_top + LOOSE_BOARD_ROWS, surface)
        tile = _loose_rect(pixels, byte_col, previous, width,
                           frame_bottom - previous)
        _loose_draw_board(tile, previous, board_top, width, board)
        add(previous, frame_bottom, tile)
        previous = board_top
    # 7: fragments on the support.  Redraw the last plank position first so
    # the debris replaces the board instead of appearing underneath it.
    tile = _loose_rect(pixels, byte_col, rest, width, surface - rest)
    for y, step, tone in ((surface - 2, 4, 3), (surface - 1, 3, 2)):
        for x in range(2, TILE_WIDTH - 1, step):
            tile[(y - rest) * width * 8 + x] = tone
    add(rest, surface, tile)
    frames.extend((empty, empty))           # 8/9: rattle, still upstairs
    return _patch_rects(4, byte_col, width, frames)


@lru_cache(maxsize=2)
def _spike_art(back, fore):
    # SDLPoP draw_tile_anim/draw_tile_fore draw both at draw_main_y - 2
    # (exclusive bottom y=60 in the 63-line DOS row).
    tile = Image.new('RGBA', (32, SOURCE_ROW_HEIGHT))
    for resource in (back, fore):
        with Image.open(ART / 'dungeon' / f'res{resource}.png') as image:
            layer = image.convert('RGBA')
        tile.alpha_composite(layer, (0, 60 - SOURCE_CROP_TOP - layer.height))
    return tile.resize((TILE_WIDTH, ROW_HEIGHT), Image.Resampling.NEAREST)


def _spike_patch(pixels, byte_col, row_top):
    art = [_spike_art(328, 339), _spike_art(330, 341)]
    first = min(image.getbbox()[1] for image in art)
    last = max(image.getbbox()[3] for image in art)
    top, height, width = row_top + first, last - first, TILE_WIDTH // 8
    frames = [_frame_from_screen(pixels, byte_col, top, width, height)]
    for image in art:
        raised = bytearray(pixels)
        for y in range(first, last):
            for x in range(TILE_WIDTH):
                red, _, _, alpha = image.getpixel((x, y))
                if alpha:
                    raised[(row_top + y) * SCREEN_SIZE + byte_col * 8 + x] = 2 if red > 200 else 3
        frames.append(_frame_from_screen(raised, byte_col, top, width, height))
    return _patch(6, byte_col, top, width, height, frames)


# A plate is drawn as its own foreground tile: a bright top lip, the walking
# surface, a dark seam, then the front face with vertical joints and a dark
# bottom edge.  Pressing moves the whole slab down into the floor instead of
# painting lines over the baked walkway.  FRAMEADV getobjid1 shows a pressed
# upress plate as plain floor, so an opener has no slab in its down frame.
PLATE_SINK = 3
PLATE_SLAB_ROWS = 6


def _plate_slab():
    surface = [
        bytes((3,)) * TILE_WIDTH,
        bytes((2,)) * TILE_WIDTH,
        bytes((1,)) * TILE_WIDTH,
    ]
    face = bytearray(bytes((2,)) * TILE_WIDTH)
    for x in range(0, TILE_WIDTH, 8):
        face[x] = 1
    rows = surface + [bytes(face), bytes((2,)) * TILE_WIDTH,
                      bytes((1,)) * TILE_WIDTH]
    assert len(rows) == PLATE_SLAB_ROWS
    return rows


def _plate_patch(pixels, byte_col, floor, opener=False):
    """Raised plate whose surface and front face sink flush with the floor.

    ``floor`` is the tile's floor-prop top.  The nine-row rectangle starts
    three rows above the walking line, so the released frame shows the slab
    raised and the pressed frame (``opener``: plain floor) shows it sunk.
    Returns the encoded patch and each frame's opaque pixel rows in VRAM
    row order (bottom row first), aligned with plane columns.
    """
    width, height = 3, 9
    top = floor + (LANDING_Y - FLOOR_PROP_TOP) - PLATE_SINK
    x = byte_col * 8
    span = width * 8
    up, down = bytearray(pixels), bytearray(pixels)
    slab_rows = []
    for row, line in enumerate(_plate_slab()):
        start = (top + row) * 256 + x
        up[start:start + span] = line
        slab_rows.append(row)
        if not opener:
            pressed = start + PLATE_SINK * SCREEN_SIZE
            down[pressed:pressed + span] = line

    def mask_rows(rows):
        out = [bytearray(span) for _ in range(height)]
        for row in rows:
            # Screen row ``top + row`` is VRAM row ``dest_top + height - 1 - row``;
            # decoded frame columns list rows bottom-to-top starting at dest_top.
            dest_row = height - 1 - row
            if 0 <= dest_row < height:
                out[dest_row][:] = b'\1' * span
        return tuple(bytes(row) for row in out)

    up_mask = mask_rows(slab_rows)
    down_mask = mask_rows(()) if opener else mask_rows(
        tuple(row + PLATE_SINK for row in slab_rows))
    patch = _patch(7, byte_col, top, width, height,
                   tuple(_frame_from_screen(p, byte_col, top, width, height) for p in (up, down)))
    return patch, (up_mask, down_mask)




def _exit_byte_col(col):
    return (ROOM_X + TILE_WIDTH * (col + 1) - 4) // 8


@lru_cache(maxsize=24)
def build_room_asset(room, inherited=(), incoming=()):
    """Build one room's background, coverage and dynamic patches."""
    pixels = bytearray(_room_raster(room))
    mask = bytearray(_room_raster(room, foreground=True))
    _erase_baked_flasks(pixels, room, mask)
    # The loose blocks are cut out of the baked room; frame 0 of each loose
    # patch restores the intact floor over that hole.  Every other frame can
    # then expose the hole directly, including when first drawn after entry.
    loose_intact = {}
    for loose in room.loose:
        top = ROOM_TOP + ROW_HEIGHT * loose.row + FLOOR_PROP_TOP
        left = ROOM_X + TILE_WIDTH * loose.col
        tile = bytearray()
        for y in range(top, top + FLOOR_PROP_THICKNESS):
            start = y * SCREEN_SIZE + left
            tile.extend(pixels[start:start + TILE_WIDTH])
            pixels[start:start + TILE_WIDTH] = bytes(TILE_WIDTH)
            mask[start:start + TILE_WIDTH] = bytes(TILE_WIDTH)
        loose_intact[loose.block] = bytes(tile)
    background = pack_room(_planes(pixels, 2))

    patches = {}
    masks = {}
    rects = []
    for gate, from_left in itertools.chain(((gate, False) for gate in room.gates),
                                          ((gate, True) for gate in inherited)):
        top = ROOM_TOP + ROW_HEIGHT * gate.row
        if from_left:
            # The left neighbour's right-wall gate is baked into this room's
            # first byte. Sample the floor at the seam outside the lattice.
            byte_col, block = 1, gate.row * 10
            bars_width = ROOM_X
            backdrop = b''.join(bytes((pixels[(top + y) * SCREEN_SIZE + 7],)) * ROOM_X
                                for y in range(GATE_HEIGHT))
            initially_closed = False
        else:
            byte_col, block = 1 + 3 * (gate.col + 1), gate.block
            bars_width = min(21, SCREEN_SIZE - byte_col * 8)
            backdrop = None
            if bars_width == ROOM_X:
                # The right seam borrows the neighbour's first byte. Restore
                # the walkway from the last column inside the owning room.
                backdrop = b''.join(bytes((pixels[(top + y) * SCREEN_SIZE + 247],)) * ROOM_X
                                    for y in range(GATE_HEIGHT))
                initially_closed = False
            else:
                initially_closed = not gate.initially_open and bars_width > ROOM_X
        # Gate art is baked one column to the right of its block.  The solid
        # posts are part of the room art; the portcullis bars between them are
        # twenty-one pixels, clipped to the eight-pixel view at the right wall.
        patches[(room.number, block)] = _gate_patch(
            pixels, byte_col, top, bars_width, initially_closed, backdrop)
        rects.append((byte_col * 8, top, ((bars_width + 7) // 8) * 8, GATE_HEIGHT))
    for exit_ in room.exits:
        if exit_.kind != EXIT:
            continue
        byte_col = _exit_byte_col(exit_.col)
        top = ROOM_TOP + ROW_HEIGHT * exit_.row + FLOOR_Y_SHIFT - 11
        exit_patch = _exit_patch(pixels, byte_col, top)
        patches[(room.number, exit_.block)] = exit_patch
        rects.append((byte_col * 8 + EXIT_ARCH_LEFT, top + EXIT_ARCH_TOP,
                      EXIT_DOOR_WIDTH, 64 - EXIT_ARCH_TOP - EXIT_ARCH_BOTTOM))
    for pickup in room.swords:
        byte_col = (ROOM_X + TILE_WIDTH * pickup.col) // 8
        top = ROOM_TOP + ROW_HEIGHT * pickup.row + LANDING_Y - 12
        patches[(room.number, pickup.block)] = _sword_patch(pixels, byte_col, top)
        rects.append((byte_col * 8, top, 32, 18))
    for loose in room.loose:
        patches[(room.number, loose.block)] = _loose_patch(
            pixels, mask, room, loose, loose_intact[loose.block])
    for loose, row in incoming:
        key = room.number, loose.room, loose.block
        patches[key] = _incoming_loose_patch(pixels, loose, row)
    for block in range(30):
        kind = room.kind(block)
        if kind not in (2, DPRESS, PRESS, UPRESS):
            continue
        row, col = divmod(block, 10)
        byte_col = (ROOM_X + TILE_WIDTH * col) // 8
        row_top = ROOM_TOP + ROW_HEIGHT * row
        if kind == 2:
            patches[(room.number, block)] = _spike_patch(pixels, byte_col, row_top)
        else:
            patch, mask_frames = _plate_patch(pixels, byte_col, row_top + FLOOR_PROP_TOP,
                                               opener=kind == UPRESS)
            patches[(room.number, block)] = patch
            masks[(room.number, block)] = mask_frames

    coverage = _packed_mask(mask, rects)
    return RoomAsset(room.number, background, coverage, patches, masks)


# --------------------------------------------------------------------------
# Convenience
# --------------------------------------------------------------------------

def summarize(level=None):
    level = level or load()
    lines = [f'start room {level.start.room} block {level.start.block} '
             f'face {level.start.face:02X}',
             f'sword {level.sword.room}:{level.sword.block}'
             if level.sword else 'sword none']
    for number, room in level.rooms.items():
        gates = ','.join(f'{g.block}@{"open" if g.initially_open else "closed"}'
                         for g in room.gates)
        lines.append(f'{number:2d}: L{room.left:2d} R{room.right:2d} '
                     f'U{room.up:2d} D{room.down:2d} exit{room.exit_x:2d} '
                     f'guard={room.guard.block if room.guard else "-"} '
                     f'gates={gates or "-"} events={len(room.events)}')
    return '\n'.join(lines)


if __name__ == '__main__':
    print(summarize())
