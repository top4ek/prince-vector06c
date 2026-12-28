"""Run xvfb-run -a python -m tools.profile_plane_order after tools.check_plane_order.

Isolated OR writes; add --masked for foreground visibility, not frame timing.
BC = visible rows : clipped rows (0 or 1), DE = first visible pair,
HL = first visible scratch row in plane zero. All registers disposable.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from .art_source import actor_pixels
from .check_plane_order import strips
from .profile_copy import assemble


# Scratch page: planes at +0/+64, visibility at +128, guard at +192.
# After parity setup C is free. Preserve the current plane while fetching
# one visibility byte for both writes, even on odd alternating rows.
LOAD_MASK = '''    mov c,l
    mov a,l
    ani 3fh
    ori 80h
    mov l,a
    mov a,m
    mov l,c
    mov c,a
'''
WRITE = '''    ldax d
{mask}    ora m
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


# C = visible AND (plane0 OR plane1). Only index zero is transparent.
COVERAGE = '''    xchg
    mov a,m
    inx h
    ora m
    dcx h
    xchg
    ana c
    mov c,a
'''
REPLACE = '''    ldax d
    xra m
    ana c
    xra m
    mov m,a
    inx d
'''


def kernel(alternating, masked, *, opaque=False):
    start, finish = (PARITY, '') if alternating else ('', SWAP)
    write = WRITE.format(mask='    ana c\n' if masked else '')
    load = LOAD_MASK if masked else ''
    if opaque:
        if not masked:
            raise ValueError('opaque replacement requires visibility')
        load += COVERAGE
        write = REPLACE
    return start + 'row:\n' + load + write + SWAP + write + finish + '''    inr l
    dcr b
    jnz row
    ret
'''


def measure(folder, case, masked):
    direction, shift, skip = case
    pixels = actor_pixels('5', 1, 64 + shift, 80, direction)
    fixed, alternating = (max(strips(pixels, mode), key=lambda cmd: len(cmd[2]))
                          for mode in (False, True))
    column, bottom, data = fixed
    rows = len(data) // 2 - skip
    if alternating[:2] != fixed[:2] or len(alternating[2]) != len(data) or not 1 <= rows <= 64 - skip:
        raise ValueError(f'{case}: incompatible strips')
    seed = bytearray((i * 37 + shift) % 256 for i in range(256))
    if masked:
        seed[128:192] = bytes((0, 255, 0x55, 0xaa)) * 16
    expected = bytearray(seed)
    for (x, y), color in pixels.items():
        row = bottom - y
        bit = 128 >> (x % 8)
        if x // 8 == column and row >= skip and (not masked or seed[128 + row] & bit):
            for plane in range(2):
                if color & (1 << plane):
                    expected[64 * plane + row] |= bit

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
        code = assemble(folder, rom.stem, harness + kernel(mode, masked))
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--masked', action='store_true', help='apply a shared per-row visibility mask')
    masked = parser.parse_args().masked
    with TemporaryDirectory(prefix='vector-planes-') as tmp:
        folder = Path(tmp)
        print('Kernel bytes (fixed, alternating):',
              *(len(assemble(folder, str(mode), '.org 0100h\n' + kernel(mode, masked)))
                for mode in range(2)))
        print('direction,shift,skip,rows,fixed_total_cc,alternating_total_cc,delta_cc')
        with ThreadPoolExecutor(max_workers=4) as pool:
            cases = product((-1, 1), range(8), range(2))
            for result in pool.map(lambda case: measure(folder, case, masked), cases):
                print(*result, sep=',')


if __name__ == '__main__':
    main()
