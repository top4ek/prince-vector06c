"""Bounded, stock-disk world profiles. All timestamps are emulator cycles."""
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

from tests.room_entry import restart_at
from . import replay

FRAME = 59904
GUARD = 208 * 192


def observer(symbols):
    # The script runs at instruction boundaries. Retain a small sequenced ring
    # across IPC reads: several stage changes can occur in a single retrace.
    names = ('start_pose render_start render_end pace_store prepare_pose prepare_end '
             'pace_wait frame show_walk_room world_stage_room fdd_read draw_background '
             'world_load_mask clear_workspace world_room_drawn reveal_walk_room')
    points = {symbols.address(name): name for name in names.split()}
    points[0x38] = 'irq_vector'
    points[symbols.address('reveal_walk_room') - 1] = 'room_drawn'
    points[symbols.address('palette_ready') - 1] = 'palette_ret'
    points[symbols.address('compare_de') - 1] = 'irq_ret'
    table = ','.join(f'[{pc}]="{name}"' for pc, name in points.items())
    return 'points = points or {' + table + '}\n' + '''
local pc = GetPC()
local name = points[pc]
if returning then name = returning; returning = nil end
if name == 'irq_vector' then name = 'irq_entry' end
if name then
  if name == 'irq_ret' then returning = 'irq_end' end
  if name == 'palette_ret' then returning = 'palette_end' end
  seq = (seq or 0) + 1
  DrawText(1 + seq % 32, string.format('%d %d %s %d', seq, GetCC(), name, GetB()), 0, 0)
end
'''


def transitions(events):
    rows, pauses = [], []
    row = pause = irq = sleep = None
    for cc, name, b, frame in events:
        if name == 'show_walk_room':
            row = None  # a load interrupts normal cadence
            pause = {'start': cc, 'frame': frame}
        if pause is not None:
            if name in ('world_stage_room', 'draw_background', 'world_load_mask',
                        'clear_workspace', 'world_room_drawn', 'room_drawn', 'reveal_walk_room'):
                pause.setdefault(name, cc)
            if name == 'palette_end' and 'reveal_walk_room' in pause:
                cuts = [pause[k] for k in ('start', 'world_stage_room', 'draw_background',
                        'world_load_mask', 'clear_workspace', 'world_room_drawn', 'room_drawn',
                        'reveal_walk_room')] + [cc]
                stages = dict(zip(('blackout_setup', 'fdd', 'background_rle', 'coverage_mask',
                                   'workspace', 'patch_objects', 'first_pose', 'palette_reveal'),
                                  (y - x for x, y in zip(cuts, cuts[1:]))))
                if min(stages.values()) < 0 or sum(stages.values()) != cc - cuts[0]:
                    raise replay.ReplayError('invalid room stage order')
                pauses.append(dict(start_frame=pause['frame'], end_frame=frame,
                                   total=cc - cuts[0], stages=stages, boundaries=cuts))
                pause = None
            continue
        if name == 'start_pose':
            if row and 'schedule' in row:
                total = cc - row['start']
                elapsed = frame - row['frame']
                active = total - row['halt'] - GUARD
                row.update(total=total, retraces=elapsed, missed=int(elapsed > row['schedule']),
                           loop=active - row['irq'] - row['prepare'] - row['commit'],
                           margin=row['schedule'] * FRAME - GUARD - active)
                rows.append(row)
            row = dict(start=cc, frame=frame, prepare=0, irq=0, halt=0)
            sleep = irq = None
        elif row is not None:
            if name == 'render_start':
                row['beam'] = GUARD
                render = cc
                render_irq = row['irq']
            elif name == 'render_end':
                row['commit'] = cc - render - (row['irq'] - render_irq)
            elif name == 'pace_store':
                row['schedule'] = b
            elif name == 'prepare_pose':
                prep = cc - row['irq']
            elif name == 'prepare_end':
                row['prepare'] += cc - row['irq'] - prep
            elif name in ('pace_wait', 'frame'):
                sleep = cc
            elif name == 'irq_entry':
                if sleep is not None:
                    row['halt'] += cc - sleep
                    sleep = None
                irq = cc
            elif name == 'irq_end' and irq is not None:
                row['irq'] += cc - irq
    if pause is not None or not rows:
        raise replay.ReplayError('incomplete timing trace')
    return rows, pauses


