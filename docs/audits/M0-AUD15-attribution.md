# M0-AUD15 — What v6asm can attribute

[#249](https://github.com/top4ek/prince-vector06c/issues/249) · [MEM-01](../specifications/memory.md#mem-01--authoritative-memory-map) · [resident ledger](M0-AUD02-resident-ram.md)

**Use a range checker, not an automatic function profiler.** Require reviewed code/data ranges and placement keys (image, bank, room, address). Match expanded listing instructions to emitted bytes; report direct call sites, unresolved transfers and uncovered intervals separately. Reject overlapping owners in the same placement. Use ELF symbols as hints only. No incoming static call is not a deletion criterion: startup installs `on_retrace` (032B) through the IRQ vector at 0038.

## Manual cross-check (hex addresses, exclusive ends)

Default WORLD at `b57c8dd`, v6asm `2026.12.06-4f1f333`. The ordinary and `-g` listings matched. ELF `.text` at file offset 34 hex matched all 13,153 linked bytes; only the first 12,673 matched the resident image by construction. The build splits off 478 bytes of generated code and a two-byte link word. ELF calls `program_end` a single 478-byte FUNC at 3281; it is neither a resident routine nor one overlay.

| Owner | Linked interval | Runtime interval | Bytes | Direct calls (runtime site → target) |
|---|---|---|---:|---|
| `world_draw_patch_entry` | 302E–3048 | RAM 302E–3048 | 26 | 3030 → 3173, 303F → 3048 |
| Room 1 draw list | 3281–3294 | E3:EF00–EF13 | 19 | EF05 and EF0E → 302E |
| Room 2 draw list | 3294–329E | E3:EF00–EF0A | 10 | EF05 → 302E |

- The standalone resident label has no listing address. The next row starts `E5 D5` (two pushes) at ROM offset 2F2E. `CD 73 31` and `CD 48 30` agree with the operands. Stopping at `RZ` (3038) would miss the update path ending `3E E3 D3 10 C9` before `world_patch_asset`. ELF's size 26 agrees here.
- At 3023 the caller selects E3, calls EF00 at 3027 and restores mapping zero at 302A. The address alone cannot select a room. Disk offsets 189440 and 199680 decimal (C18 and C19, each +5120) match the respective linked slices. Room 1 starts `3E 02 21 13 EF CD 2E 30 13`, repeats the nine-byte pattern with different operands, then returns (`C9`). The first patch starts at EF13, not another instruction. Room 2 has one such group and a return; patch data starts at EF0A.

**Coverage:** 55/55 sampled production code bytes assigned, zero unexplained inside those ranges. The other 13,096 linked bytes (12,647 resident + 449 generated) were not assigned to routines in this sample; the two-byte trailer is metadata. This is not a whole-image code estimate or a measurement of free space.

## Disposable ambiguity probe

Save as `sample.asm` outside the source tree and run `v6asm -g -l -o sample.rom sample.asm`, `readelf -sW sample.elf` and `xxd sample.rom`.

```asm
.org 0100h
.macro GO()
 call target
.endmacro
entry:
 GO()
 lxi h,target
 pchl
target: ret
bytes: .db 205,7,1,4,5,6,7,8,9,10,11,12
```

Only the expansion at 0100 emits `CD 07 01`, not the definition or invocation rows. `PCHL` at 0106 has no encoded destination: the preceding load establishes 0107 here, but a direct-only checker must report an indirect edge. ELF gives `entry` 7 bytes, `target` 1 and `bytes` 12 (OBJECT). The data repeats the exact CALL encoding at 0108. The listing shows eight data bytes and `+`: counting visible bytes misses 4/20. Using the emitted end 0114 and the reviewed data boundary leaves 0/20 unattributed and one direct call, not two.

## Reproduction

Use a disposable checkout with the [baseline inputs and inactive include workaround](M0-AUD01-integration-baseline.md). Run `mkdir -p build && touch build/shift.inc && python -m tools.build`. Repeat the `prototype.asm` invocation in `tools/build.py` from `src/` with the same generated includes and default defines, adding `-g` and changing output to `../build/debug.rom` before splitting. From the checkout root:

```sh
cmp build/prototype.lst build/debug.lst
readelf -SWs build/debug.elf
cmp -i 52:0 -n 13153 build/debug.elf build/debug.rom
cmp -n 12673 build/debug.rom build/prototype.rom
xxd -s 0x2f2e -l 26 build/prototype.rom
cmp -i 12673:189440 -n 19 build/debug.rom prince.fdd
cmp -i 12692:199680 -n 10 build/debug.rom prince.fdd
sha256sum prince.fdd
```

Disk SHA-256: `8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d`. Static attribution only; no execution counts, hardware validation or tracked disk change.
