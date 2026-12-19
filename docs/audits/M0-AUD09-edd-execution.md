# M0-AUD09 — Execute in place or copy to RAM (#48)

**Decision:** for a one-shot cold leaf with a stable ordinary mapping, prefer
execution in place. Copy only if the routine needs another mapping or can
reuse a resident copy enough to amortize the transfer. Do not execute from
stack-only windows or count additional capacity under [MEM-05](../specifications/memory.md#mem-05--full-256-kib-edd-verification-before-use).

## Measured cost

Stock v6emul `1.1.0.r0.g5db448a`, v6asm `2026.12.06-4f1f333`, one EDD,
base `b21a924`, [AUD01 boot media](M0-AUD01-integration-baseline.md),
disk SHA-256 `8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d`.
Each row held separately for every listed window. Output columns: logical
index, copy flag, four cycle counts below, resident wrapper bytes.

| Source and path | Entry cc | Body cc | Exit cc | Total cc | Wrapper B | RAM copy B | EDD B |
|---|---:|---:|---:|---:|---:|---:|---:|
| E0–E3 direct | 44 | 28 | 28 | 100 | 10 | 0 | 6 |
| E0–E3 LHLD/SHLD | 180 | 28 | 12 | 220 | 28 | 6 | 6 |
| E4–E7 POP/SHLD | 180 | 28 | 12 | 220 | 28 | 6 | 6 |

Entry includes select (20) and CALL (24). Copies also pay for three
word transfers (120 ordinary, or 96 plus 24 for SP changes) and restore
(16) before CALL. Exit includes RET (12) and, only for direct execution,
restore (16) from resident RAM. The six-byte leaf loads a distinct tag,
increments twice and returns. All 12 calls returned to the next instruction
with the expected result (1236–123D hex by index), unchanged source,
SP 8000 and mapping 00/device 0. Each uses two stack bytes at 7FFE–7FFF.
On all four stack selectors the conflicting opcode at 4000 executed the
RAM jump, not the EDD load: stack selection does not redirect fetch there.

For this leaf alone, reusing a valid copy would cost 156 + 64 per call
(156 once, then 64 each), versus 100 per independently mapped call;
copy wins on call five. This is arithmetic, not a measured cache policy.
The unrolled wrapper and destination at 5000 must coexist with the source;
5000 overlaps the live WORLD mask and is **not** proposed free space.
DI throughout, known initial SP and mapping, no nested calls or remapping;
see [AUD08](M0-AUD08-edd-irq.md) for interrupt hazards. Excludes harness,
seeding, logging and disk I/O. No hardware, gameplay or frame-time claim.

## Reproduction

Run from the checkout root with assertions enabled. Use a disposable session;
the probe overwrites RAM and EDD after boot. Never resume play on it.

```sh
mkdir -p build
cp prince.fdd build/cost.fdd
xvfb-run -a python - <<'PY'
from pathlib import Path
from subprocess import run
from tools.replay import launch_session

def assemble(ops):
    Path('build/cost.asm').write_text('\n'.join(['.org 6000h', *ops, '']))
    run(['v6asm','-c','i8080','-o','build/cost.rom','build/cost.asm'], check=True, stdout=-1)
    return Path('build/cost.rom').read_bytes()

with launch_session(boot_rom='/usr/share/v6emul/boot/boots.bin', disk=Path('build/cost.fdd')) as s:
    s.stop()
    s.run_frames(140)
    s.restart()
    s.run_frames(400)
    assert s.mapping() == (0,0)
    s.request(42, addr=0, data=[0xf3,0xc3,0,0x60])  # DI; JMP 6000
    def step():
        s.request(7)
        return s.request(11)
    restore = ['xra a','out 16']
    for i, mode in enumerate((224,225,226,227,16,20,24,28)):
        stack = i >= 4
        src = 0x4000 if stack else 0xc000
        global_src = (1+i%4)*65536 + src
        tag = 0x1234+i
        body = assemble([f'lxi h,{tag}','inx h','inx h','ret'])
        assert len(body) == 6
        select = [f'mvi a,{mode}','out 16']
        seed = ['lxi sp,8000h', *select]
        if stack:
            seed += ['lxi sp,4006h']
        for j in (4,2,0):
            word = int.from_bytes(body[j:j+2],'little')
            seed += [f'lxi h,{word}', 'push h' if stack else f'shld {src+j}']
        seed += [*restore,'lxi sp,8000h','lxi h,0']
        if stack:
            # Same address, different first opcode: RAM JMP 6000 vs EDD LXI H.
            s.request(42, addr=src, data=[0xc3,0,0x60])
            fetch = seed + select + ['jmp 4000h']
            s.request(42, addr=0x6000, data=list(assemble(fetch)))
            s.restart()
            for _ in range(2+len(fetch)):
                r = step()
            assert r['pc'] == src and s.mapping() == (mode,0)
            assert s.read(global_src,6) == body and step()['pc'] == 0x6000
            s.request(42, addr=0x6000, data=list(assemble(restore)))
            step(); step()
            assert s.mapping() == (0,0)
        for copy in ([True] if stack else [False,True]):
            target = 0x5000 if copy else src
            entry = select.copy()
            if copy:
                if stack:
                    entry += ['lxi sp,4000h']
                for j in (0,2,4):
                    entry += ['pop h' if stack else f'lhld {src+j}', f'shld {target+j}']
                entry += restore
                if stack:
                    entry += ['lxi sp,8000h']
            entry += [f'call {target}']
            leave = [] if copy else restore
            code = assemble(seed + entry + leave + ['shld 5100h','hlt'])
            s.request(42, addr=0x5000, data=[0]*6)
            s.request(42, addr=0x5100, data=[0,0])
            s.request(42, addr=0x6000, data=list(code))
            s.restart()
            for _ in range(2+len(seed)):
                r = step()
            start, pc = r['cc'], r['pc']
            assert s.mapping() == (0,0) and s.read(global_src,6) == body
            for _ in entry:
                ret = r['pc']+3
                r = step()
            assert r['pc'] == target and r['sp'] == 0x7ffe
            assert s.mapping() == (0 if copy else mode,0)
            if copy:
                assert s.read(target,6) == body
            entered = r['cc']
            step(); step(); r = step()
            end = r['cc']
            assert step()['pc'] == ret
            for _ in leave:
                step()
            r = s.request(11)
            assert r['sp'] == 0x8000 and s.mapping() == (0,0)
            step()
            assert s.read(0x5100,2) == (tag+2).to_bytes(2,'little')
            assert s.read(global_src,6) == body
            print(i,copy,entered-start,end-entered,r['cc']-end,r['cc']-start,r['pc']-pc)
PY
```
