"""Run xvfb-run -a python -m tools.profile_plane_order after tools.check_plane_order.

Isolated OR writes, not masked composition or a playable-frame measurement.
BC = visible rows : clipped rows (0 or 1), DE = first visible pair,
HL = first visible scratch row in plane zero. All registers disposable.
"""
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from .art_source import actor_pixels
from .check_plane_order import strips
from .profile_copy import assemble


WRITE = '''    ldax d
    ora m
    mov m,a
    inx d
'''
SWAP = '''    mov a,l
    xri 40h
    mov l,a
'''
# The next alternating pair starts on the plane we just wrote. Bit 6
# selects the other plane; a clipped first pair reverses the initial order.
PARITY = '''    mov a,c
    rrc
    rrc
    ora l
    mov l,a
'''


def kernel(alternating):
    start, finish = (PARITY, '') if alternating else ('', SWAP)
    return start + 'row:\n' + WRITE + SWAP + WRITE + finish + '''    inr l
    dcr b
    jnz row
    ret
'''


def measure(folder, case):
    direction, shift, skip = case
    pixels = actor_pixels('5', 1, 64 + shift, 80, direction)
    fixed, alternating = (max(strips(pixels, mode), key=lambda cmd: len(cmd[2]))
                          for mode in (False, True))
    column, bottom, data = fixed
    rows = len(data) // 2 - skip
    if alternating[:2] != fixed[:2] or len(alternating[2]) != len(data) or not 1 <= rows <= 64 - skip:
        raise ValueError(f'{case}: incompatible strips')
    seed = bytes((i * 37 + shift) % 256 for i in range(256))
    expected = bytearray(seed)
    for (x, y), color in pixels.items():
        row = bottom - y
        if x // 8 == column and row >= skip:
            for plane in range(2):
                if color & (1 << plane):
                    expected[64 * plane + row] |= 128 >> (x % 8)

    name = f'{direction}_{shift}_{skip}'
    harness = f'''.org 0100h
    di
    lxi sp,7000h
    lxi b,{256 * rows + skip}
    lxi d,{0x400 + 2 * skip}
    lxi h,{0x500 + skip}
    call draw
    hlt
draw:
'''
    cycles = []
    for mode, payload in enumerate((data, alternating[2])):
        rom = folder / f'{name}_{mode}.rom'
        code = assemble(folder, rom.stem, harness + kernel(mode))
        rom.write_bytes(code.ljust(768, b'\0') + payload.ljust(256, b'\0') + seed)
        log = subprocess.check_output(['v6emul', '-rom', rom, '-speed', 'max', '--halt-exit',
                                       '--dump-cpu', '--dump-memory', '-run-frames', '2'],
                                      text=True, timeout=10, cwd=folder)
        stop = re.search(r'PC=0110 SP=7000 CC=(\d+)', log)
        page = bytes.fromhex(' '.join(re.findall(r'^05[0-9A-F]0: (.*)$', log, re.M)))
        if not stop or page != expected:
            raise RuntimeError(f'{rom.name}: bad return or scratch: {log[:250]} {page.hex()}')
        cycles.append(int(stop[1]))
    return (*case, rows, *cycles, cycles[1] - cycles[0])


def main():
    with TemporaryDirectory(prefix='vector-planes-') as tmp:
        folder = Path(tmp)
        print('Kernel bytes (fixed, alternating):',
              *(len(assemble(folder, str(mode), '.org 0100h\n' + kernel(mode))) for mode in range(2)))
        print('direction,shift,skip,rows,fixed_total_cc,alternating_total_cc,delta_cc')
        with ThreadPoolExecutor(max_workers=4) as pool:
            for result in pool.map(lambda case: measure(folder, case), product((-1, 1), range(8), range(2))):
                print(*result, sep=',')


if __name__ == '__main__':
    main()
