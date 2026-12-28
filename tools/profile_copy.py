"""Run xvfb-run -a python -m tools.profile_copy after tools.check_copy_heights.

One command plus terminator, no IRQ, EDD, beam wait or scene preparation.
Cycles include CALL and return; subtract an otherwise identical empty harness.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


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
    rom.write_bytes(code.ljust(512, b'\0') + command.ljust(256, b'\0') + pattern)
    log = subprocess.check_output(['v6emul', '-rom', rom, '-speed', 'max', '--halt-exit',
                                   '--dump-cpu', '--dump-memory', '-run-frames', '2'],
                                  text=True, timeout=10, cwd=folder)
    stop = re.search(r'PC=010A SP=7000 CC=(\d+)', log)
    if not stop or (groups and 'H=03 L=06' not in log):
        raise RuntimeError(f'{rom.name}: unexpected return: {log[:250]}')
    page = bytes.fromhex(' '.join(re.findall(r'^80[0-9A-F]0: (.*)$', log, re.M)))
    expected = bytes(64) + pattern[:4 * groups] + bytes(192 - 4 * groups)
    if page != expected:
        raise RuntimeError(f'{rom.name}: incorrect destination: {page.hex()}')
    return int(stop[1])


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


if __name__ == '__main__':
    main()
