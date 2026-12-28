"""Run xvfb-run -a python -m tools.profile_copy after tools.check_copy_heights.

Single commands and two-plane chains; no IRQ, EDD, beam wait or scene preparation.
Cycles include CALL and return; subtract an otherwise identical empty harness.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from .art_source import actor_pixels
from .check_copy_heights import EMPTY, span
from .check_plane_order import strips
from .paths import SRC


HARNESS = '''.org 0100h
    di
    lxi sp,7000h
    lxi h,0300h
    call copy_pose
    hlt
'''


def kernels():
    source = (Path(__file__).resolve().parents[1] / 'src/prototype.asm').read_text()
    start = source.index('\ncopy_pose:')
    end = source.index('\n', source.index('    jmp copy_pose', start))
    baseline = source[start:end]
    head, loop = baseline.split('copy_group:')
    group, tail = loop.split('    dcr b\n    jnz copy_group')
    # Subtract five groups at a time. On borrow, A is -4..-1 for 1..4
    # remaining groups. Enter a suffix of the same straight-line body.
    dispatch = '''copy_group:
    mov a,b
    sui 5
    mov b,a
    jnc rows20
    mvi b,0
    cpi 252
    jz rows4
    cpi 253
    jz rows8
    cpi 254
    jz rows12
    jmp rows16
'''
    body = ''.join(f'rows{height}:{group}' for height in range(20, 0, -4))
    specialized = head + dispatch + body + '    mov a,b\n    ora a\n    jnz copy_group' + tail
    # After PUSH H, AC holds the source and DE the destination. Patch
    # the restore operand only in this writable, IRQ-disabled probe.
    prefix, _ = head.split('    mov h,a')
    stack = prefix + '''    lxi h,0
    dad sp
    shld restore_sp+1
    mov h,a
    mov l,c
    sphl
    xchg
copy_group:
    pop d
    mov m,e
    inr l
    mov m,d
    inr l
    pop d
    mov m,e
    inr l
    mov m,d
    inr l
    dcr b
    jnz copy_group
restore_sp:
    lxi sp,0''' + tail
    return {'baseline': baseline, 'specialized': specialized, 'stack': stack}


def measure_layout(assembler, baseline_size, limit):
    """Link probes only; the stack kernel is not safe to run with game IRQs."""
    source = (SRC / 'prototype.asm').read_text()
    variants = kernels()
    print(f'Resident ROM limit: {limit} bytes')
    with TemporaryDirectory() as directory:
        for name, kernel in variants.items():
            size = baseline_size
            if name != 'baseline':
                probe = Path(directory) / f'{name}.asm'
                output = probe.with_suffix('.rom')
                probe.write_text(source.replace(variants['baseline'], kernel, 1))
                subprocess.run([*assembler, '-I', str(SRC), '-o', str(output), str(probe)],
                               cwd=SRC, check=True)
                # The world image ends with the resident end address after all overlays.
                size = int.from_bytes(output.read_bytes()[-2:], 'little') - 0x100
            margin = limit - size
            print(f'{name}: {size} bytes, delta {size - baseline_size:+}, '
                  f'margin {margin:+}, {"fits" if margin >= 0 else "reject"}')


def assemble(folder, name, source):
    asm = folder / f'{name}.asm'
    rom = asm.with_suffix('.rom')
    asm.write_text(source + '\n')
    subprocess.run(['v6asm', '-q', '-o', rom, asm], check=True, stdout=subprocess.DEVNULL)
    return rom.read_bytes()


def measure(folder, name, code, groups):
    # Place the command at 0300h, a distinct nonzero ramp at 0400h and
    # zero sentinels on both sides of the target inside the VRAM page.
    rom = folder / f'{name}-{groups}.rom'
    pattern = bytes(range(1, 129))
    command = bytes((groups, 64, 0x80, 0, 4, 0))
    expected = bytes(64) + pattern[:4 * groups] + bytes(192 - 4 * groups)
    return _run(rom, code, command, pattern, 6 if groups else 0, expected)


def _run(rom, code, commands, pattern, cursor, expected, *, vram=None, base=0x300):
    image = (code.ljust(base - 0x100, b'\0') + commands).ljust(0x300, b'\0') + pattern
    if vram is not None:
        image = image.ljust(0x8000 - 0x100, b'\0') + vram
    rom.write_bytes(image)
    log = subprocess.check_output(['v6emul', '-rom', rom, '-speed', 'max', '--halt-exit',
                                   '--dump-cpu', '--dump-memory', '-run-frames', '2'],
                                  text=True, timeout=10, cwd=rom.parent)
    stop = re.search(r'PC=010A SP=7000 CC=(\d+)', log)
    high, low = divmod(base + cursor, 256)
    if not stop or f'H={high:02X} L={low:02X}' not in log:
        raise RuntimeError(f'{rom.name}: unexpected return: {log[:250]}')
    pages = '80' if len(expected) == 256 else '[89A-F][0-9A-F]'
    actual = bytes.fromhex(' '.join(re.findall(rf'^{pages}[0-9A-F]0: (.*)$', log, re.M)))
    if actual != expected:
        mismatch = next((i for i, pair in enumerate(zip(actual, expected))
                         if pair[0] != pair[1]), min(len(actual), len(expected)))
        raise RuntimeError(f'{rom.name}: VRAM mismatch at {0x8000 + mismatch:04X}')
    return int(stop[1])


def _chain(rom, code, planes, base=0x300):
    pattern = bytes(range(1, 256)) * 2
    expected = bytearray(0x8000)
    commands = bytearray()
    # End the tall span at FF, then overwrite part of it after a short
    # span in the next column. Each plane gets distinct source pixels.
    for groups, offset, source in ((32, 0x80, 129), (1, 0x100, 7), (6, 0xE0, 31)):
        for plane in planes:
            dest = plane + offset
            start = source + (64 if plane == 0xE000 else 0)
            commands.append(groups)
            commands.extend(dest.to_bytes(2, 'little'))
            commands.extend((0x400 + start).to_bytes(2, 'little'))
            index = dest - 0x8000
            expected[index:index + groups * 4] = pattern[start:start + groups * 4]
    commands.append(0)
    cursor = len(commands)
    commands.extend((1, 0, 0x80, 0, 4, 0))  # Poison the background if executed.
    return _run(rom, code, commands, pattern, cursor, expected, base=base)


def _departure(folder, variants, codes, planes, overhead):
    # Replay each prefix from the same patterned screen. The oracle paints
    # only the current pose, independently of the caller's erase commands.
    underlay = bytes(range(1, 256)) * 128 + bytes(range(1, 129))
    commands = bytearray()
    pattern = bytearray()
    for phase, spans in (('tall', ((0, 128),)),
                         ('short', ((0, 52), (52, 24), (76, 52))),
                         ('gone', ((52, 24),))):
        expected = bytearray(underlay)
        for plane in planes:
            index = plane + 0x80 - 0x8000
            if phase == 'tall':
                expected[index:index + 128] = bytes(128)
            elif phase == 'short':
                expected[index + 52:index + 76] = bytes([0x55 if plane == 0xC000 else 0xAA]) * 24
            for offset, rows in spans:
                start = index + offset
                commands.append(rows // 4)
                commands.extend((0x8000 + start).to_bytes(2, 'little'))
                commands.extend((0x400 + len(pattern)).to_bytes(2, 'little'))
                pattern.extend(expected[start:start + rows])
        costs = [_run(folder / f'{name}-{phase}.rom', code, commands + b'\0',
                      pattern, len(commands) + 1, expected, vram=underlay) - overhead
                 for name, code in zip(variants, codes)]
        print(f'{phase} {planes[0]:04X} first (cumulative cc):', *costs)


def _art_copy(folder, variants, codes, overhead, underlay, direction, shift, overlap, clipped):
    anchor = 64 + shift
    prince = actor_pixels('5', 1, anchor, 80, direction)
    guard = actor_pixels('4.GD', 1, anchor - direction * 24, 80, -direction) if overlap else {}
    if clipped:
        floor = max(y for x, y in prince.keys() | guard.keys()) - 5
        prince = {p: color for p, color in prince.items() if p[1] < floor}
        guard = {p: color for p, color in guard.items() if p[1] < floor}
    if overlap and guard.keys().isdisjoint(prince):
        raise ValueError('combat poses no longer overlap')

    case = f'{direction}-{shift}-{overlap}-{clipped}'
    costs = {}

    def update(phase, pixels, previous, screen):
        commands, scratch, bounds = _art_commands(pixels, previous, underlay)
        expected = _art_screen(pixels, underlay)
        costs[phase] = [_run(folder / f'{name}-{case}-{phase}.rom', code, commands,
                             scratch, len(commands), expected, vram=screen) - overhead
                        for name, code in zip(variants, codes)]
        # Every kernel matched this full snapshot; restart from it to time
        # the next update separately, without accumulating command chains.
        return bounds, expected

    pair = update('draw', guard | prince, {}, underlay)
    if overlap:
        for actor, pixels in (('prince', prince), ('guard', guard)):
            survivor = update(actor, pixels, *pair)
            update(f'{actor}-gone', {}, *survivor)
    return costs


def _art_screen(pixels, underlay):
    # Independent pixel oracle: screen rows run backwards within a column.
    expected = bytearray(underlay)
    for (x, y), color in pixels.items():
        bit = 128 >> (x % 8)
        for plane in range(2):
            index = 0x4000 + plane * 0x2000 + (x // 8) * 256 + 255 - y
            if color & (1 << plane):
                expected[index] |= bit
            else:
                expected[index] &= ~bit
    return expected


def _art_commands(pixels, previous, underlay):
    commands = bytearray()
    scratch = bytearray()
    columns = {x: (127 - bottom, data) for x, bottom, data in strips(pixels, False)}
    bounds = {x: (first, first + len(data) // 2) for x, (first, data) in columns.items()}
    for column in sorted(previous.keys() | columns.keys()):
        first, data = columns.get(column, (0, b''))
        start, groups = span(previous.get(column, EMPTY), bounds.get(column, EMPTY))
        for plane in range(2):
            dest = 0xC080 + plane * 0x2000 + column * 256 + start
            commands.append(groups)
            commands.extend(dest.to_bytes(2, 'little'))
            commands.extend((0x400 + len(scratch)).to_bytes(2, 'little'))
            index = dest - 0x8000
            scratch.extend(underlay[index:index + groups * 4])
            row = len(scratch) - groups * 4 + first - start
            for lo, hi in zip(data[::2], data[1::2]):
                scratch[row] = (scratch[row] & ~(lo | hi)) | (hi if plane else lo)
                row += 1
    commands.append(0)
    return commands, scratch, bounds


def main():
    with TemporaryDirectory(prefix='vector-copy-') as tmp:
        folder = Path(tmp)
        empty = assemble(folder, 'empty', HARNESS.replace('    call copy_pose', '    nop\n' * 3))
        overhead = measure(folder, 'control', empty, 0)
        # Three NOPs preserve the stop PC but are not part of the harness.
        overhead -= 12
        variants = kernels()
        codes = [assemble(folder, name, HARNESS + kernel) for name, kernel in variants.items()]
        print(f"Kernel bytes ({', '.join(variants)}):", *(len(code) - len(empty) for code in codes))
        print('rows,baseline_cc,specialized_cc,delta_cc,stack_cc,stack_delta_cc')
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs = [pool.submit(measure, folder, name, code, count)
                    for count in range(1, 33) for name, code in enumerate(codes)]
            for count, start in enumerate(range(0, len(jobs), len(codes)), 1):
                before, after, stack = (job.result() - overhead for job in jobs[start:start + len(codes)])
                print(4 * count, before, after, after - before, stack, stack - before, sep=',')
        # Put each byte of the first command, then the six-command
        # chain's terminator, at 02FFh. Keep scratch fixed at 0400h.
        crossings = {}
        for distance in (1, 2, 3, 4, 5, 6 * 5 + 1):
            base = 0x300 - distance
            harness = HARNESS.replace('0300h', f'{base:04x}h')
            crossings[base] = [assemble(folder, f'{name}-{base:x}', harness + kernel)
                               for name, kernel in variants.items()]
        for planes in ((0xC000, 0xE000), (0xE000, 0xC000)):
            costs = [_chain(folder / f'{name}-chain.rom', code, planes) - overhead
                     for name, code in zip(variants, codes)]
            print(f'Chain {planes[0]:04X} first (cc):', *costs)
            for base, relocated in crossings.items():
                measured = [_chain(folder / f'{name}-{base:x}.rom', code, planes, base) - overhead
                            for name, code in zip(variants, relocated)]
                if measured != costs:
                    raise RuntimeError(f'{base:04X}: expected {costs} cc, got {measured}')
            print(f'{len(crossings)} page crossings matched aligned VRAM, return and cycles')
            _departure(folder, variants, codes, planes, overhead)
        underlay = bytes(range(256)) * 128
        with ThreadPoolExecutor(max_workers=4) as pool:
            for overlap in (False, True):
                for clipped in (False, True):
                    jobs = {(direction, shift): pool.submit(
                        _art_copy, folder, variants, codes, overhead, underlay,
                        direction, shift, overlap, clipped)
                        for direction in (-1, 1) for shift in range(8)}
                    results = {case: job.result() for case, job in jobs.items()}
                    for phase in next(iter(results.values())):
                        worst = [max((costs[phase][i], case) for case, costs in results.items())
                                 for i in range(len(codes))]
                        print(f'Art {overlap=} {clipped=} {phase} worst (cc, (direction, shift)):', *worst)


if __name__ == '__main__':
    main()
