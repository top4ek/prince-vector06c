# M0-AUD07 — One EDD, eight window candidates (#42)

**Decision:** keep the [AUD06](M0-AUD06-edd.md) layout. The extra four
windows retain independent data through stack operations, not four more
ordinary 8000–FFFF mappings. Credit **0 additional bytes** until the remaining
[MEM-05](../specifications/memory.md#mem-05--full-256-kib-edd-verification-before-use)
checks cover cost, execution and interrupts. No physical hardware was tested.

Each row pairs the two halves of one 64 KiB page. Values are hexadecimal.
The tags below are the first words; each successive probe adds 1010.

| Page | Ordinary SHLD/LHLD: window, port 10 value, tag | Stack PUSH/POP: window, port 10 value, tag | Reverse / shuffled readback |
|---|---|---|---|
| 0 | E0 E0 A050 | E4 10 A454 | exact / exact |
| 1 | E1 E1 A151 | E5 14 A555 | exact / exact |
| 2 | E2 E2 A252 | E6 18 A656 | exact / exact |
| 3 | E3 E3 A353 | E7 1C A757 | exact / exact |

E4–E7 are logical names for offsets 0000–7FFF, **not** port values.
All eight signatures coexist after the final write. No alias was observed
in any of the 28 unordered pairs, including the four same-page pairs.
The CPU returned all 80 expected words across two passes. Global reads
independently locate each word and check that every other EDD byte stayed
unchanged. This samples boundaries and interior, not every address line.

## Reproduction

Base `caee431`, [AUD01 tools and boot ROM](M0-AUD01-integration-baseline.md),
v6emul `1.1.0.r0.g5db448a`, stock timing, one EDD (port 10h only).
Run from the checkout root. After disk boot the probe replaces low RAM on
an isolated instance. It disables interrupts and never calls or returns
while using SP for data. Do not resume the game in this instance.

```sh
mkdir -p build
cp prince.fdd build/windows.fdd
sha256sum build/windows.fdd  # AUD01: 8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d
xvfb-run -a python - <<'PY'
from pathlib import Path
from subprocess import run
from tools.replay import launch_session

asm = ['.org 0', 'di']
expected = bytearray()
changes = {}
orders = [range(8), range(7, -1, -1), (2, 7, 0, 5, 3, 4, 1, 6)]
for sweep, order in enumerate(orders):
    for i in order:
        page = i % 4
        stack = i >= 4
        mode = 0x10 + 4*page if stack else 0xe0 + page
        asm.extend([f'mvi a,{mode}', 'out 16'])
        for k, offset in enumerate((0, 0x1ffe, 0x4000, 0x6000, 0x7ffe)):
            addr = offset if stack else offset + 0x8000
            tag = 0xa050 + i*0x101 + k*0x1010
            word = tag.to_bytes(2, 'little')
            if stack:
                asm.append(f'lxi sp,{addr if sweep else addr+2}')
            if not sweep:
                asm.extend([f'lxi h,{tag}', 'push h' if stack else f'shld {addr}'])
                changes[page*65536 + addr] = word
            else:
                asm.extend(['pop h' if stack else f'lhld {addr}',
                            f'shld {0x4000 + len(expected)}'])
                expected.extend(word)
asm.extend(['xra a', 'out 16', 'hlt'])
Path('build/windows.asm').write_text('\n'.join(asm) + '\n')
run(['v6asm', '-c', 'i8080', '-o', 'build/windows.rom', 'build/windows.asm'], check=True)
code = Path('build/windows.rom').read_bytes()
assert len(code) < 0x4000
with launch_session(boot_rom='/usr/share/v6emul/boot/boots.bin', disk=Path('build/windows.fdd')) as s:
    s.stop()
    s.run_frames(140)
    s.restart()
    s.run_frames(400)
    assert s.mapping() == (0, 0)
    def device():
        return bytearray().join(s.read(n*32768, 32768) for n in range(2, 10))
    target = device()
    for pos, word in changes.items():
        target[pos:pos+2] = word
    s.request(42, addr=0, data=list(code))
    s.restart()
    s.run_frames(2)
    assert s.mapping() == (0, 0)
    assert s.read(0x4000, len(expected)) == expected
    assert device() == target
    print('80 words matched; all 262144 EDD bytes accounted for')
PY
```
