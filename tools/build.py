#!/usr/bin/env python3
"""Build Prince of Persia Level 1 and the Vector-06C renderer probes."""
import argparse
import itertools
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw

from .art_source import actor_pixels, encode_background, gate_frames, health_markers
from . import level1 as world_data
from .paths import (ART, BUILD, LEVEL1_PATH, PHASES_FDD, POP, PRINCE_FDD, ROOT,
                    ROM_PATH, ROOMS_ART, SCENE_INC, SHIFT_INC, SRC)
from .room_codec import pack_room

TILE_ORIGIN = 32
TILE_WIDTH = 28
DRILL_GATE_LIFT = 4
SECTOR_BYTES = 1024
CYLINDER_BYTES = 2 * 5 * SECTOR_BYTES
DISK_BYTES = 80 * CYLINDER_BYTES
OVERLAY_CYLINDERS = 3
DIRECTORY_START = (1 + OVERLAY_CYLINDERS) * CYLINDER_BYTES
DIRECTORY_BYTES = 128 * 32
ASSET_CYLINDER = 1 + OVERLAY_CYLINDERS + 1
ROOM_CYLINDER = 18     # Code and all four 32 KiB EDD windows end before here.
WORLD_ROOMS = range(1, 25)
WORLD_OVERLAY_BYTES = 4096
WORLD_BACKGROUND_BYTES = 0x2000
WORLD_SCRATCH = 0x5f00
WORLD_OBJECT_BYTES = 132
WORLD_STAGE_BYTES = 0x7f00 - WORLD_SCRATCH  # Leave 256 bytes for the stack.
WALK_BLOCKED = (4, 7, 9, 12, 13, 18, 20)
WALK_BACKGROUND_BYTES = 0x1800
COVERAGE_BOTTOM_Y = 167
DOS_ROOMS_PATH = ROOMS_ART
DOS_ROOM_SIZE = (240, 189)
DOS_PALETTE = {(0, 0, 0): 0, (32, 32, 64): 1, (128, 128, 128): 2, (64, 96, 128): 3}
DOS_ROOM_TOP = 45  # selected floor's walkway lands at y=155..171 (actor feet 161)
APPLE_WALK_WIDTH = 14
WALK_GRID_WIDTH = 24  # --walk-probe tile origin 8, width 24; matches SETUPCHAR's logical units


