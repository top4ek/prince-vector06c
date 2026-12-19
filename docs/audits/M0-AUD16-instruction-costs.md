# M0-AUD16 — Vector instruction costs (#250)

Use the measured **cc per executed path**, not nominal Intel 8080 T-states, to rank local substitutions on v6emul `1.1.0.r0.g5db448a`. For example, `MOV B,C` and `MOV A,M` both cost 8 cc here. Removing a memory read in favour of a register copy alone saves no cycles in this pair. A failed `CNZ` still costs 16 cc. Do not apply a common multiplier or assume that a skipped call is free.

## Single-step results

Three fresh processes produced identical PC, SP and cc traces. PCs are hex, counters decimal. Each row starts **before** the instruction and ends before its dynamic successor. Bytes are encoded size, not distance jumped. T is the nominal [8080 comparison](https://github.com/top4ek/retro_files/tree/main/vector06c/takt580); cc is the observed difference, not a table lookup.

| PC → next | Instruction | Bytes | T | cc | cc − T |
|---|---|---:|---:|---:|---:|
| 0109 → 010A | MOV B,C | 1 | 5 | 8 | +3 |
| 010A → 010B | INR B | 1 | 5 | 8 | +3 |
| 010B → 010C | ADD B | 1 | 4 | 4 | 0 |
| 010C → 010D | MOV M,B | 1 | 7 | 8 | +1 |
| 010D → 010E | MOV A,M | 1 | 7 | 8 | +1 |
| 010E → 010F | INR M | 1 | 10 | 12 | +2 |
| 010F → 0110 | ADD M | 1 | 7 | 8 | +1 |
| 0110 → 0111 | XRA A | 1 | 4 | 4 | 0 |
| 0111 → 0114 | JNZ not taken | 3 | 10 | 12 | +2 |
| 0114 → 0115 | NOP | 1 | 4 | 4 | 0 |
| 0115 → 0119 | JZ taken | 3 | 10 | 12 | +2 |
| 0119 → 011C | CNZ not taken | 3 | 11 | 16 | +5 |
| 011C → 0123 | CZ taken | 3 | 17 | 24 | +7 |
| 0123 → 0124 | RNZ not taken | 1 | 5 | 8 | +3 |
| 0124 → 011F | RZ taken | 1 | 11 | 16 | +5 |
| 011F → 0123 | CALL | 3 | 17 | 24 | +7 |
| 0123 → 0124 | RNZ not taken | 1 | 5 | 8 | +3 |
| 0124 → 0122 | RZ taken | 1 | 11 | 16 | +5 |

The register/memory block took 56 cc (1060 → 1116). `XRA A` sets Z for all following branches. Each successful call including both conditional return instructions took 48 cc (1164 → 1212 → 1260), SP 4000 → 3FFE → 4000. The whole measured interval was 200 cc. The two visits share the same two bytes of return code. No unconditional RET was measured.

## Reproduction

At revision `1352e0b`, save this standalone source as `p.asm` in an empty scratch directory:

```asm
.org 0100h
di
lxi sp,4000h
lxi h,2000h
mvi c,1
mov b,c
inr b
add b
mov m,b
mov a,m
inr m
add m
xra a
jnz skip
nop
skip: jz yes
nop
yes: cnz subr
cz subr
call subr
hlt
subr: rnz
rz
```

```sh
v6asm -c i8080 -l -o p.rom p.asm
sha256sum p.rom
od -Ax -tx1 p.rom
xvfb-run -a v6emul -rom p.rom -load-addr 256 --serve -tcp-port "$PORT"
```

Use a free loopback port per run. v6asm `2026.12.06-4f1f333` emits 37 bytes, SHA-256 `0f64a6981076e69c59f888d90af16fb829ab1f9bde536098d54142836f5651ea`. On this binary `-load-addr 100` placed DI at **0064h**, not 0100h. Check the actual PC before trusting absolute targets.

Using [ReplayClient](../../tools/replay.py) on the server socket, issue STOP (2), RESTART (6) once, then alternate register reads (11: `pc`, `sp`, `cc`) and single instructions (7). Require PC 0100 at cc 1024, interrupts off. Start recording at 0109 after DI and setup; end at 0122 **without stepping HLT**. Close the client and terminate the disposable server. Repeat twice more and compare the complete traces. No disk, input, mapping changes, IRQ service, guest instrumentation or boot time enters the interval. M accesses ordinary RAM at 2000h.

These are isolated estimates for the listed opcodes and outcomes, not hardware certification. For a changed loop include setup, saves, flags, tails and actual branch counts. Only a separate full-path replay including IRQs and rendering can establish [PERF-02](../acceptance/performance.md) margin.