def capture(session, symbols, edges, count, control):
    request = session.request
    events, changes, blank, samples = [], [], [], []
    seq = 0
    previous = None
    latency = None
    states = []
    for frame in range(count + 1):
        if frame:
            request(8)
        regs = request(11)
        raster = request(19)['frameNum']
        samples.append([regs['cc'], raster, regs['pc']])
        if frame and (raster != samples[0][1] + frame or
                      abs(regs['cc'] - samples[0][0] - frame * FRAME) > 32):
            raise replay.ReplayError('unexpected retrace or counter discontinuity')
        pending = []
        for item in request(110).get('overlays', []):
            n, cc, name, b = item['text'].split()
            if int(n) > seq:
                pending.append((int(n), int(cc), name, int(b)))
        for n, cc, name, b in sorted(pending):
            if n != seq + 1 or not samples[-2][0] - 32 <= cc <= regs['cc']:
                raise replay.ReplayError('lost or mistimed instruction event')
            events.append((cc, name, b, frame))
            seq = n
        _, _, pixels = session.frame()
        digest = hashlib.sha256(pixels).digest()
        if latency is None and frame < len(control) and digest != control[frame]:
            if not frame:
                raise replay.ReplayError('control and input runs start on different frames')
            latency = frame
        states.append([session.read(symbols.address(key), 1)[0]
                       for key in ('world_state', 'world_life', 'world_foot_x')])
        if pixels.count(pixels[:4]) == len(pixels) // 4:
            blank.append(frame)
        if frame and digest != previous:
            changes.append(frame)
        previous = digest
        for at, key, action in edges:
            if frame == at:
                request(47, scancode=key, action=action)
    rows, pauses = transitions(events)
    if latency is None:
        raise replay.ReplayError('no visible response in control window')
    intervals = [(a, b - a) for a, b in zip(changes, changes[1:])
                 if not any(a <= p['end_frame'] and b >= p['start_frame'] for p in pauses)]
    for row in rows:
        row['held'] = not any(row['frame'] < f <= row['frame'] + row['retraces'] for f in changes)
    return dict(inputs=edges, samples=samples, changes=changes, blank=blank,
                fdd_reads=[frame for _, name, _, frame in events if name == 'fdd_read'],
                intervals=intervals, worst=max(intervals, key=lambda x: x[1], default=None),
                input_latency=latency, states=states, missed=sum(r['missed'] for r in rows),
                worst_prepare=max(r['prepare'] for r in rows), worst_commit=max(r['commit'] for r in rows),
                minimum_margin=min(r['margin'] for r in rows), transitions=rows, pauses=pauses)


def boot(disk):
    return replay.launch_session(boot_rom=replay.DEFAULT_BOOT_ROM, disk=disk,
                                 frame_mode='borderless')


def start(session, symbols, text, room, row, x):
    session.stop()
    session.run_frames(140)
    session.restart()
    session.run_frames(400)
    if room != 1:
        restart_at(session.request, session.run_frames, text,
                   symbols.address(f'walk_room_{room}'), row, x, 4)


SCENARIOS = {'cold_start_right': (1, 0, 0, 160),
             'seam': (21, 0, 235, 180),
             'guard': (3, 1, 174, 160)}


def profile(image, listing, scenarios):
    text = listing.read_text()
    symbols = replay.Listing(text)
    report = {'disk_sha256': replay._sha256_file(Path(image)),
              'boot_sha256': replay._sha256_file(Path(replay.DEFAULT_BOOT_ROM)),
              'emulator': replay._emulator_version(replay.DEFAULT_EMULATOR)}
    with tempfile.TemporaryDirectory() as temp:
        disk = Path(temp) / 'prince.fdd'
        shutil.copyfile(image, disk)
        script = Path(temp) / 'world.lua'
        script.write_text(observer(symbols))
        for name in scenarios:
            room, row, x, count = SCENARIOS[name]
            args = (symbols, text, room, row, x)
            control = []
            with boot(disk) as session:
                start(session, *args)
                for _ in range(24):
                    control.append(hashlib.sha256(session.frame()[2]).digest())
                    session.request(8)
            with boot(disk) as session:
                start(session, *args)
                session.request(51, data=True)
                session.request(84, name='world', path=str(script), active=True)
                edges = [(0, 39, 1), (count, 39, 0)]
                if room == 21:
                    edges = [(0, 39, 1), (5, 38, 1), (9, 38, 0), (25, 39, 0)]
                elif room == 3:
                    edges = [(0, 39, 1), (12, 39, 0), (75, 162, 1), (75, 40, 1),
                             (79, 40, 0), (79, 162, 0)]
                report[name] = capture(session, symbols, edges, count, control)
                report[name]['start'] = dict(room=room, row=row, x=x, frames=count)
                if room != 1 and not report[name]['pauses']:
                    raise replay.ReplayError(f'{name}: expected a room load')
                if room == 21 and session.read(symbols.address('walk_room'), 2) != symbols.address('walk_room_5').to_bytes(2, 'little'):
                    raise replay.ReplayError('did not reach room 5')
    return report


def main():
    report = profile(replay.DEFAULT_DISK, replay.DEFAULT_LISTING, SCENARIOS)
    print(json.dumps(report, sort_keys=True))


if __name__ == '__main__':
    main()
