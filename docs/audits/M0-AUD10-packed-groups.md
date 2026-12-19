# M0-AUD10 — Independent LZU5 resource groups

[#43](https://github.com/top4ek/prince-vector06c/issues/43) · [STOR-07](../specifications/storage.md) · [raw disk ledger](M0-AUD05-disk.md)

**Keep the disk unchanged.** Benchmark independent preload banks first: 128 raw sectors become 50, only two more than a single stream. Independent room art and overlays take 113 sectors instead of 145, not the 62 suggested by joint compression. In particular every nonempty overlay still needs a sector. These are transfer counts before index storage, not newly free cylinders or evidence of faster loading.

## Host results

Bytes except counts. Each whole group has one 4-byte index entry. Split streams start on separate 1,024-byte boundaries; split padding is the sum of individual round-ups, not a round-up of the sum.

| Group | Original | Whole packed | Whole pad | Split streams | Split packed | Split pad | Split index | Split data sectors |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Room RLE + coverage | 103391 | 59334 | 58 | 24 | 83595 | 12661 | 96 | 94 |
| Room overlays | 21925 | 3530 | 566 | 19 | 6720 | 12736 | 96 | 19 |
| E0–E3 preload | 131072 | 48824 | 328 | 4 | 49768 | 1432 | 16 | 50 |
| Level samples | 34560 | 7757 | 435 | 15 | 9894 | 5466 | 60 | 15 |
| Theme samples | 27133 | 6127 | 17 | 4 | 8002 | 2238 | 16 | 10 |

Index model, not a loader change: two unsigned 16-bit fields (start sector and packed byte count) in fixed ID order. Keep all 24 overlay entries, five with zero length. One shared index sector costs 284 B + 740 B pad split, or 20 B + 1004 B pad whole. No destination metadata or decoder is included. Only the first three rows describe current transfers; the last two are source samples, not converted campaign assets.

All 66 independent outputs fit a 32 KiB window; each bank fills it exactly. Whole art, preload and levels exceed it. Whole overlays fit a window but not the 4096-byte overlay slot. The supplied `lzu5.asm` header specifies 280 B forward code and up to 51 page-aligned probability bytes. Writable code, input staging, destination placement, actual target decode and stock one-EDD pause costs remain for #45; #49 decides adoption.

## Reproduction

- Tree `22db997` (2026-12-19), isolated copy of `prince.fdd`, SHA-256 `8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d`. Use the 24 room rows in the raw disk ledger: take `Art B` bytes at `Base`, then `Overlay B` at `Base + 1024 × Art sec`, omitting empty streams. Name files by unpadded decimal room number. Split the 131072 bytes at offset 40960 into four consecutive 32768-byte banks including zeros.
- Apple II reference `25243550b6e1d035d7b51b5d7e5114a83ebcb5c0`, under `01 POP Source`: `Levels/LEVEL0` through `LEVEL14` and `Images/IMG.BGTAB{1,2}.{DUN,PAL}`. Retain filenames. Concatenate each group in `LC_ALL=C` filename order without separators (rooms 1, 10, …, 2, …; banks in disk order).
- [Ivagor LZU5 v3](https://zx-pk.ru/attachment.php?attachmentid=85479&d=1796410199), ZIP SHA-256 `68f39c91d54d6020de85f26f80f60724b4068c70979094c82ddb47bea87f9221`, executable `90ccb0727f8736dd4980c79b53000b51335833ecbd3ae75a8462ffcb98fe2e69`, Wine 11.23. Default forward mode. Run for each member and each concatenation in a clean output directory. All **71/71** separate host decodes compared byte-for-byte equal.

```sh
set -e
wine lzu5.exe "$input" packed.bin
wine lzu5.exe -d packed.bin decoded.bin
cmp "$input" decoded.bin
p=$(stat -c%s packed.bin)
echo "$(stat -c%s "$input") $p $(( (1024 - p % 1024) % 1024 ))"
```

SHA-256 of concatenated inputs in table order:

```text
3fece75052fe0f778a8cbdf17b9e93f201da6d92b2fd3f4e11f71caa37884035
868f695cd0c2a2f012cf81bd5086c849ce12bfd8582b6bc50fe385d73b269e0e
0549f9044cf6d0fb6c6142319f22267f07df4533ee4748309c133e1b21ff0351
f0a84c9260491a0893d4c8ef54d0d916387217c6573d4ec4e771064d1e148b4d
99d3ab75db16ee4e75cd65bbaddc5cc04a6b79e311e43f3b7fb50f9032697d86
```
