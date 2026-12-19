# M0-AUD08 — EDD access across retrace (#44)

**Decision:** ordinary E0–E3 data access survived the WORLD retrace.
Reject interruptible stack transfers on E4–E7: even a correct return and
an intact read word hid damage to adjacent data on all four pages.
For stack transfers, DI **before** selecting stack mode, make no calls,
restore port 10h and the real SP before restoring the caller's interrupt
policy. Never return through a mapped data stack. Credit no new capacity.
See [AUD07](M0-AUD07-edd-windows.md) for logical names and
[MEM-04](../specifications/memory.md#mem-04--edd-mapping-contract-and-interrupt-safety).

## Observed costs and integrity

Each row applies separately to every selector listed (hex). Cycles are
v6emul cc, identical with DI and with one IRQ between write and read.

| Port 10h | Select MVI/OUT | Write | Read | Restore XRA/OUT | SP setup + restore | Total without IRQ |
|---|---:|---:|---:|---:|---:|---:|
| E0, E1, E2, E3 | 8+12 | SHLD 20 | LHLD 20 | 4+12 | 0 | 76 |
| 10, 14, 18, 1C | 8+12 | PUSH 16 | POP 12 | 4+12 | 12+12 | 88 |

Totals assume known caller mapping 00 and SP 8000, tag already in HL.
Exclude harness setup, clearing HL, logging and interrupt policy (DI/EI
4 each). From PC 0038 through return the installed handler took **488 cc**
(no keys), excluding interrupt acknowledgement. HLT through return took
60,340 / 60,332 cc respectively **including** forced alignment wait;
do not charge that wait as handler work. These are isolated samples, not
a worst-case bound for other input branches or execute-in-place (#48).

All 16 reads matched. All eight IRQs preserved the selected mapping through
return to the instruction after HLT and restored the interrupted SP.
Every trial finished at mapping 00, device 0, SP 8000. Comparing all
262,144 EDD bytes against the expected single-word update:

- DI: no other changes. Ordinary IRQ: no other changes; minimum SP 7FFA.
- Stack IRQ: word 4000 survived but 3FFC–3FFF changed on each page.
  Minimum SP 3FFA: reserve neither the two unchanged bytes nor the four
  changed ones as safe data. Interrupt entry and PSW/BC saves use six
  bytes below the cursor; popping registers does not undo those writes.

## Reproduction

Base `3a00089`, stock v6emul `1.1.0.r0.g5db448a`, one EDD, [baseline
media and tools](M0-AUD01-integration-baseline.md), disk SHA-256
`8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d`.
Emulator only. Run at repository root with assertions enabled. After boot
replace the reset entry and scratch in this disposable session only;
keep the game's vector and handler. Output: optional vector-to-return cc,
window index, IRQ flag, instruction deltas in assembly order, unexpected
byte offsets relative to the tag and count. HLT includes the IRQ.

```sh
mkdir -p build
cp prince.fdd build/irq.fdd
xvfb-run -a python - <<'PY'
from pathlib import Path
from subprocess import run
from tools.replay import launch_session

with launch_session(boot_rom='/usr/share/v6emul/boot/boots.bin', disk=Path('build/irq.fdd')) as s:
    s.stop()
    s.run_frames(140)
    s.restart()
    s.run_frames(400)
    assert s.mapping() == (0, 0)
    assert s.read(0x38, 1) == b'\xc3'
    s.request(42, addr=0, data=[0xf3, 0xc3, 0, 0x60])  # DI; JMP 6000
    def device():
        return bytearray().join(s.read(n*32768, 32768) for n in range(2, 10))
    for i, mode in enumerate((224,225,226,227,16,20,24,28)):
        stack = i >= 4
        addr = 0x4000 if stack else 0xc000
        pos = (i%4)*65536 + addr
        for irq in (False, True):
            tag = 0xa050 + i*257 + irq*16
            asm = ['.org 6000h', 'lxi sp,8000h', f'lxi h,{tag}', f'mvi a,{mode}', 'out 16']
            asm += ['lxi sp,4002h', 'push h'] if stack else ['shld 0c000h']
            asm += ['lxi h,0']
            if irq:
                asm += ['ei', 'hlt']
            asm += ['pop h' if stack else 'lhld 0c000h', 'xra a', 'out 16']
            if stack:
                asm += ['lxi sp,8000h']
            asm += ['di', 'shld 5000h', 'hlt']
            Path('build/irq.asm').write_text('\n'.join(asm)+'\n')
            run(['v6asm','-c','i8080','-o','build/irq.rom','build/irq.asm'], check=True, stdout=-1, stderr=-1)
            code = Path('build/irq.rom').read_bytes()
            s.request(42, addr=0x6000, data=list(code))
            before = device()
            s.restart()
            def step():
                s.request(7)
                return s.request(11)
            r = step()
            r = step()
            assert r['pc'] == 0x6000, r
            costs = []
            for op in asm[1:-1]:
                start = r['cc']
                if op == 'hlt':
                    resume = r['pc']+1
                    s.run_frames(1)
                    r = s.request(11)
                    entered = False
                    lowest = 65536
                    for _ in range(100):
                        lowest = min(lowest, r['sp'])
                        assert s.mapping() == (mode, 0)
                        if r['pc'] == 0x38:
                            entered = True
                            vector = r['cc']
                        if entered and r['pc'] == resume:
                            break
                        r = step()
                    else:
                        raise AssertionError((resume,r))
                    assert lowest == (0x3ffa if stack else 0x7ffa)
                    print('irq',r['cc']-vector,end=' ')
                    assert r['sp'] == (0x4000 if stack else 0x8000)
                else:
                    r = step()
                if op == f'mvi a,{mode}':
                    assert s.mapping() == (0,0)
                if op == 'lxi h,0':
                    assert s.mapping() == (mode,0)
                costs.append(r['cc']-start)
            assert s.mapping() == (0,0) and r['sp'] == 0x8000
            word = tag.to_bytes(2,'little')
            assert s.read(0x5000,2) == word
            before[pos:pos+2] = word
            after = device()
            diff = [n-pos for n,(a,b) in enumerate(zip(before,after)) if a != b]
            assert (bool(diff) and min(diff) >= -6 and max(diff) < 0) if stack and irq else not diff
            print(i,irq,costs,diff[:10],len(diff),flush=True)
PY
```