def walk_scale(value):
    """Map Apple II logical pixels onto the probe's 24-pixel tile grid."""
    magnitude = (abs(value) * WALK_GRID_WIDTH + APPLE_WALK_WIDTH // 2) // APPLE_WALK_WIDTH
    return magnitude if value >= 0 else -magnitude


def walk_floor(tile):
    return 0 < tile < 26 and tile not in WALK_BLOCKED


def walking_rooms(level, start, row):
    # EQ.S: two 24×30 tile tables, two 256-byte link tables, then MAP.
    # CTRLSUBS.S GETLEFT/GETRIGHT use the first two bytes of each entry.
    rooms = {}
    pending = [start]
    while pending:
        room = pending.pop()
        if room in rooms:
            continue
        room_start = (room - 1) * 30
        offset = room_start + row * 10
        tiles = tuple(value & 31 for value in level[offset:offset + 10])
        map_entry = 2 * (24 * 30 + 256) + (room - 1) * 4
        neighbors = []
        for side, edge, entry in ((0, 0, 9), (1, 9, 0)):
            other = level[map_entry + side]
            if other and walk_floor(tiles[edge]):
                other_tile = (other - 1) * 30 + row * 10 + entry
                if walk_floor(level[other_tile] & 31):
                    neighbors.append(other)
                    pending.append(other)
                    continue
            neighbors.append(0)
        rooms[room] = offset, tiles, neighbors
    return rooms


def definitions(text):
    return {int(i): tuple(sum(int(x.replace('$', '0x'), 0) for x in v.replace('-', '+-').strip('+').split('+'))
                         for v in values.split(','))
            for i, values in re.findall(r'^:(\d+) db ([^;\n ]+)', text, re.M)}


def phases(text, first, last, start_x, direction, *, timeline=False):
    """Read poses; a timeline instead returns Y and a frame-zero end marker."""
    section = text.split('\n' + first, 1)[1].split('\n' + last, 1)[0]
    x, y = start_x, 0
    for line in section.splitlines():
        match = re.search(r'\bdb\s+([^;]+)', line.split(';', 1)[0])
        if not match:
            continue
        tokens = iter(t.strip() for t in match[1].split(','))
        for token in tokens:
            if token == 'goto':
                if timeline:
                    yield 0, x, y
                return
            if token in {'act', 'tap', 'setfall', 'chx', 'chy', 'effect'}:
                value = int(next(tokens))
                if token == 'setfall':
                    next(tokens)
                if token == 'chx':
                    x += (1 if timeline else 2) * direction * value
                elif token == 'chy':
                    y += value
            elif token in {'die', 'jard', 'jaru'}:
                continue
            elif token == 'aboutface':
                direction = -direction
            else:
                yield (int(token), x, y if timeline else direction)


def careful_steps(seq):
    """CTRL.S DoStepfwd: distances 1..13; clear ground and step-off use 11."""
    for distance in range(1, APPLE_WALK_WIDTH):
        if distance == 9:
            # step9 shows 121 without CHX, then jumps into step10 at 122.
            yield [(121, 0, 0), *world_script(seq, 'step10a ', 'step9\n')]
        else:
            yield world_script(seq, f'step{distance}' + (' ' if distance == 11 else '\n'),
                               f'step{distance - 1}\n' if distance > 1 else 'stoop\n')


def world_script(text, first, last):
    """Parse one Apple II sequence as (frame, signed X, Y) timeline entries."""
    return [(frame, x, y) for frame, x, y in phases(text, first, last, 0, 1, timeline=True) if frame]


def gate_plates(level, room_row, gate_tile, origin, width):
    # EQ.S blueprint layout; MOVER.S trigger/getloc/getscrn/getlastflag.
    spec, loc, links = 24 * 30, 2 * 24 * 30, 2 * 24 * 30 + 256
    gate = room_row + gate_tile
    target = (gate // 30 + 1, gate % 30)
    for column in range(10):
        tile = room_row + column
        kind = level[tile] & 31
        if kind not in (5, 6, 15):  # BGDATA.S: down/raised closer, opener
            continue
        for i in range(level[spec + tile], 256):
            entry = level[loc + i]
            if entry == 255:
                break
            linked_room = (level[links + i] >> 3 & 28) | (entry >> 5 & 3)
            if (linked_room, entry & 31) == target:
                start = origin + width * column
                if start < 256:
                    yield start, min(start + width - 1, 255), 1 if kind == 15 else 2
                break
            if entry & 128:
                break


def caption(scene, label, text):
    """Column-major bytes for a single background plane, bottom row first."""
    banner = Image.new('1', (192, 12))
    ImageDraw.Draw(banner).text((96, 6), text, fill=1, anchor='mm')
    left, top, right, bottom = banner.getbbox()
    first, end = left // 8, (right + 7) // 8
    scene.extend((f'{label}:', f'    .db {0xa4 + first},{255 - (20 + bottom - 1)},{end - first},{bottom - top}'))
    for x in range(first * 8, end * 8, 8):
        column = (sum(banner.getpixel((x + bit, y)) << (7 - bit) for bit in range(8))
                  for y in range(bottom - 1, top - 1, -1))
        scene.append('    .db ' + ','.join(map(str, column)))


# Horizontal projection for the hands planted on a shelf lip. The Apple II
# hang/climb frames keep the gripping hand at the same source-local point
# (about rows -66..-62 above the anchor, columns 2..5 forward) while the
# Vector room scales the shelf edge across 24-pixel tiles. After the story
# stretch these offsets keep that hand straddling the visible lip instead
# of lying inside the platform or in the void; off-planted frames stay 0.
LEDGE_HAND_DX = {
    1: {91: -1, 135: -2, 136: -2, 137: -1, 138: 0, 139: 2, 140: 3},
    -1: {91: 1, 135: 0, 136: 0, 137: 1, 138: 0, 139: -1, 140: -2},
}


def _world_actor_actions(seq):
    """Frames for level interactions, independent of the locomotion cursor."""
    stoop = world_script(seq, 'stoop\n', 'standup\n')
    crawl = world_script(seq, 'crawl\n', 'turndraw\n')
    standup = world_script(seq, 'standup\n', 'pickupsword\n')
    bump = world_script(seq, 'bump\n', 'bumpfall\n')
    hardbump = world_script(seq, 'hardbump\n', 'testfoot\n')
    hardbump_x = hardbump[-1][1]
    hardbump += [(frame, hardbump_x + x, y) for frame, x, y in standup]
    for name, frames in (
        ('ready', (171,)),
        ('draw', (207, 208, 209, 210, 158, 170)),
        ('attack', (168, 151, 152, 153, 154, 155, 156, 157)),
        ('block', (169, 150, 161, 162)),
        ('hurt', (172, 173, 174, 156, 157)),
        ('dead', (179, 180, 181, 182, 183, 185)),
        ('pickup', (229,) * 6 + (230, 231, 232)),
        ('crouch', tuple(frame for frame, _, _ in stoop + crawl)),
        ('standup', tuple(frame for frame, _, _ in standup)),
        ('bump', tuple(frame for frame, _, _ in bump)),
        ('hardbump', tuple(frame for frame, _, _ in hardbump)),
        ('fall', (102, 103, 104, 105, 106)),
        ('hang', (91,)),
        ('climb', (135, 136, 137, 138, 139, 140, 141, 142, 143, 144, 145, 146, 147, 148, 149, 118, 119)),
    ):
        for is_enemy in ((False, True) if name in ('ready', 'attack', 'hurt', 'dead') else (False,)):
            for direction in (1, -1):
                # The Apple II poses reach across a 63-line story. Keep
                # their hands on the ledge after stretching the room.
                hang_dy = world_data.SOURCE_ROW_HEIGHT - world_data.ROW_HEIGHT + 2
                climb_dx = walk_scale(-5 * direction)
                ledge_hand = LEDGE_HAND_DX[direction]

                def gesture(i, frame):
                    if name in ('hang', 'climb'):
                        x = 159 + ledge_hand.get(frame, 0)
                        if name == 'climb' and i >= 6:
                            return frame, x + climb_dx, direction, -world_data.ROW_HEIGHT
                        return frame, x, direction, hang_dy
                    if name == 'hardbump' and hardbump[i][2]:
                        return frame, 159, direction, hardbump[i][2]
                    return frame, 159, direction

                gestures = tuple(gesture(i, frame) for i, frame in enumerate(frames))
                yield name, is_enemy, direction, gestures
    for direction in (1, -1):
        for name, end in (('resheathe', 'fastsheathe'), ('fastsheathe', 'drinkpotion')):
            yield name, False, direction, tuple(
                (frame, 159, direction) for frame, _, _ in world_script(seq, name + '\n', end + '\n'))
        drink = phases(seq, 'drinkpotion\n', 'softland ;1 story\n', 0, -direction, timeline=True)
        yield 'drink', False, direction, tuple(
            (frame, 159 + walk_scale(x), direction) for frame, x, _ in drink if frame)
        yield 'blocked', True, direction, tuple(
            (frame, 159, direction) for frame in (167, 155, 156, 157))
    for name, end in (('advance', 'fastadvance'), ('retreat', 'strike')):
        for is_enemy in (False, True):
            for direction in (1, -1):
                poses = phases(seq, name + '\n', end + '\n', 0, -direction, timeline=True)
                yield name, is_enemy, direction, tuple(
                    (frame, 159 + walk_scale(x), direction) for frame, x, _ in poses if frame)


def generate(phase_cache=False, paired_columns=False, combat_entry=False, compact_strike=False,
             hybrid_strike=False, guard_drill=False, level1=b'', tiles=(), gate_tiles=(),
             tile_origin=TILE_ORIGIN, tile_width=TILE_WIDTH, walk_x=None,
             walk_rooms=None, start_room=None, walk_floor_row=1, *, world=None):
    BUILD.mkdir(parents=True, exist_ok=True)
    main, guard, other = (POP / 'Source/FRAMEDEF.S').read_text().split('\nALTSET', 2)
    frames = definitions(main), definitions(guard)
    swords = definitions(other.split('\nSWORDTAB\n')[1])
    seq = (POP / 'Source/SEQTABLE.S').read_text()

    def actor(pose, enemy):
        if pose[0] == 0:  # no second actor in the walking probe
            return {}
        frame, x, direction = pose[:3]
        img, sw, dx, dy, check = frames[enemy][frame]
        bank = 1 + ((img & 128) >> 5) + (sw >> 6)
        anchor = x + (walk_scale(dx) if world else 2 * dx) * direction + (
            (check >> 7) == (direction < 0))
        # Collapse art has deeper frame offsets; align it to the probe floor.
        bottom = (158 if 179 <= frame <= 185 else 161) + dy + (pose[3] if len(pose) == 4 else 0)
        art = dict(actor_pixels('4.GD' if enemy else str(bank), img & 127, anchor, bottom,
                                direction, walk=walk_x is not None and not enemy))
        if sw & 63 and frame >= 150:
            image, sx, sy = swords[sw & 63]
            if image:
                art.update(actor_pixels('3', image, anchor + sx * direction, bottom + sy,
                                        direction, sword=True))
        if walk_x is not None:
            # CHTAB stores left-facing art. The benchmark draws it unmirrored
            # for negative direction; walking uses that sign for screen right.
            art = {(2 * x - 1 - a, b): color for (a, b), color in art.items()}
        left_edge, right_edge = (0, 256) if walk_x is not None else (96, 208)
        low, high = (40, 167) if walk_x is not None else (104, 167)
        assert all(left_edge <= a < right_edge and low <= b <= high for a, b in art), pose
        return art

    def leading_edge(pose):
        direction = pose[2]
        art = actor(pose, False)
        if not art:
            return 0
        edge = max((159 - x) * direction for x, _ in art)
        if frames[0][pose[0]][4] & 0x20:  # Fthinmark in FRAMEDEF.S
            edge -= walk_scale(3)
        edge = max(0, edge)
        assert edge < 128, (pose, edge)
        return -direction * edge

    # Scripted placement near the portcullis; each clip follows its own CHX.
    run = list(phases(seq, 'startrun\n', 'runcyc7 ', 185, -1))
    turn = list(phases(seq, 'turndraw\n', 'turn\n', 127, -1))
    ready = list(phases(seq, 'engarde\n', ':loop db 171', 141, 1))
    ready.extend([(171, 159, 1)] * 4)
    strike = list(phases(seq, 'strike\n', 'blockedstrike\n', 159, 1))
    # Leave room to test both sides of the block-range boundary with --dx.
    guard_x = 143 if guard_drill else 144
    block = list(phases(seq, 'readyblock\n', 'strikeblock\n', guard_x, -1))
    counter = list(phases(seq, 'strike\n', 'blockedstrike\n', 137, -1))
    assert all((run, turn, ready, strike, block, counter))
    still = (171, guard_x, -1)
    kid = run + turn + ready + strike + [(171, 159, 1)] * len(counter)
    enemy = ([still] * (len(run) + len(turn) + len(ready) + 2)
             + block + [still] * (len(strike) - len(block) - 2) + counter)
    if combat_entry:
        kid = ready + strike
        enemy = [still] * (len(ready) + 2) + block + [still] * (len(strike) - len(block) - 2)
        parry_start = len(kid)
        kid += list(phases(seq, 'readyblock\n', 'strikeblock\n', ready[-1][1], ready[-1][2]))
        enemy += [still] * (len(kid) - parry_start)
    else:
        parry_start = len(kid)
    if walk_x is not None:
        left, right = 1, -1
        kid = [(15, 159, left), (15, 159, right)]
        walk_actions = {}
        walk_motion = {}
        walk_pose_flags = {}
        step_tables = []
        step_records = set()
        for name, direction in (('left', left), ('right', right)):
            if world:
                ranges = []
                for step in careful_steps(seq):
                    begin = len(kid)
                    kid.extend((frame, 159 - direction * walk_scale(x), direction)
                               for frame, x, _ in step)
                    ranges.append((begin, len(kid)))
                step_records.update(range(ranges[0][0], len(kid)))
                step_tables.append(f'careful_{name}:')
                for pixels in range(1, walk_scale(13) + 1):
                    units = (pixels * APPLE_WALK_WIDTH + WALK_GRID_WIDTH // 2) // WALK_GRID_WIDTH
                    begin, end = ranges[units - 1]
                    step_tables.append(f'    .dw pose_{begin},pose_{end}')
                continue
            step = [(frame, walk_scale(x)) for frame, x, _ in
                    phases(seq, 'step8\n', 'step7\n', 0, -direction, timeline=True)]
            travel = max(abs(x) for _, x in step)
            walk_actions[f'walk_{name}'] = len(kid), step[-1][1], -direction * travel
            kid.extend((frame, 159 + x, direction) for frame, x in step[:-1])
        for name, direction in (('left', left), ('right', right)):
            run_frames = [(frame, walk_scale(x)) for frame, x, _ in
                          phases(seq, 'startrun\n', 'stand\n', 0, -direction, timeline=True)]
            walk_actions[f'run_{name}'] = len(kid), 0, 0
            walk_actions[f'cycle_{name}'] = len(kid) + 6, 0, 0
            walk_actions[f'reverse_cycle_{name}'] = len(kid) + 12, 0, 0
            for (frame, x), (_, next_x) in itertools.pairwise(run_frames):
                walk_motion[len(kid)] = next_x - x
                if not world:
                    walk_pose_flags[len(kid)] = frame
                kid.append((frame, 159, direction))
            walk_actions[f'run_{name}_end'] = len(kid), 0, 0
        # Original SEQTABLE.S scripts on the probe's 24-pixel grid. Each
        # action keeps every pose and uses cumulative rounding for exact travel.
        for action, first, last in (
            ('jump', 'runjump\n', 'rdiveroll\n'),
            ('standing_jump', 'standjump\n', 'runjump\n'),
            ('brake', 'runstop\n', 'jumpup\n'),
            ('reverse', 'runturn\n', 'fightfall\n'),
            ('turn', 'turn\n', 'runturn\n'),
            ('vertical', 'highjump\n', 'superhijump\n'),
            ('vertical_ceiling', 'jumpup\n', 'highjump\n'),
        ):
            if world and action == 'vertical_ceiling':
                continue
            for name, direction in (('left', left), ('right', right)):
                walk_actions[f'{action}_{name}'] = len(kid), 0, 0
                # The standing turn aboutfaces before its first pose; every
                # other script turns at its end and keeps the current facing.
                facing = direction if action == 'turn' else -direction
                poses = list(phases(seq, first, last, 0, facing, timeline=True))
                if action.startswith('vertical'):
                    poses.pop()
                    poses.extend(phases(seq, 'hangdrop ;1/2 story\n', 'hangfall ;1/2 story\n',
                                        0, -direction, timeline=True))
                scaled = [(frame, walk_scale(x), y) for frame, x, y in poses]
                leading = True
                for (frame, x, y), (_, next_x, _) in itertools.pairwise(scaled):
                    if action == 'turn' and not world:
                        pose = (frame, 159 + x, direction)
                        walk_motion[len(kid)] = 0
                    elif action == 'turn':
                        # The world keeps the foot planted; only the sprite
                        # shifts relative to the final turn pose.
                        pose = (frame, 159 + x - scaled[-1][1], direction)
                    else:
                        pose = (frame, 159, direction)
                        # A chx before the first pose has no earlier frame to
                        # attach to; fold it into the first pose's motion.
                        walk_motion[len(kid)] = next_x if leading else next_x - x
                    leading = False
                    if action in ('jump', 'standing_jump') or action.startswith('vertical'):
                        pose += (y,)
                    if 39 <= frame <= 41 or 21 <= frame <= 23:
                        walk_pose_flags[len(kid)] = 1
                    if frame in (24, 25, 40, 41, 42, 102, 103, 104, 105, 106):
                        walk_pose_flags[len(kid)] = walk_pose_flags.get(len(kid), 0) | 4
                    if action == 'vertical' and frame == 79:
                        walk_pose_flags[len(kid)] = 2
                    kid.append(pose)
                if action == 'turn':
                    walk_actions[f'{action}_{name}'] = (
                        walk_actions[f'{action}_{name}'][0], scaled[0 if world else -1][1], 0)
                walk_actions[f'{action}_{name}_end'] = len(kid), 0, 0
        if world:
            for name, direction in (('left', left), ('right', right)):
                test_frames = [(frame, walk_scale(x)) for frame, x, _ in
                               phases(seq, 'testfoot\n', 'stepback\n', 0, -direction, timeline=True)]
                walk_actions[f'testfoot_{name}'] = len(kid), 0, 0
                step_records.update(range(len(kid), len(kid) + len(test_frames) - 1))
                kid.extend((frame, 159 + x, direction) for frame, x in test_frames[:-1])
                walk_actions[f'testfoot_{name}_end'] = len(kid), 0, 0
        # Original staircase faces left while moving up and to screen right.
        walk_actions['exit_stairs'] = len(kid), 0, 0
        # Stop before the disabled return to stand: its goto would emit
        # another blank pose after the thirteen zeros preceding nextlevel.
        stairs = phases(seq, 'climbstairs\n', ' do 0\n', 0, -1, timeline=True)
        kid.extend((frame, 159 + walk_scale(x), left, y) for frame, x, y in stairs)
        enemy = [(0, 159, left)] * len(kid)
        parry_start = len(kid)
    predecessors = {}
    damage_poses = {}
    damage_refills = set()
    if guard_drill:
        guard_attack = len(kid)
        guard_strike = list(phases(seq, 'strike\n', 'blockedstrike\n', still[1], still[2]))
        kid_still = ready[-1]
        kid.extend([kid_still] * len(guard_strike))
        enemy.extend(guard_strike)
        guard_end = len(kid)
        parry = list(phases(seq, 'readyblock\n', 'strikeblock\n', kid_still[1], kid_still[2]))
        blocked = next(phases(seq, 'blockedstrike\n', 'blocktostrike\n', still[1], still[2]))
        kid.extend((parry[0], (161, *parry[1][1:]), parry[1]))
        enemy.extend((guard_strike[2], blocked, guard_strike[3]))
        predecessors.update({0: 0, guard_attack: len(ready) - 1,
                             guard_end: guard_attack + 1, guard_end + 2: guard_end})
        # Unlike the animation-only scenes, the idle guard does not auto-parry.
        enemy[len(ready):parry_start] = [still] * len(strike)
        for victim, attacker, target, attacker_stance, extension in (
            ('prince', guard_strike, kid_still, still, guard_attack + 4),
            ('guard', strike, still, kid_still, len(ready) + 4),
        ):
            _, x, direction = target
            # stabbed moves back ten Apple II units before jumping to guy8.
            # Probe art extends towards -direction, so recoil goes the other way.
            recover_x = x + 20 * direction
            recoil = [(frame, px, direction) for frame, px, _ in
                      phases(seq, 'stabbed\n', 'strikeadv\n', x, -direction)]
            for outcome, reaction in (
                ('hurt', recoil + [(156, recover_x, direction), (157, recover_x, direction)]),
                ('dead', list(phases(seq, 'dropdead\n', 'impale\n', x, direction))),
            ):
                start = len(kid)
                damage_poses[f'{victim}_{outcome}'] = start
                predecessors[start] = extension - 1
                continuation = attacker[4:] + [attacker_stance] * (len(reaction) - 4)
                if victim == 'prince':
                    kid.extend(reaction)
                    enemy.extend(continuation)
                else:
                    kid.extend(continuation)
                    enemy.extend(reaction)
                    damage_refills.update(2 * pose + 1 for pose in range(start, start + 4))
                if outcome == 'dead':
                    # The attacker is already standing still during the last two poses.
                    damage_refills.update(2 * pose + (victim == 'prince')
                                          for pose in range(start + 4, len(kid)))
        step_poses = {}
        for action, end in (('advance', 'fastadvance'), ('retreat', 'strike')):
            _, x, direction = kid_still
            # CHX is forward-positive; the probe's art faces -direction.
            step = [(frame, px, direction) for frame, px, _ in
                    phases(seq, action + '\n', end + '\n', x, -direction)]
            start = len(kid)
            predecessors[start] = len(ready) - 1
            kid.extend(step)
            enemy.extend([still] * len(step))
            step_poses[action] = start, step[-1][1] - x
        _, x, direction = still
        guard_step = [(frame, px, direction) for frame, px, _ in
                      phases(seq, 'advance\n', 'fastadvance\n', x, -direction)]
        guard_advance = len(kid)
        predecessors[guard_advance] = len(ready) - 1
        enemy.extend(guard_step)
        kid.extend([kid_still] * len(guard_step))
        guard_advance_dx = guard_step[-1][1] - x
    # The standard ROM keeps the native phase; EDD stores all eight pixel phases.
    scratch = WORLD_SCRATCH if world else 0x5f00 if walk_x is not None else 0x7700

    assets = {}
    lists = {}

    def draw_list(pose, enemy, phase_shift, compact=False, assets=assets, lists=lists):
        x = pose[1] + phase_shift
        strips = {}
        for (px, y), color in actor(pose, enemy).items():
            px += phase_shift
            row = strips.setdefault(px // 8 - x // 8, {}).setdefault(y, [0, 0])
            bit = 128 >> (px & 7)
            row[0] |= bit if color & 1 else 0
            row[1] |= bit if color & 2 else 0
        if paired_columns:
            columns = {}
            for col, rows in strips.items():
                top, bottom = min(rows), max(rows)
                data = bytes(value for y in range(bottom, top - 1, -1)
                             for value in rows.get(y, (0, 0)))
                columns[col] = (161 - bottom, 162 - top, assets.setdefault(data, len(assets)))
            commands = []
            for col in sorted(columns.keys() | {col + 1 for col in columns}):
                sources = columns.get(col), columns.get(col - 1)
                limits = sorted({edge for source in sources if source for edge in source[:2]})
                for start, end in itertools.pairwise(limits):
                    pointers = tuple((source[2], 2 * (start - source[0]))
                                     if source and source[0] <= start < source[1] else None
                                     for source in sources)
                    if any(pointer is not None for pointer in pointers):
                        commands.append((end - start, col & 255, start & 255, pointers))
            return lists.setdefault((x & 7, tuple(commands)), len(lists))
        commands = []
        for col, rows in sorted(strips.items()):
            top, bottom = min(rows), max(rows)
            data = bytearray()
            for y in range(bottom, top - 1, -1):
                lo, hi = rows.get(y, (0, 0))
                if not compact:
                    data.append(255 ^ (lo | hi))
                data.extend((lo, hi))
            asset = assets.setdefault(bytes(data), len(assets))
            count = bottom - top + 1
            assert 0 < count <= 64
            commands.append((count | (128 if compact else 0), col & 255, (161 - bottom) & 255, asset))
        return lists.setdefault((x & 7, tuple(commands)), len(lists))

    actors = ([(pose, False) for pose in kid] if world else
              [(pose, is_enemy) for pair in zip(enemy, kid, strict=True)
               for pose, is_enemy in zip(pair, (True, False), strict=True)])
    world_actors = []
    if world:
        # Each WORLD slot holds only the body poses it can actually draw.
        # The two high address bits select the slot; offsets are slot-local.
        slot_actors = [[] for _ in range(4)]
        actor_offsets = {}

        def world_actor_offset(pose, slot, is_enemy=False):
            # The record supplies X. All stride lengths share the same art.
            if not is_enemy and 121 <= pose[0] <= 132:
                pose = (pose[0], 159, *pose[2:])
            key = pose, slot, is_enemy
            if key not in actor_offsets:
                actor_offsets[key] = slot << 14 | len(slot_actors[slot]) * 2
                slot_actors[slot].append((pose, is_enemy))
            return actor_offsets[key]

        walk_draws = [world_actor_offset(pose, int(pose[2] == -1)) for pose in kid]
        for name, is_enemy, direction, poses in _world_actor_actions(seq):
            records = []
            # The draw pointer selects its own bank. Keep the records in
            # the action window but share recovery art with locomotion.
            slot = int(direction == -1)
            if name not in ('resheathe', 'fastsheathe'):
                slot += 2
            for pose in poses:
                records.append((pose[1], world_actor_offset(pose, slot, is_enemy)))
            world_actors.append((name, is_enemy, direction, records))
    # Hybrid draw commands pack the phase-table byte offset into the low byte.
    assert not hybrid_strike or len(actors) * 2 <= 256
    strike_start = (len(kid) if walk_x is not None else len(ready) if combat_entry
                    else len(run) + len(turn) + len(ready))
    refill_actors = {}
    refill_indices = {}
    if hybrid_strike:
        for i, (pose, is_enemy) in enumerate(actors):
            prince_continues = not is_enemy and strike_start < i // 2 < parry_start
            guard_continues = (guard_drill and is_enemy
                               and guard_attack <= i // 2 < damage_poses['guard_hurt']
                               and 151 <= pose[0] <= 157)
            steps = (guard_drill and step_poses['advance'][0] <= i // 2
                     and is_enemy == (i // 2 >= guard_advance))
            if prince_continues or guard_continues or steps or i in damage_refills:
                canonical, index = refill_indices.setdefault(
                    (pose, is_enemy), (i, len(refill_indices)))
                refill_actors[i] = canonical, index
    scene = ['scene:', f'pose_size = {5 if world else 10 if walk_x is not None else 8}']
    for i, (pose, is_enemy) in enumerate(actors[:len(kid) if world else 2 * len(kid)]):
        if world:
            # WORLD records omit the shared baseline byte; place_actor adds it.
            flags = walk_pose_flags.get(i, 0)
            edge = leading_edge(pose)
            if i in step_records:
                # Atomic steps need more than five bits of reach, but no per-pose DX.
                walk_motion[i] = edge
            else:
                assert -16 <= edge < 16, (pose, edge)
                flags |= (edge + 16) << 3
            scene.extend((f'pose_{i}:', f'    .db {pose[1]}',
                          f'    .dw {walk_draws[i]}',
                          f'    .db {walk_motion.get(i, 0) & 255},{flags}'))
            continue
        if i % 2 == 0:
            scene.append(f'pose_{i // 2}:')
            if phase_cache:
                # The shadow uses the prince's existing pointer in every phase slot.
                scene.extend(('.if SHADOW', f'    .db {kid[i // 2][1] - 8},161',
                              f'    .dw {(i + 1) * 2}', '.endif', '.if !SHADOW'))
        draw = str(i * 2) if phase_cache else f'draw_{draw_list(pose, is_enemy, 0)}'
        if i in refill_actors:
            draw = str((1 + 2 * refill_actors[i][1]) * 256 + i * 2)
        if walk_x is not None and not is_enemy and pose[2] == -1:
            draw = str(i * 2 | 0x8000)
        scene.extend((f'    .db {pose[1]},161', f'    .dw {draw}'))
        if phase_cache and i % 2 == 0:
            scene.append('.endif')
        if walk_x is not None and i % 2:
            index = i // 2
            scene.append(f'    .db {walk_motion.get(index, 0) & 255},{walk_pose_flags.get(index, 0)}')
    scene.extend(('scene_end:',
                  f'strike_pose = {"scene_end" if walk_x is not None else f"pose_{strike_start}"}',
                  f'input_start = pose_{strike_start - 4}',
                  f'hold_pose = pose_{strike_start - 1}',
                  f'strike_end = pose_{parry_start}' if combat_entry else 'strike_end = scene_end',
                  f'scratch = {scratch}'))
    if world:
        scene.extend((f'careful_full = {walk_scale(11)}',
                      f'careful_probe = {walk_scale(13) + 1}', *step_tables))
        stoop = world_script(seq, 'stoop\n', 'standup\n')
        crawl = world_script(seq, 'crawl\n', 'turndraw\n')
        dive = world_script(seq, 'rdiveroll\n', 'sdiveroll\n')
        assert [frame for frame, _, _ in dive] == [107, 108, 109, 109, 109]
        standup = world_script(seq, 'standup\n', 'pickupsword\n')
        bump = world_script(seq, 'bump\n', 'bumpfall\n')
        hardbump = world_script(seq, 'hardbump\n', 'testfoot\n')
        hardbump += [(frame, hardbump[-1][1] + x, y) for frame, x, y in standup]
        def signed_db(values):
            return '    .db ' + ','.join(str(value & 255) for value in values)
        scene.extend((
            f'world_bump_back = {walk_scale(-bump[0][1])}',
            f'world_hardland_forward = {walk_scale(3)}',
            'world_pose_hard = 4',
            f'world_dive_first = {len(stoop) + len(crawl)}',
            f'world_dive_last = {len(stoop) + len(crawl) + len(dive) - 1}',
            'world_crouch_offsets:',
            signed_db([walk_scale(x) for _, x, _ in stoop + crawl + dive]),
            'world_standup_offsets:',
            signed_db([walk_scale(x) for _, x, _ in standup]),
            'world_hardbump_offsets:',
            signed_db([walk_scale(x) for _, x, _ in hardbump]),
        ))
        pass
    if walk_x is not None:
        scene.extend(('walk_left_idle = pose_0', 'walk_right_idle = pose_1',
                      f'walk_initial_dx = {(walk_x - 159) & 255}', 'walk_anchor = 159'))
        for name, (start, delta, reach) in walk_actions.items():
            scene.append(f'{name} = {"scene_end" if start == len(kid) else f"pose_{start}"}')
            if name.startswith('walk_'):
                scene.extend((f'{name}_dx = {delta & 255}', f'{name}_reach = {reach & 255}'))
            if name.startswith('turn_'):
                scene.append(f'{name}_dx = {delta & 255}')
        caption(scene, 'exit_banner',
                'LEVEL 1 COMPLETE' if world else 'DEMO COMPLETE / CTRL TO RESTART')
        if world:
            caption(scene, 'death_banner', 'CTRL+DOWN TO RESTART')
    if guard_drill:
        for label, pose in (
            ('guard_attack', guard_attack), ('guard_windup', guard_attack + 2),
            ('guard_extension', guard_attack + 4), ('guard_recovery', guard_attack + 5),
            ('guard_parry_windup', guard_end), ('guard_blocked', guard_end + 1),
            ('guard_parry_miss', guard_end + 2), ('prince_extension', strike_start + 4),
            *damage_poses.items(),
        ):
            scene.append(f'{label} = pose_{pose}')
        scene.append(f'prince_recoil_dx = {20 * kid_still[2] & 255}')
        scene.append(f'guard_retreat = {20 * still[2] & 255}')
        scene.append(f'guard_advance = pose_{guard_advance}')
        scene.append(f'guard_advance_dx = {guard_advance_dx}')
        scene.append(f'prince_stance_x = {kid_still[1]}')
        scene.append(f'guard_stance_x = {still[1]}')
        for action, (start, delta) in step_poses.items():
            scene.append(f'prince_{action} = pose_{start}')
            scene.append(f'{action}_dx = {delta & 255}')
        step_poses['guard_advance'] = guard_advance, guard_advance_dx
        # getopdist adds 13 Apple II units for opponents facing each other.
        # This scene uses two Vector pixels per Apple II movement unit.
        distance = 2 * 13 + (kid_still[1] - still[1]) * -still[2]
        scene.append(f'guard_distance = {distance}')

    if walk_rooms:
        room_backgrounds = {
            room: _dos_room_assets(room, tile_origin, walk_floor_row)
            for room in walk_rooms
        }
        # Reserve staging below the live renderer buffers, outside mapped VRAM.
        if any(len(background) > WALK_BACKGROUND_BYTES for background, _ in room_backgrounds.values()):
            raise SystemExit('Walking background exceeds the staging area')
    loaded_bytes = 0
    if phase_cache:
        disk = bytearray()
        sizes = []
        payloads = []
        refill = []
        refill_offsets = {}
        refill_draws = {}
        # Walking shifts aligned strips at draw time. Store each direction
        # in its own slot; combat instead indexes eight slots by pixel phase.
        world_edd_records = {}
        if world:
            for name, is_enemy, direction, records in world_actors:
                side = 'left' if direction == 1 else 'right'
                phase = 2 if direction == 1 else 3
                if name in ('fall', 'hang', 'climb'):
                    motion = 'ledge' if name == 'hang' else name
                    label = f'world_{motion}_{side}'
                    special = True
                else:
                    who = 'guard' if is_enemy else 'prince'
                    label = f'world_{who}_{name}_{side}'
                    special = False
                world_edd_records.setdefault(phase, []).append(
                    (label, records, special))
        action_record_offsets = {}
        for phase in range(4 if world else 2 if walk_x is not None else 8):
            assets.clear()
            lists.clear()
            pointers = []
            phase_actors = slot_actors[phase] if world else actors
            for i, (pose, is_enemy) in enumerate(phase_actors):
                if not world and walk_x is not None and (not pose[0] or pose[2] != (1, -1)[phase & 1]):
                    pointers.append(None)
                    continue
                compact = compact_strike and i // 2 > strike_start
                shift = ((0 if walk_x is not None else phase) - pose[1]) % 8
                if i not in refill_actors:
                    pointers.append(draw_list(pose, is_enemy, shift, compact))
                    continue
                if not phase:
                    pointers.append(draw_list(pose, is_enemy, shift, True))
                    continue
                if i != refill_actors[i][0]:
                    pointers.append(None)
                    continue
                if phase == 1:
                    # The phase-zero list already contains absolute EDD pointers.
                    # Read those back from the unrelocated first payload.
                    data = payloads[0][0]
                    offset = int.from_bytes(data[i*2:i*2+2], 'little') - 0x8000
                    columns = {}
                    while count := data[offset]:
                        col, encoded_row = data[offset+1:offset+3]
                        row = (encoded_row + 128) % 256 - 128
                        address = int.from_bytes(data[offset+3:offset+5], 'little')
                        columns[col] = (row, row + (count & 127), address)
                        offset += 5
                    zero_source = 0x8000 + len(data) - 128
                    refill.append(f'refill_{i}:')
                    output = 0
                    offsets = refill_offsets[i] = {}
                    refill_draws[i] = {}
                    for col in sorted(columns.keys() | {(col + 1) & 255 for col in columns}):
                        inputs = columns.get(col), columns.get((col - 1) & 255)
                        edges = sorted({edge for span in inputs if span for edge in span[:2]})
                        row, end = edges[0], edges[-1]
                        for first, last in itertools.pairwise(edges):
                            dst = output + 2 * (first - row)
                            active = [(1 + 7 * kind, address + 2 * (first - start))
                                      for kind, span in enumerate(inputs) if span
                                      for start, stop, address in (span,) if start <= first < stop]
                            for merge, (page, src) in enumerate(active or [(1, zero_source)]):
                                refill.extend((
                                    f'    .db {page + 128 * merge}',
                                    f'    .dw {src},refill_buffer + {dst}',
                                    f'    .db (refill_buffer + {dst + 2 * (last - first)}) & 255'))
                        height = end - row
                        assert 0 < height <= 64
                        offsets[col] = (row, output)
                        output += 2 * height
                    assert output <= 1024
                    refill.append('    .db 0')
                    refill.append(f'    .dw refill_draw_table_{i}')
                # Only composite visible spans; transparent padding in the
                # shared buffer must not expand the dirty region in VRAM.
                local_lists = {}
                draw_list(pose, is_enemy, shift, True, {}, local_lists)
                (_, commands), = local_lists
                draw = []
                for count, col, encoded_row, _ in commands:
                    row = (encoded_row + 128) % 256 - 128
                    start, output = refill_offsets[i][col]
                    draw.append((count, col, encoded_row, output + 2 * (row - start)))
                refill_draws[i].setdefault(tuple(draw), []).append(phase)
                pointers.append(None)
            base = 0x8000
            data = bytearray(len(pointers) * 2)
            pointer_fields = [i * 2 for i, draw in enumerate(pointers) if draw is not None]
            command_size = 7 if paired_columns else 5
            art_address = base + len(data) + sum(1 + command_size * len(cmds) for _, cmds in lists)
            addresses = []
            for blob in assets:
                addresses.append(art_address)
                art_address += len(blob)
            if art_address + (128 if paired_columns else 0) > 0x10000:
                raise SystemExit(f'Phase {phase} artwork needs {art_address - base} bytes; '
                                 'it exceeds the 32 KiB EDD window')
            offsets = []
            for _, commands in lists:
                offsets.append(base + len(data))
                for count, col, row, asset in commands:
                    data.extend((count, col, row))
                    if paired_columns:
                        for source in asset:
                            ptr = art_address if source is None else addresses[source[0]] + source[1]
                            pointer_fields.append(len(data))
                            data.extend(ptr.to_bytes(2, 'little'))
                    else:
                        pointer_fields.append(len(data))
                        data.extend(addresses[asset].to_bytes(2, 'little'))
                data.append(0)
            for i, draw in enumerate(pointers):
                if draw is None:
                    continue
                data[i * 2:i * 2 + 2] = offsets[draw].to_bytes(2, 'little')
            for blob in assets:
                data.extend(blob)
            if paired_columns or (hybrid_strike and not phase):
                # Transparent rows for gaps between main and carry spans.
                data.extend(bytes(128))
            if phase in world_edd_records:
                for label, records, special in world_edd_records[phase]:
                    action_record_offsets[label] = len(data)
                    for x, offset in records:
                        data.extend((x & 255, offset & 255, offset >> 8))
                        if special:
                            data.extend((0, 129))
                    if special:
                        action_record_offsets[label + '_end'] = len(data)
            sizes.append(len(data))
            limit = 0x8000 if walk_x is not None else 0x4000
            if len(data) > limit:
                raise SystemExit(f'Phase {phase} is {len(data)} bytes (slot limit {limit})')
            payloads.append((data, pointer_fields))
        pack_slots = compact_strike or walk_x is not None
        slot = max(4096, 1 << (max(sizes) - 1).bit_length())
        slots_per_bank = min(8, 0x8000 // slot)
        slot_addresses = []
        for phase, (data, pointer_fields) in enumerate(payloads):
            # Rebase list and strip pointers into their slot in the EDD window.
            if pack_slots:
                # The renderer needs page alignment, not equal-sized slots.
                if len(disk) % 0x8000 + len(data) > 0x8000:
                    disk.extend(bytes(-len(disk) % 0x8000))
                bank, delta = divmod(len(disk), 0x8000)
            else:
                bank, index = divmod(phase, slots_per_bank)
                delta = index * slot
            slot_addresses.append((bank, delta))
            for offset in pointer_fields:
                ptr = int.from_bytes(data[offset:offset+2], 'little') + delta
                data[offset:offset+2] = ptr.to_bytes(2, 'little')
            disk.extend(data.ljust((len(data) + 255) & ~255 if pack_slots else slot, b'\0'))
        scene.append('phase_slots:')
        for bank, offset in slot_addresses:
            scene.append(f'    .db {0xe0 + bank},{0x80 + offset // 256}')
        if world:
            left_bank, left_delta = slot_addresses[2]
            right_bank, right_delta = slot_addresses[3]
            assert right_bank == left_bank + 1 and right_delta == left_delta
            scene.append(f'world_action_bank = {0xe0 + left_bank}')
            for phase, entries in world_edd_records.items():
                bank, delta = slot_addresses[phase]
                for label, _, special in entries:
                    address = 0x8000 + delta + action_record_offsets[label]
                    scene.append(f'{label} = {address}')
                    if special:
                        end = 0x8000 + delta + action_record_offsets[label + '_end']
                        scene.append(f'{label}_end = {end}')
        if hybrid_strike:
            assert slot_addresses[0] == (0, 0)
            scene.append('refill_table:')
            for i, _ in refill_indices.values():
                scene.append(f'    .dw refill_{i}')
            scene.extend(refill)
            for i, lists_by_geometry in refill_draws.items():
                labels = {}
                bodies = []
                for j, (commands, matching_phases) in enumerate(lists_by_geometry.items()):
                    label = f'refill_draw_{i}_{j}'
                    labels.update(dict.fromkeys(matching_phases, label))
                    bodies.append(label + ':')
                    for count, col, row, offset in commands:
                        bodies.extend((f'    .db {count},{col},{row}',
                                       f'    .dw refill_buffer + {offset}'))
                    bodies.append('    .db 0')
                scene.append(f'refill_draw_table_{i}:')
                scene.extend(f'    .dw {labels[phase]}' for phase in range(1, 8))
                scene.extend(bodies)
        if combat_entry or walk_x is not None:
            # Keep each room's background and coverage together in one EDD window.
            # WORLD emits event links and specifications in scene.inc;
            # the runtime reads only the 30 raw BLUETYPE bytes per room.
            terrain = level1[:30 * len(world[0].rooms)] if world else level1
            sources = [('LEVEL1', terrain)]
            if walk_rooms:
                sources.extend((room, background + coverage)
                               for room, (background, coverage) in room_backgrounds.items())
            # Fill the tightest available window tail with each asset,
            # largest first. Phase slots stay page-aligned and untouched.
            ends = [0] * 4
            for (bank, offset), size in zip(slot_addresses, sizes, strict=True):
                ends[bank] = offset + ((size + 255) & ~255 if pack_slots else slot)
            disk.extend(bytes(-len(disk) % 0x8000))
            resident = {}
            for name, blob in sorted(sources, key=lambda source: -len(source[1])):
                if blob in resident:
                    bank, used = resident[blob]
                else:
                    bank = max((i for i in range(4) if ends[i] + len(blob) <= 0x8000),
                               key=ends.__getitem__, default=None)
                    if bank is None:
                        raise SystemExit(f'{name} does not fit in the EDD preload')
                    used = ends[bank]
                    start = bank * 0x8000 + used
                    disk.extend(bytes(max(0, (bank + 1) * 0x8000 - len(disk))))
                    disk[start:start + len(blob)] = blob
                    ends[bank] += len(blob)
                    resident[blob] = bank, used
                if name == 'LEVEL1' and (guard_drill or walk_x is not None):
                    scene.extend((f'level1_edd = {0xe0 + bank}',
                                  f'level1_tiles = {0x8000 + used}'))
                if isinstance(name, int):
                    background, coverage = room_backgrounds[name]
                    offset, tiles, neighbors = walk_rooms[name]
                    # The left half of the doorway is terrain 16. The demo's
                    # DOS backdrop depicts it already open, unlike raw BlueSpec.
                    exit_x = next((tile_origin + (i + 1) * tile_width - 4
                                   for i, tile in enumerate(tiles) if tile == 16), 0)
                    left, right = (f'walk_room_{room}' if room else '0' for room in neighbors)
                    scene.extend((f'walk_room_{name}:',
                                  f'    .dw level1_tiles + {offset},{left},{right}',
                                  f'    .db {0xe0 + bank}',
                                  f'    .dw {0x8000 + used},{len(background)},{len(coverage)}'))
                    scene.append(f'    .db {exit_x}')
                print(f'EDD source {name}: window {bank}, {0x8000 + used:04X}h, {len(blob)} bytes')
            if world:
                scene.extend(_world_metadata(*world, disk, ends))
                print(f'EDD free bytes by window: {[0x8000 - end for end in ends]}')
        scene.append(f'preload_banks = {len(disk) // 0x8000}')
        if walk_rooms or world:
            scene.append(f'walk_start_room = walk_room_{start_room}')
        if walk_rooms:
            scene.append(f'walk_background_buffer = {scratch - 256 - WALK_BACKGROUND_BYTES}')
        loaded_bytes = len(disk)
        disk.extend(bytes(DISK_BYTES - len(disk)))
        PHASES_FDD.write_bytes(disk)
        art_bytes = sum(sizes)
        print(f'EDD phase payloads (bytes): {sizes}')
        print(f'EDD loaded: {loaded_bytes} bytes')
    else:
        for (phase, commands), index in lists.items():
            scene.extend((f'draw_{index}:', f'    .db {phase}'))
            for count, col, row, asset in commands:
                scene.append(f'    .db {count},{col},{row}')
                if paired_columns:
                    scene.append('    .dw ' + ','.join(
                        f'art_{pointer[0]} + {pointer[1]}' if pointer else 'empty_column'
                        for pointer in asset))
                else:
                    scene.append(f'    .dw art_{asset}')
            scene.append('    .db 0')
        for blob, index in assets.items():
            scene.append(f'art_{index}:')
            for i in range(0, len(blob), 24):
                scene.append('    .db ' + ','.join(map(str, blob[i:i+24])))
        art_bytes = sum(map(len, assets))
    SCENE_INC.write_text('\n'.join(scene) + '\n')
    if not world:
        # Probe renderers index page-aligned tables with the source byte.
        shifts = ['    .align 256', 'shift_tables:']
        pages = (
            ('.if ROTATE_TABLES', lambda byte, phase: (byte >> phase) | ((byte << (8 - phase)) & 255)),
            ('.endif\n.if !ROTATE_TABLES', lambda byte, phase: byte >> phase),
            (None, lambda byte, phase: (byte << (8 - phase)) & 255),
        )
        for mode, expression in pages:
            if mode:
                shifts.append(mode)
            for phase in range(1, 8):
                page = [expression(byte, phase) for byte in range(256)]
                for i in range(0, len(page), 32):
                    shifts.append('    .db ' + ','.join(map(str, page[i:i+32])))
        shifts.append('.endif')
        if paired_columns:
            for label, page in (('identity_column', range(256)), ('empty_column', bytes(256))):
                shifts.append(label + ':')
                for i in range(0, 256, 32):
                    shifts.append('    .db ' + ','.join(map(str, page[i:i+32])))
        SHIFT_INC.write_text('\n'.join(shifts) + '\n')
    if not walk_rooms and (not guard_drill or gate_tiles):
        (BUILD / 'gate.bin').write_bytes(gate_frames(DRILL_GATE_LIFT if guard_drill else 3))
    if guard_drill or world:
        (BUILD / 'health.bin').write_bytes(health_markers())
    encoded = b'' if walk_rooms else encode_background(
        tiles, tile_origin, tile_width, dungeon_row=guard_drill)
    if not walk_rooms:
        (BUILD / 'background.bin').write_bytes(encoded)
    room_art_bytes = sum(len(bg) + len(mask) for bg, mask in room_backgrounds.values()) if walk_rooms else len(encoded)
    if world:
        room_art_bytes = sum(len(a.background) + len(a.coverage) for a in world[1].values())
    return (len(kid), art_bytes, room_art_bytes,
            scratch, strike_start, parry_start, predecessors, step_poses if guard_drill else {},
            loaded_bytes)


def _dos_room_pixels(room, tile_origin, floor_row, *, foreground=False):
    suffix = '-foreground' if foreground else ''
    path = DOS_ROOMS_PATH / f'{room}{suffix}.png'
    with Image.open(path) as image:
        if image.size != DOS_ROOM_SIZE:
            raise SystemExit(f'{path}: expected {DOS_ROOM_SIZE}, got {image.size}')
        if foreground:
            gray = image.convert('L')
            pixels = gray.tobytes()
            if not set(pixels) <= {0, 255}:
                raise SystemExit(f'{path}: foreground must be black and white')
            raster = gray.point([0] * 255 + [1])
        else:
            colors = iter(image.convert('RGB').tobytes())
            try:
                pixels = bytes(DOS_PALETTE[color] for color in zip(colors, colors, colors, strict=True))
            except KeyError as error:
                raise SystemExit(f'{path}: unsupported room color {error.args[0]}') from None
            raster = Image.frombytes('L', image.size, pixels)
    screen = Image.new('L', (256, 256))
    top = DOS_ROOM_TOP + (1 - floor_row) * 63
    screen.paste(raster, (tile_origin, top))
    return screen.tobytes()


def _dos_room_planes(pixels, planes):
    # Vector VRAM stores one page per byte column, bottom row first.
    return bytes(sum(((pixels[y * 256 + column + bit] >> plane) & 1) << (7 - bit)
                     for bit in range(8))
                 for plane in range(planes) for column in range(0, 256, 8)
                 for y in range(255, -1, -1))


def _dos_room_assets(room, tile_origin, floor_row):
    # Tone 1/2/3 reaches palette entries 8/4/12; actors use the other two planes.
    background = pack_room(_dos_room_planes(_dos_room_pixels(room, tile_origin, floor_row), 2))
    mask = _dos_room_planes(_dos_room_pixels(room, tile_origin, floor_row, foreground=True), 1)
    coverage = bytearray()
    for column in range(32):
        first = column * 256 + 255 - COVERAGE_BOTTOM_Y
        rows = mask[first:first + 128]
        runs = bytearray()
        start = 0
        for value, group in itertools.groupby(rows):
            length = sum(1 for _ in group)
            if value:
                runs.extend((start, length, value))
            start += length
        coverage.append(len(runs) // 3)
        coverage.extend(runs)
    return background, bytes(coverage) if len(coverage) > 32 else b''


def _world_selector_maps(level, patches):
    gate_items = [(room.number, gate) for room in level.rooms.values() for gate in room.gates]
    gates = {(room, gate.block): i for i, (room, gate) in enumerate(gate_items, 1)}
    loose_tiles = [(room.number, tile.block) for room in level.rooms.values() for tile in room.loose]
    loose = {tile: i for i, tile in enumerate(loose_tiles)}
    plates = {key: i for i, key in enumerate(sorted(k for k, p in patches.items() if p[1] == 7))}
    spikes = {key: i for i, key in enumerate(sorted(k for k, p in patches.items() if p[1] == 6))}
    return gates, loose, plates, spikes


def _world_patch_selector(key, patch, level, gates, loose, plates, spikes):
    kind = patch[1]
    if kind == 1:
        owner = key if key in gates else (level.rooms[key[0]].left, key[1] + 9)
        return gates[owner]
    owner = key[1:] if len(key) == 3 else key
    return {2: lambda: 254, 3: lambda: 255, 4: lambda: 128 + loose[owner],
            6: lambda: 96 + spikes[key],
            7: lambda: 32 + plates[key]}[kind]()


def _patch_layer_frames(patch, masks=None):
    """Decode a patch into per-frame tone and opacity grids in VRAM row order."""
    kind, byte_col, top, width, height, frames = world_data.decode_patch(patch)
    if top is not None:
        frame_iter = ((top, height, planes) for planes in frames)
    else:
        frame_iter = ((frame_top, frame_height, planes)
                      for frame_top, frame_height, planes in frames)
    layers = []
    for index, (dest_top, frame_height, planes) in enumerate(frame_iter):
        tones = [bytearray(width * 8) for _ in range(frame_height)]
        for col in range(width):
            for row in range(frame_height):
                p0, p1 = planes[0][col][row], planes[1][col][row]
                for bit in range(8):
                    tones[row][col * 8 + bit] = (
                        ((p0 >> (7 - bit)) & 1) | (((p1 >> (7 - bit)) & 1) << 1))
        if masks is not None and index < len(masks):
            alpha = [bytearray(row) for row in masks[index]]
        elif kind == 1:
            alpha = []
            for row in range(frame_height):
                line = bytearray(width * 8)
                for col in range(width):
                    value = planes[2][col][row]
                    for bit in range(8):
                        if (value >> (7 - bit)) & 1:
                            line[col * 8 + bit] = 1
                alpha.append(line)
        else:
            alpha = [bytearray(b'\1') * (width * 8) for _ in range(frame_height)]
        layers.append((dest_top, frame_height, tones, alpha))
    return byte_col, width, layers


def _combine_overlap_frames(lower_bc, lower_width, lower, upper_bc, upper_width, upper):
    """Composite an upper patch frame over a lower full frame in their overlap."""
    lower_top, lower_height, lower_tones, _ = lower
    upper_top, upper_height, upper_tones, upper_alpha = upper
    left = max(lower_bc, upper_bc)
    right = min(lower_bc + lower_width, upper_bc + upper_width)
    dest_top = max(lower_top, upper_top)
    bottom = min(lower_top + lower_height, upper_top + upper_height)
    if left >= right or dest_top >= bottom:
        return None
    width = right - left
    height = bottom - dest_top
    lower_x = (left - lower_bc) * 8
    upper_x = (left - upper_bc) * 8
    rows = []
    for row in range(height):
        global_row = dest_top + row
        lower_row = lower_tones[global_row - lower_top]
        upper_row = upper_tones[global_row - upper_top]
        alpha_row = upper_alpha[global_row - upper_top]
        out = bytearray(width * 8)
        for x in range(width * 8):
            out[x] = (upper_row[upper_x + x] if alpha_row[upper_x + x]
                      else lower_row[lower_x + x])
        rows.append(bytes(out))
    return dest_top, height, rows


def _encode_overlap_patch(byte_col, width, frames):
    """Encode a version-2 patch from per-frame (dest_top, height, tone rows)."""
    out = bytearray((2, 0, byte_col, 0, width, 0, len(frames)))
    for dest_top, height, rows in frames:
        if not (0 <= dest_top and dest_top + height <= 256):
            raise SystemExit('Overlap correction leaves VRAM')
        out.extend((dest_top, height))
        for plane in (0, 1):
            for col in range(width):
                values = []
                for row in range(height):
                    value = 0
                    source = rows[row]
                    for bit in range(8):
                        if (source[col * 8 + bit] >> plane) & 1:
                            value |= 1 << (7 - bit)
                    values.append(value)
                for value, group in itertools.groupby(values):
                    count = sum(1 for _ in group)
                    while count:
                        part = min(count, 255)
                        out.extend((part, value))
                        count -= part
    return bytes(out)


def _prepare_world_overlaps(level, assets, patches):
    """Generate correction trailers and assets for overlapping patch rectangles.

    Patch assets keep their original frame streams; overlapping patches gain
    an appended trailer pointing at precomposed intersection strips, one per
    object frame pair.  The trailer and pixels are derived from the decoded
    patch rectangles, masks and actual layer frames.
    """
    gates, loose, plates, spikes = _world_selector_maps(level, patches)
    decoded = {}
    for key, patch in patches.items():
        room = key[0]
        masks = assets[room].masks.get(key) if room in assets else None
        decoded[key] = _patch_layer_frames(patch, masks)
    order = {key: index for index, key in enumerate(sorted(patches))}
    by_room = {}
    for key in patches:
        by_room.setdefault(key[0], []).append(key)
    neighbor = {}
    for keys in by_room.values():
        for i, k1 in enumerate(keys):
            bc1, w1, frames1 = decoded[k1]
            for k2 in keys[i + 1:]:
                bc2, w2, frames2 = decoded[k2]
                if max(bc1, bc2) >= min(bc1 + w1, bc2 + w2):
                    continue
                overlaps_rows = any(
                    max(t1, t2) < min(t1 + h1, t2 + h2)
                    for t1, h1, _, _ in frames1 for t2, h2, _, _ in frames2)
                if not overlaps_rows:
                    continue
                if k1 in neighbor or k2 in neighbor:
                    raise SystemExit(
                        f'Patch {k1 if k1 in neighbor else k2} overlaps more than one neighbour')
                neighbor[k1], neighbor[k2] = k2, k1

    decorated = dict(patches)
    descriptors = []
    for pkey in sorted(neighbor):
        qkey = neighbor[pkey]
        p_bc, p_width, p_frames = decoded[pkey]
        q_bc, q_width, q_frames = decoded[qkey]
        left = max(p_bc, q_bc)
        right = min(p_bc + p_width, q_bc + q_width)
        if left >= right:
            continue
        width = right - left
        p_lower = order[pkey] < order[qkey]

        def combined(pf, qf):
            fp, fq = p_frames[pf], q_frames[qf]
            result = (_combine_overlap_frames(p_bc, p_width, fp, q_bc, q_width, fq)
                      if p_lower else
                      _combine_overlap_frames(q_bc, q_width, fq, p_bc, p_width, fp))
            # Keep neighbour indices stable. Empty v2 frames have no runs.
            return result if result is not None else (0, 0, ())

        original = patches[pkey]
        descriptor_index = len(descriptors)
        # Descriptor offsets are even; bit 0 retains the frame format.
        marker = 0x80 | (descriptor_index * 2) | (original[0] & 1)
        if marker > 0xff:
            raise SystemExit('Too many overlap descriptors')
        trailer_length = 1 + 2 * len(p_frames)
        blob = bytearray((marker,)) + original[1:] + bytes(trailer_length)
        offsets = []
        for pf in range(len(p_frames)):
            offsets.append(len(blob))
            frames = [combined(pf, qf) for qf in range(len(q_frames))]
            blob.extend(_encode_overlap_patch(left, width, frames))
        if any(offset > 0xffff for offset in offsets):
            raise SystemExit('Overlap correction asset exceeds a 16-bit offset')
        selector = _world_patch_selector(qkey, patches[qkey], level, gates, loose, plates, spikes)
        trailer = bytes((selector,)) + b''.join(offset.to_bytes(2, 'little') for offset in offsets)
        original_length = len(original)
        blob[original_length:original_length + trailer_length] = trailer
        decorated[pkey] = bytes(blob)
        descriptors.append((pkey, original_length))
    return decorated, descriptors


def _room_cylinder(number):
    cylinder = ROOM_CYLINDER + number - 1
    if number not in WORLD_ROOMS or (cylinder + 1) * CYLINDER_BYTES > DISK_BYTES:
        raise SystemExit(f'Room {number} outside the disk reservation')
    return cylinder


def room_layout(number, art_bytes, overlay_bytes):
    """Return the loader record for one cylinder, rounding each transfer separately."""
    if not 0 < art_bytes <= WORLD_STAGE_BYTES:
        raise SystemExit(f'Room {number} invalid staging size: {art_bytes}')
    if not 0 <= overlay_bytes <= WORLD_OVERLAY_BYTES:
        raise SystemExit(f'Room {number} invalid overlay size: {overlay_bytes}')
    sectors = (art_bytes + SECTOR_BYTES - 1) // SECTOR_BYTES
    extra = (overlay_bytes + SECTOR_BYTES - 1) // SECTOR_BYTES
    if (sectors + extra) * SECTOR_BYTES > CYLINDER_BYTES:
        raise SystemExit(f'Room {number} exceeds its cylinder')
    return sectors, _room_cylinder(number), extra


def _flask_tables(level):
    flasks = [p for room in level.rooms.values() for p in room.pickups if p.kind == world_data.FLASK]
    with Image.open(ART / 'dungeon' / 'flask.png') as sprite:
        if sprite.mode != 'P' or sprite.width != 8 or sprite.height > world_data.LANDING_Y:
            raise ValueError('flask.png must be an eight-pixel-wide indexed sprite')
        rows = sprite.tobytes()
        if max(rows) > 3:
            raise ValueError('flask.png may use palette indices 0 through 3')
        flask_planes = bytes(
            sum((rows[y * 8 + x] >> plane & 1) << (7 - x) for x in range(8))
            for y in range(sprite.height - 1, -1, -1) for plane in range(2))
    flask_locations = [
        (0xc0 + (world_data.ROOM_X + world_data.TILE_WIDTH * p.col + 16) // 8) * 256
        + 255 - (world_data.ROOM_TOP + world_data.ROW_HEIGHT * p.row + world_data.LANDING_Y)
        for p in flasks
    ]
    return flasks, flask_locations, flask_planes


def _world_metadata(level, assets, patches, overlaps, overlays, disk, ends):
    def place(blob):
        bank = max((i for i, end in enumerate(ends) if end + len(blob) <= 0x8000),
                   key=ends.__getitem__, default=None)
        if bank is None:
            return None
        start = bank * 0x8000 + ends[bank]
        base = 0x8000 + ends[bank]
        disk[start:start + len(blob)] = blob
        ends[bank] += len(blob)
        return 0xe0 + bank, base

    def room_label(number):
        return f'walk_room_{number}' if number else '0'

    def db(values):
        return '    .db ' + ','.join(map(str, values))

    # SUBS.S STARTKID: the entry scene presses room 5's closing plate.
    slammed = {(e.target_room, e.target_block) for e in level.events
               if (e.source_room, e.source_block) == (5, 2) and e.action < 0}
    gate_items = [(room.number, gate) for room in level.rooms.values() for gate in room.gates]
    gates, loose, plates, spikes = _world_selector_maps(level, patches)
    flasks, flask_locations, flask_planes = _flask_tables(level)
    sword = level.sword
    rooms = {number: [] for number in level.rooms}
    for key, patch in sorted(patches.items()):
        selector = _world_patch_selector(key, patch, level, gates, loose, plates, spikes)
        rooms[key[0]].append((selector, patch))
    shown = max(map(len, rooms.values()))
    object_bytes = (48 + 3 * len(gates) + len(loose) + 2 * len(plates) + len(flasks)
                    + 2 * len(spikes) + shown)
    if object_bytes > WORLD_OBJECT_BYTES:
        raise SystemExit(f'World object state needs {object_bytes} bytes; only {WORLD_OBJECT_BYTES} reserved')
    # Zero-terminated wall centres per story. Empty stories share offset zero.
    sight_rows = []
    sight_walls = [0]
    sight_offsets = {(): 0}
    for number in range(1, 25):
        room = level.rooms[number]
        for row in range(3):
            walls = tuple(world_data.ROOM_X + world_data.TILE_WIDTH * col + world_data.TILE_WIDTH // 2
                          for col in range(10) if room.kind(row * 10 + col) == 20)
            if walls not in sight_offsets:
                sight_offsets[walls] = len(sight_walls)
                sight_walls.extend(walls)
                sight_walls.append(0)
            sight_rows.append(sight_offsets[walls])
    if max(sight_rows) > 255:
        raise ValueError('Wall sight offsets exceed one byte')
    result = [
        f'world_object_bytes = {WORLD_OBJECT_BYTES}',
        f'world_row_stride = {world_data.ROW_HEIGHT}',
        f'world_floor_contact_x = {world_data.FLOOR_CONTACT_X}',
        # A standing pose's foot line is six video rows above strip row zero.
        f'world_band_base_row0 = {255 - (world_data.ROOM_TOP + world_data.LANDING_Y + 6)}',
        f'world_start_row = {level.start.row}',
        f'world_start_direction = {4 if level.start.direction > 0 else 1}',
        f'world_sword_room = {sword.room}',
        f'world_sword_row = {sword.row}',
        f'world_sword_x = {world_data.ROOM_X + world_data.TILE_WIDTH * sword.col + world_data.TILE_WIDTH // 2}',
        f'world_gate_count = {len(gates)}',
        f'world_loose_count = {len(loose)}',
        f'world_plate_count = {len(plates)}',
        f'world_spike_count = {len(spikes)}',
        f'world_flask_count = {len(flasks)}',
        f'world_patch_count = {shown}',
        'world_sight_rows:', db(sight_rows),
        'world_sight_walls:', db(sight_walls),
        'world_gate_tiles:', *(db(key) for key in gates), db((0,)),
        'world_loose_tiles:', *(db(key) for key in loose), db((0,)),
        # B counts down from world_loose_count during the animation tick.
        'world_loose_limits:', db(0x20 + patches[key][6] - world_data.LOOSE_FALL_FRAME
                                  for key in reversed(loose)),
        'world_flask_tiles:', *(db((p.room, p.block)) for p in flasks), db((0,)),
        'world_flask_locations:',
        *(f'    .dw {location}' for location in flask_locations),
        f'world_flask_height = {len(flask_planes) // 2}',
        'world_flask_pixels:', db(flask_planes),
        'world_plate_tiles:', *(db(key) for key in plates), db((0,)),
        'world_spike_tiles:', *(db(key) for key in spikes), db((0,)),
        'world_spike_initial:',
        db((level.rooms[room].tiles[block] >> 5) & 1 for room, block in spikes),
        'world_gate_initial:', db(gate.initial_state * 15 // 188 for _, gate in gate_items),
        'world_gate_slam:', db((*sorted(gates[key] for key in slammed), 0)),
        'world_button_links:',
        *(db((e.source_room, e.source_block, gates.get((e.target_room, e.target_block), 0),
              e.action & 255)) for e in level.events),
        db((0,)),
        'world_guard_map:',
    ]
    for room in level.rooms.values():
        guard = room.guard
        if guard:
            result.append(db((room.number,
                              world_data.ROOM_X + world_data.TILE_WIDTH * guard.col + world_data.TILE_WIDTH // 2,
                              guard.row, 4 if guard.direction > 0 else 1, 3)))
    result.append(db((0,)))

    # Only cross-room lookups stay resident.
    tables = bytearray()
    for _, offset in overlaps:
        tables.extend(offset.to_bytes(2, 'little'))

    support_spans = []
    support_index = []
    for number in sorted(level.rooms):
        for row in range(3):
            support_index.append(len(support_spans))
            support_spans.extend(world_data.room_support_spans(level.rooms[number], row))
    support_index.append(len(support_spans))
    if support_index[-1] > 255:
        raise SystemExit('World floor support needs too many two-byte intervals')
    span_offset = len(tables)
    tables.extend(value for span in support_spans for value in span)
    index_offset = len(tables)
    tables.extend(support_index)
    placement = place(tables)
    if placement is None:
        raise SystemExit(f'Room tables need {len(tables)} contiguous EDD bytes')
    window, base = placement
    print(f'EDD room tables: window {window - 0xe0}, {base:04X}h, {len(tables)} bytes')
    result.extend((f'world_tables_edd = {window}',
                   f'world_overlap_table = {base}',
                   f'world_floor_spans = {base + span_offset}',
                   f'world_floor_span_index = {base + index_offset}'))

    # MVI A, LXI H, CALL and INX D per object, then one RET per room.
    # Link with the resident code so calls resolve without a relocation pass.
    for number, entries in rooms.items():
        length = 9 * len(entries) + 1 if entries else 0
        overlays[number] = length, b''.join(blob for _, blob in entries)
    slot = max(length + len(blob) for length, blob in overlays.values())
    slot += -slot % SECTOR_BYTES
    placement = place(bytes(slot))
    if placement is None:
        raise SystemExit(f'Room overlay needs {slot} contiguous EDD bytes')
    bank, base = placement
    result.extend((f'world_overlay_bank = {bank}', f'world_overlay = {base}'))
    print(f'EDD room overlay: window {bank - 0xe0}, {base:04X}h, {slot} bytes')
    code = []

    for number, room in level.rooms.items():
        bg, mask = assets[number].background, assets[number].coverage
        size = len(bg) + len(mask)
        length, blob = overlays[number]
        layout = room_layout(number, size, length + len(blob))
        address = base + length
        for selector, patch in rooms[number]:
            code.extend((f'    mvi a,{selector}', f'    lxi h,{address}',
                         '    call world_draw_patch_entry', '    inx d'))
            address += len(patch)
        if length:
            code.append('    ret')
        exit_tile = next((door for door in room.exits if door.kind == 16), None)
        exit_x = 8 + 24 * (exit_tile.col + 1) - 4 if exit_tile else 0
        if exit_tile:
            result.append(f'world_exit_row = {exit_tile.row}')
        result.extend((
            f'{room_label(number)}:',
            f'    .dw level1_tiles + {(number - 1) * 30},{room_label(room.left)},{room_label(room.right)}',
            db(layout), f'    .dw {len(bg)},{len(mask)}',
            db((exit_x,)), f'    .dw {room_label(room.up)},{room_label(room.down)}', db((number,)),
        ))
    (BUILD / 'room_code.inc').write_text('\n'.join(code) + '\n    .dw program_end\n')
    return result


def _write_resource(disk, entry, name, start, data):
    """Index the loader's contiguous sectors as CP/M 2.2 extents (DSM 379)."""
    block_size = 2048
    extent_size = 8 * block_size
    block, offset = divmod(start - DIRECTORY_START, block_size)
    if offset or start < DIRECTORY_START + DIRECTORY_BYTES:
        raise SystemExit(f'Invalid CP/M placement for {name}')
    for extent, pos in enumerate(range(0, len(data), extent_size)):
        if entry >= DIRECTORY_START + DIRECTORY_BYTES:
            raise SystemExit('CP/M directory full')
        size = min(len(data) - pos, extent_size)
        record = bytearray(32)
        record[1:12] = name.encode('ascii')
        record[12] = extent
        record[15] = (size + 127) // 128
        for i in range((size + block_size - 1) // block_size):
            record[16 + 2*i:18 + 2*i] = block.to_bytes(2, 'little')
            block += 1
        disk[entry:entry + 32] = record
        entry += 32
    disk[start:start + len(data)] = data
    return entry


def write_boot_disk(output, rom, assets, rooms=()):
    """Write the single game executable, its EDD preload and optional rooms."""

    with TemporaryDirectory(prefix='prince-boot-') as tmp:
        bootstrap = Path(tmp) / 'boot.bin'

        def assemble(stage_bytes):
            subprocess.run(['v6asm', '-D', f'STAGE_BYTES={stage_bytes}',
                            '-o', str(bootstrap), 'boot.asm'],
                           cwd=SRC, check=True)
            return bootstrap.read_bytes()

        stage = assemble(0)
        if not 0 < len(stage) <= 0x100 - 0x48:
            raise SystemExit('The resident disk reader overlaps the game entry')
        stub = assemble(len(stage))
        if len(stub) > 128:
            raise SystemExit('The bootstrap entry overlaps the disk reader')

    disk = bytearray(DISK_BYTES)
    # Vector system descriptor: default 0100h entry, one boot sector,
    # 1 KiB sectors, two sides, 80 cylinders. Payload starts at byte 128.
    descriptor = bytes.fromhex('00000000010000010101030105005000'
                               '2800040f007b017f00c00020000800e1')
    disk[:len(descriptor)] = descriptor
    disk[128:128 + len(stub)] = stub
    disk[256:256 + len(stage)] = stage
    if len(rom) > OVERLAY_CYLINDERS * CYLINDER_BYTES:
        raise SystemExit('Game executable overlaps its EDD assets')
    start = CYLINDER_BYTES
    asset_start = ASSET_CYLINDER * CYLINDER_BYTES
    if asset_start + len(assets) > ROOM_CYLINDER * CYLINDER_BYTES:
        raise SystemExit('EDD preload overlaps the room graphics')
    disk[start:start + len(rom)] = rom
    disk[DIRECTORY_START:DIRECTORY_START + DIRECTORY_BYTES] = b'\xe5' * DIRECTORY_BYTES
    entry = _write_resource(disk, DIRECTORY_START, 'PRELOAD EDD', asset_start, assets)
    occupied = set()
    for number, blob in rooms:
        cylinder = _room_cylinder(number)
        if cylinder in occupied:
            raise SystemExit(f'Duplicate room cylinder {cylinder}')
        if not 0 < len(blob) <= CYLINDER_BYTES:
            raise SystemExit(f'Room {number} invalid cylinder payload: {len(blob)}')
        occupied.add(cylinder)
        start = cylinder * CYLINDER_BYTES
        entry = _write_resource(disk, entry, f'ROOM{number:02}  DAT', start, blob)
    output.write_bytes(disk)


def _verify_cpm(disk, preload, rooms):
    expected = {'preload.edd': preload}
    expected.update((f'room{number:02}.dat', blob) for number, blob in rooms)
    with TemporaryDirectory(prefix='prince-cpm-') as tmp:
        subprocess.run(['cpmcp', '-f', 'vector06c', str(disk), '0:*.*', tmp],
                       cwd=ROOT, check=True)
        names = {path.name for path in Path(tmp).iterdir()}
        if names != expected.keys():
            raise SystemExit(f'CP/M directory mismatch: {sorted(names ^ expected.keys())}')
        for name, blob in expected.items():
            records = (len(blob) + 127) // 128
            if (Path(tmp) / name).read_bytes() != blob.ljust(records * 128, b'\0'):
                raise SystemExit(f'CP/M export differs from build: {name}')
    print(f'CP/M: verified {len(expected)} exported resources')


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, epilog='Without arguments, build the playable prince.fdd.')
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument('--profile-copy-layout', action='store_true',
                         help='check copy kernel placement in the default playable build')
    profile.add_argument('--profile', action='store_true', help='measure every transition with v6emul')
    profile.add_argument('--profile-strike-matrix', action='store_true',
                         help='measure strike continuation at all 64 pairs of X phases')
    profile.add_argument('--profile-step-matrix', action='store_true',
                         help='measure both combat steps at all 64 pairs of X phases')
    profile.add_argument('--profile-gate-step', action='store_true',
                         help='measure the final advance transition across all 32 gate phases at the selected X')
    renderer = parser.add_mutually_exclusive_group()
    renderer.add_argument('--shift-tables', action='store_true',
                          help='use 14 lookup pages without EDD (default: phase cache in EDD)')
    renderer.add_argument('--rotate-tables', action='store_true',
                          help='use seven shared rotation pages instead of 14 shift pages')
    renderer.add_argument('--paired-columns', action='store_true',
                          help='combine adjacent source columns before writing each destination byte')
    parser.add_argument('--dx', type=int, choices=range(-8, 9), metavar='PIXELS', default=0,
                        help='translate both actors by -8 to 8 pixels at runtime')
    parser.add_argument('--guard-dx', type=int, choices=range(-8, 9), metavar='PIXELS',
                        help='translate the guard independently (defaults to --dx)')
    parser.add_argument('--dy', type=int, choices=range(-2, 3), default=0,
                        help='translate both actors by this many scanlines at runtime')
    parser.add_argument('--shadow', action='store_true',
                        help='replace the guard with a shadow drawn from the existing EDD prince frames')
    parser.add_argument('--combat-entry', action='store_true',
                        help='start at sword draw, then hold stance: Shift attacks, Ctrl parries')
    parser.add_argument('--compact-strike', action='store_true',
                        help='omit stored masks for attacks after the first pose (requires --combat-entry)')
    parser.add_argument('--hybrid-strike', action='store_true',
                        help='generate the prince’s continuation phase into a reusable RAM buffer')
    parser.add_argument('--guard-drill', action='store_true',
                        help='add timed guard attacks, parries and damage (requires --hybrid-strike)')
    parser.add_argument('--walk-probe', action='store_true',
                        help='play the selected LEVEL1 row and its linked rooms without combat')
    parser.add_argument('--room', type=int, choices=WORLD_ROOMS, default=3, metavar='1–24',
                        help='LEVEL1 room for the combat or walking probe (default: 3)')
    parser.add_argument('--floor-row', type=int, choices=range(3), default=1,
                        help='zero-based LEVEL1 row for the combat or walking probe (default: 1)')
    parser.add_argument('--boot-disk', action='store_true',
                        help='build a self-contained boot disk with the EDD cache')
    parser.add_argument('--verify-cpm', action='store_true',
                        help='compare playable disk exports with build inputs using cpmtools')
    if sys.argv[1:] in ([], ['--profile-copy-layout'], ['--verify-cpm']):
        from .level1 import load
        level = load()
        build(parser, parser.parse_args(['--walk-probe', '--boot-disk', *sys.argv[1:]]), level=level)
    else:
        build(parser, parser.parse_args())


def build(parser, args, *, level=None):
    if args.verify_cpm and level is None:
        parser.error('--verify-cpm requires the default build without other options')
    if args.profile_copy_layout and level is None:
        parser.error('--profile-copy-layout requires the default build without other options')
    phase_cache = not (args.shift_tables or args.rotate_tables or args.paired_columns)
    if args.walk_probe and (not phase_cache or args.combat_entry or args.shadow or args.profile):
        parser.error('--walk-probe requires EDD and is separate from combat, shadow and profiling')
    if args.boot_disk and not phase_cache:
        parser.error('--boot-disk requires the EDD phase cache')
    if args.shadow and not phase_cache:
        parser.error('--shadow requires the EDD phase cache')
    if args.combat_entry and not phase_cache:
        parser.error('--combat-entry requires the EDD phase cache')
    if args.compact_strike and not args.combat_entry:
        parser.error('--compact-strike requires --combat-entry')
    if args.hybrid_strike and (not args.combat_entry or args.shadow):
        parser.error('--hybrid-strike requires --combat-entry with a guard, not --shadow')
    if args.guard_drill and not args.hybrid_strike:
        parser.error('--guard-drill requires --hybrid-strike')
    if args.profile_strike_matrix and not args.combat_entry:
        parser.error('--profile-strike-matrix requires --combat-entry')
    if args.profile_step_matrix and not args.guard_drill:
        parser.error('--profile-step-matrix requires --guard-drill')
    if args.profile_gate_step and not args.guard_drill:
        parser.error('--profile-gate-step requires --guard-drill')
    room_row = (args.room - 1) * 30 + args.floor_row * 10
    level1 = LEVEL1_PATH.read_bytes() if args.combat_entry or args.walk_probe else b''
    tiles = ()
    gate_tiles = ()
    tile_origin, tile_width = TILE_ORIGIN, TILE_WIDTH
    walk_x = None
    world = None
    if args.guard_drill or args.walk_probe:
        tiles = tuple(value & 31 for value in level1[room_row:room_row + 10])
        gate_tiles = tuple(i for i, tile in enumerate(tiles) if tile == 4) if args.guard_drill else ()
        if args.walk_probe:
            tile_origin, tile_width = world_data.ROOM_X, world_data.TILE_WIDTH
            if level:
                art = level.room_assets()
                patches = {key: patch for asset in art.values() for key, patch in asset.patches.items()
                           if level.rooms[key[0]].kind(key[1]) != 17}
                patches, overlaps = _prepare_world_overlaps(level, art, patches)
                overlays = {}
                world = level, art, patches, overlaps, overlays
                walk_x = tile_origin + level.start.col * tile_width + tile_width // 2
                # The original start column locates the feet, not the pose anchor.
                walk_x += 8 if level.start.direction > 0 else -6
            else:
                floors = [i for i in range(1, 9) if walk_floor(tiles[i])]
                if not floors:
                    parser.error('--walk-probe needs a walkable interior tile in the selected row')
                walk_x = tile_origin + tile_width * min(floors, key=lambda i: abs(2*i - 9)) + 12
        elif gate_tiles:
            # Fit the complete row and its 24-pixel gate art on screen.
            tile_origin, tile_width = 16, 24
    if args.profile_gate_step and not gate_tiles:
        parser.error('--profile-gate-step needs a visible LEVEL1 gate (for example --room 5 --floor-row 0)')
    compact_strike = args.compact_strike or args.hybrid_strike
    paired_columns = args.paired_columns or args.walk_probe
    frames, art, background, scratch, strike_start, parry_start, predecessors, steps, loaded = generate(
        phase_cache, paired_columns, args.combat_entry, compact_strike, args.hybrid_strike,
        args.guard_drill, level1, tiles, gate_tiles, tile_origin, tile_width, walk_x,
        walking_rooms(level1, args.room, args.floor_row) if args.walk_probe and not world else None,
        level.start.room if level else args.room, args.floor_row, world=world)
    output = ROM_PATH
    position = ['-D', f'SCENE_DX={args.dx & 255}',
                '-D', f'GUARD_DX={(args.dx if args.guard_dx is None else args.guard_dx) & 255}']
    placement = ['-D', f'SCENE_DY={args.dy & 255}', '-D', f'PHASE_CACHE={int(phase_cache)}',
                 '-D', f'ROTATE_TABLES={int(args.rotate_tables)}',
                 '-D', f'PAIRED_COLUMNS={int(paired_columns)}',
                 '-D', f'SHADOW={int(args.shadow)}',
                 '-D', f'COMBAT_ENTRY={int(args.combat_entry)}',
                 '-D', f'COMPACT_STRIKE={int(compact_strike)}',
                 '-D', f'HYBRID_STRIKE={int(args.hybrid_strike)}',
                 '-D', f'GUARD_DRILL={int(args.guard_drill)}', '-D', f'WALK_PROBE={int(args.walk_probe)}']
    assets_cylinder = ASSET_CYLINDER if args.boot_disk else 0
    placement.extend(('-D', f'ASSET_CYLINDER={assets_cylinder}',
                      '-D', f'WORLD={int(bool(world))}'))
    if args.guard_drill or args.walk_probe:
        placement.extend(('-D', f'LEVEL_ROW_OFFSET={room_row}',
                          '-D', f'TILE_ORIGIN={tile_origin}', '-D', f'TILE_WIDTH={tile_width}'))
    placement.extend(('-D', f'SCENE_GATE={int(not args.walk_probe and (not args.guard_drill or bool(gate_tiles)))}',
                      '-D', f'GATE_COUNT={len(gate_tiles)}',
                      '-D', f'GATE_LIFT={DRILL_GATE_LIFT}'))
    if not gate_tiles:
        placement.extend(('-D', 'GATE_COLUMN=13'))
    else:
        with SCENE_INC.open('a') as scene:
            for index, tile in enumerate(gate_tiles):
                suffix = '' if index == 0 else str(index + 1)
                column = (tile_origin + tile_width * tile) // 8
                offset = room_row + tile
                # Apple II's 0..188 lift maps to the probe's 16 artwork frames.
                initial = min(15, level1[720 + offset] * 15 // 188)
                for key, value in (('COLUMN', column), ('TILE_OFFSET', offset), ('INITIAL', initial)):
                    placement.extend(('-D', f'GATE{suffix}_{key}={value}'))
                scene.write(f'\ngate{suffix}_plate_ranges:\n')
                for start, end, action in gate_plates(level1, room_row, tile, tile_origin, tile_width):
                    scene.write(f'    .db {start},{end},{action}\n')
                scene.write('    .db 0,0,0 ; end of plate ranges\n')
    assembler = ['v6asm', '-l', '-I', str(BUILD), '-D', 'PROFILE=0', *placement, *position]
    subprocess.run([*assembler, '-o', str(output), 'prototype.asm'], cwd=SRC, check=True)
    size = output.stat().st_size
    rooms = []
    if world:
        linked = output.read_bytes()
        size = int.from_bytes(linked[-2:], 'little') - 0x100
        offset = size
        for number, (length, blob) in overlays.items():
            asset = world[1][number]
            art_blob = asset.background + asset.coverage
            code = linked[offset:offset + length]
            offset += length
            sectors, cylinder, extra = room_layout(number, len(art_blob), len(code) + len(blob))
            print(f'FDD C{cylinder}: art {len(art_blob)}/{sectors * SECTOR_BYTES}, '
                  f'overlay {len(code) + len(blob)}/{extra * SECTOR_BYTES} bytes')
            rooms.append((number, art_blob.ljust(sectors * SECTOR_BYTES, b'\0') + code + blob))
        if offset != len(linked) - 2:
            raise SystemExit('Room overlay instruction sizes disagree with the assembler')
        output.write_bytes(linked[:size])
    reserved = (WORLD_BACKGROUND_BYTES + 256 + WORLD_OBJECT_BYTES if world else
                WALK_BACKGROUND_BYTES + 256 if args.walk_probe else
                1280 if args.hybrid_strike else 256)
    limit = scratch - reserved - 0x100
    if size > limit:
        raise SystemExit(f'ROM overlaps the renderer workspace: {size} bytes')
    print(f'{frames} poses; {art} bytes of sprite data; {background} bytes of background; '
          f'ROM {size} bytes; workspace {0x8000 - scratch} bytes at {scratch - 256:04X}h')
    if args.boot_disk:
        disk = PRINCE_FDD if world else BUILD / (
            'prince-walk.fdd' if args.walk_probe else 'prince-combat.fdd')
        with PHASES_FDD.open('rb') as assets:
            preload = assets.read(loaded)
        write_boot_disk(disk, output.read_bytes(), preload, rooms)
        if args.verify_cpm:
            _verify_cpm(disk, preload, rooms)
        print(f'Boot disk: {disk.name} ({disk.stat().st_size} bytes)')
    else:
        disk = PHASES_FDD
    media = ['-fdd', str(disk)] if phase_cache else []
    if args.profile_copy_layout:
        from .profile_copy import measure_layout
        measure_layout(assembler, size, limit)
    if args.profile:
        from .profile_scene import measure
        measure(ROOT, frames, placement + position, media, strike_start, parry_start, predecessors)
    if args.profile_strike_matrix:
        from .profile_scene import measure_strike_matrix
        measure_strike_matrix(ROOT, frames, placement, media, strike_start, parry_start)
    if args.profile_step_matrix:
        from .profile_scene import measure_step_matrix
        measure_step_matrix(ROOT, frames, placement, media, strike_start - 1, (
            ('advance', steps['advance'][0], steps['retreat'][0], steps['advance'][1]),
            ('retreat', steps['retreat'][0], steps['guard_advance'][0], steps['retreat'][1]),
        ))
    if args.profile_gate_step:
        from .profile_scene import measure_gate_step
        measure_gate_step(ROOT, frames, placement + position, media, steps['retreat'][0] - 1)


if __name__ == '__main__':
    main()
