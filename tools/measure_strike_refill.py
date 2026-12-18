#!/usr/bin/env python3
"""Measure specialized 8080 phase generation from two-plane EDD strips.

First build --combat-entry --compact-strike. The packed disk supplies both
phase-zero inputs and independent, pixel-built reference outputs.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from .paths import BUILD


OUTPUT = 0x4000


def db(data):
    return '    .db ' + ','.join(map(str, data))


def _columns(disk, slot, actor):
    bank, page = slot
    window = (bank - 0xe0) * 0x8000 - 0x8000
    pos = window + (page << 8) + actor * 2
    pos = window + int.from_bytes(disk[pos:pos + 2], 'little')
    columns = {}
    while disk[pos]:
        count, col, row, lo, hi = disk[pos:pos + 5]
        assert count & 128, 'build with --combat-entry --compact-strike first'
        size = 2 * (count & 127)
        start = window + lo + 256 * hi
        columns[col] = ((row + 128) % 256 - 128, disk[start:start + size])
        pos += 5
    return columns


def _program(disk, slots, pose, phases):
    source = bytearray()
    expected = bytearray()
    work = []
    for i, phase in enumerate(phases):
        if phase is None:
            continue
        actor = 2 * pose + i
        base = _columns(disk, slots[0], actor)
        target = _columns(disk, slots[phase], actor)
        addresses = {}
        for col, (start, data) in base.items():
            addresses[col] = (start, start + len(data) // 2, 0x8000 + len(source))
            source.extend(data)
        for col, (start, data) in target.items():
            end = start + len(data) // 2
            inputs = (addresses.get(col), addresses.get((col - 1) & 255) if phase else None)
            edges = sorted({start, end} | {edge for span in inputs if span
                                          for edge in span[:2] if start < edge < end})
            for first, last in zip(edges, edges[1:]):
                dst = OUTPUT + len(expected) + 2 * (first - start)
                active = [(f'{kind}_{phase} / 256', addr + 2 * (first - a))
                          for kind, span in zip(('main', 'spill'), inputs)
                          if span for a, b, addr in (span,) if a <= first < b]
                for j, (page, src) in enumerate(active or [('main_0 / 256', 'zero_edd')]):
                    work.extend((f'    lxi h,{src}', f'    lxi d,{dst}', f'    mvi b,{page}',
                                 f'    mvi a,{(dst + 2 * (last - first)) & 255}',
                                 f'    sta end_{j} + 1', f'    call pass_{j}'))
            expected.extend(data)
    code = [f'''.org 100h
    di
    lxi sp,8000h
    mvi a,0e0h
    out 10h
    lxi h,source
    lxi d,8000h
    lxi b,source_end - source
preload:
    mov a,m
    stax d
    inx h
    inx d
    dcx b
    mov a,b
    ora c
    jnz preload
.if STOP_BEFORE
    hlt
.endif''', *work, '''    xra a
    out 10h
    hlt''']
    for merge in range(2):
        code.extend((f'pass_{merge}:', *(['    mov c,m', '    ldax b', '    inx h',
                     *(['    xchg', '    ora m', '    xchg'] if merge else []),
                     '    stax d', '    inx d'] * 2), '    mov a,e', f'end_{merge}:',
                     '    cpi 0', f'    jnz pass_{merge}', '    ret'))
    for phase in sorted({p for p in phases if p is not None} | {0}):
        code.extend(('    .align 256', f'main_{phase}:', db(n >> phase for n in range(256))))
        if phase:
            code.extend((f'spill_{phase}:', db((n << (8 - phase)) & 255 for n in range(256))))
    code.extend(('source:', *(db(source[i:i + 32]) for i in range(0, len(source), 32)),
                 f'zero_edd = {0x8000 + len(source)}', db(bytes(128)), 'source_end:'))
    return '\n'.join(code) + '\n', bytes(expected)


def _run(directory, case, program, expected):
    asm = directory / f'{case[0]}-{case[1]}.asm'
    rom = asm.with_suffix('.rom')
    asm.write_text(program)
    cycles = []
    for stop in (1, 0):
        subprocess.run(['v6asm', '-q', '-D', f'STOP_BEFORE={stop}', '-o', str(rom), str(asm)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        output = subprocess.check_output(['v6emul', '-rom', str(rom), '-speed', 'max',
                                          '--halt-exit', '--dump-cpu',
                                          *([] if stop else ['--dump-memory'])], text=True, timeout=10)
        cycles.append(int(re.search(r'CC=(\d+)', output)[1]))
    ram = {int(addr, 16): bytes.fromhex(row) for addr, row in
           re.findall(r'^([0-9A-F]{4}): ((?:[0-9A-F]{2} ?){16})$', output, re.M)}
    actual = b''.join(ram[addr] for addr in range(OUTPUT, OUTPUT + len(expected), 16))
    if actual[:len(expected)] != expected:
        raise ValueError(f'Bad output for pose {case[0]}, X delta {case[1]}')
    return cycles[1] - cycles[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', nargs='?', default=BUILD, type=Path)
    parser.add_argument('--prince-only', action='store_true',
                        help='measure only the prince; the guard already has the desired phase')
    args = parser.parse_args()
    disk = (args.build / 'phases.fdd').read_bytes()
    scene = (args.build / 'scene.inc').read_text()
    slots = [tuple(map(int, pair)) for pair in re.findall(
        r'^    \.db (\d+),(\d+)$', scene.split('phase_slots:\n')[1], re.M)]
    start = int(re.search(r'^strike_pose = pose_(\d+)$', scene, re.M)[1])
    end = int(re.search(r'^strike_end = pose_(\d+)$', scene, re.M)[1])
    poses = re.findall(r'^pose_(\d+):\n(.*?)(?=^pose_\d+:|^scene_end:)', scene, re.M | re.S)
    jobs = []
    for index, records in poses[start + 1:end]:
        # The first actor may have an alternative .db under SHADOW; use the last two.
        guard, prince = map(int, re.findall(r'^    \.db (\d+),161$', records, re.M)[-2:])
        for delta in range(8):
            phases = ((guard - 2 + delta) & 7, (prince + 3 + delta) & 7)
            jobs.append(((int(index), delta), (None, phases[1]) if args.prince_only else phases))
    with TemporaryDirectory(prefix='vector-refill-') as tmp, ThreadPoolExecutor(max_workers=8) as pool:
        measurements = pool.map(lambda job: _run(Path(tmp), job[0],
                                                 *_program(disk, slots, job[0][0], job[1])), jobs)
        print('pose,x_delta,guard_phase,prince_phase,refill_cycles')
        for ((pose, delta), phases), cycles in zip(jobs, measurements, strict=True):
            print(pose, delta, *('' if phase is None else phase for phase in phases), cycles, sep=',')


if __name__ == '__main__':
    main()
