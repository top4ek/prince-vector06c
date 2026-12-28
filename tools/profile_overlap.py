"""Run xvfb-run -a python -m tools.profile_overlap. Isolated OR vs opaque priority.

The caller restores both scratch planes before redrawing survivors. Totals include
restore and snapshot loops. A correct OR result need not match opaque priority.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from .art_source import actor_pixels
from .check_plane_order import strips
from .profile_copy import assemble
from .profile_plane_order import kernel

# Shared scratch at 0500h, immutable underlay at 0400h, snapshots at 0600h–0A00h.
HARNESS = '''.org 0100h
    di
    lxi sp,7000h
    call replay
    hlt
copy:
    mov a,m
    stax d
    inr l
    inr e
    dcr b
    jnz copy
    ret
replay:
'''


def measure(folder, case):
    direction, shift, skip = case
    anchor = 64 + shift
    actors = (actor_pixels('4.GD', 1, anchor - direction * 24, 80, -direction),
              actor_pixels('5', 1, anchor, 80, direction))
    common = actors[0].keys() & actors[1].keys()
    column = Counter(x // 8 for x, y in sorted(common)).most_common(1)[0][0]
    art = [{p: c for p, c in actor.items() if p[0] // 8 == column} for actor in actors]
    bottom = max(y for actor in art for x, y in actor)
    if any(not 0 <= bottom - y < 64 for actor in art for x, y in actor):
        raise ValueError(f'{case}: strip exceeds scratch')
    seed = bytes((0x10, 0x02, 0x04, 0x80)) * 32 + bytes((255, 0xaa, 0x55, 0xff)) * 16 + bytes([0xcd]) * 64
    visible = [{(bottom - y, 128 >> (x % 8)): c for (x, y), c in actor.items()
                if bottom - y >= skip and seed[128 + bottom - y] & (128 >> (x % 8))}
               for actor in art]
    if visible[0].keys().isdisjoint(visible[1]):
        raise ValueError(f'{case}: no visible overlap')
    expected = [bytearray(), bytearray()]
    replay = HARNESS
    payloads = [bytearray(), bytearray()]
    commands = []
    for pixels in art:
        for mode, payload in enumerate(payloads):
            (_, low, data), = strips(pixels, mode)
            offset = bottom - low
            clip = max(0, skip - offset)
            rows = len(data) // 2 - clip
            if not mode:
                commands.append(f'''    lxi b,{256 * rows + clip}
    lxi d,{0x300 + len(payload)}
    lxi h,{0x500 + offset + clip}
    call draw
''')
            payload.extend(data[2 * clip:])
    for index, present in enumerate(((0, 1), (0,), (0, 1), (1,), ())):
        pages = [bytearray(seed), bytearray(seed)]
        replay += '    lxi h,0400h\n    lxi d,0500h\n    mvi b,128\n    call copy\n'
        for actor in present:
            for (row, bit), color in visible[actor].items():
                for plane in range(2):
                    pos = 64 * plane + row
                    if color & (1 << plane):
                        pages[0][pos] |= bit
                        pages[1][pos] |= bit
                    else:
                        pages[1][pos] &= ~bit
            replay += commands[actor]
        for snapshots, page in zip(expected, pages):
            snapshots.extend(page)
        replay += f'    lxi h,0500h\n    lxi d,{0x600 + 256 * index}\n    mvi b,0\n    call copy\n'
    cycles = []
    sizes = []
    for opaque, mode in product(range(2), repeat=2):
        payload = payloads[mode]
        rom = folder / f'{direction}_{shift}_{skip}_{mode}_{opaque}.rom'
        code = assemble(folder, rom.stem, replay + '    ret\ndraw:\n' + kernel(mode, True, opaque=opaque))
        sizes.append(len(code))
        if len(code) > 512 or len(payload) > 256:
            raise ValueError(f'{case}: harness overflow')
        rom.write_bytes(code.ljust(512, b'\0') + payload.ljust(256, b'\0') + seed * 2)
        log = subprocess.check_output(['v6emul', '-rom', rom, '-speed', 'max', '--halt-exit',
                                       '--dump-cpu', '--dump-memory', '-run-frames', '5'],
                                      text=True, timeout=10, cwd=folder)
        stop = re.search(r'PC=0107 SP=7000 CC=(\d+)', log)
        pages = bytes.fromhex(' '.join(re.findall(r'^0[6-9A][0-9A-F]0: (.*)$', log, re.M)))
        if not stop or pages != expected[opaque]:
            raise RuntimeError(f'{rom.name}: bad return or snapshots: {log[:250]} ({len(pages)} bytes)')
        cycles.append(int(stop[1]))
    conflicts = sum((visible[0][p] | visible[1][p]) != visible[1][p]
                    for p in visible[0].keys() & visible[1].keys())
    return (*case, conflicts, *cycles[:2], cycles[1] - cycles[0], *cycles[2:],
            cycles[3] - cycles[2], cycles[2] - cycles[0], cycles[3] - cycles[1],
            sizes[2] - sizes[0], sizes[3] - sizes[1])


def main():
    print('direction,shift,skip,opaque_conflicts,fixed_total_cc,alternating_total_cc,delta_cc,'
          'opaque_fixed_cc,opaque_alternating_cc,opaque_delta_cc,fixed_cost_cc,alternating_cost_cc,'
          'fixed_extra_bytes,alternating_extra_bytes')
    with TemporaryDirectory(prefix='vector-overlap-') as tmp, ThreadPoolExecutor(max_workers=4) as pool:
        cases = product((-1, 1), range(8), range(2))
        for result in pool.map(lambda case: measure(Path(tmp), case), cases):
            print(*result, sep=',')


if __name__ == '__main__':
    main()
