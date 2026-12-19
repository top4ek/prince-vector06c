# M0-AUD02 — Resident RAM ledger

[#37](https://github.com/top4ek/prince-vector06c/issues/37) · [MEM-01](../specifications/memory.md#mem-01--authoritative-memory-map) · [selected build](M0-AUD01-integration-baseline.md)

**Budget decision:** the only contiguous growth allowance for the resident image is `[3281,3C7C)` (2,555 bytes). Do not add loader slack, unused dirty workspace, observed stack margin or mapped storage. This is a static audit of `5544d73`, default WORLD, one EDD; no timing or new bank-capacity claims. All addresses below are hexadecimal, end exclusive; sizes are decimal.

## Physical RAM

| Range | Bytes | Owner, initialization and last use |
|---|---:|---|
| 0000–0038 | 56 | System reserve; preserve throughout |
| 0038–0040 | 8 | Startup writes JMP on_retrace at 0038–003B before IRQs; remaining five reserved |
| 0040–0048 | 8 | Reserved separation, not loader space |
| 0048–00E8 | 160 | Boot stub copies stage from 0180; FDD reader stays executable for room loads |
| 00E8–0100 | 24 | Unused within loader budget, no initialization contract |
| 0100–3281 | 12,673 | Cylinder 1 replaces boot stub and source stage after relocation; stays resident, breakdown below |
| 3281–3C7C | 2,555 | Growth only; 13 × 1,024 bytes loaded from 0100 end at 3500, so 639 bytes here are also sector padding, not persistent initial values |
| 3C7C–3D00 | 132 | Guard, gate, loose floor, plate, flask, spike and patch state; initialize on attempt reset, retain across rooms |
| 3D00–5D00 | 8,192 | Clear and decode coverage from scratch; retain for clipping and gate updates until next load |
| 5D00–5D40 | 64 | dirty_now: reset bounds for current pose |
| 5D40–5D80 | 64 | dirty_previous: retain prior bounds through next commit; reset on room change |
| 5D80–5DC0 | 64 | copy_spans: rebuild from bounds before copying |
| 5DC0–5F00 | 320 | No named consumer in this layout; still reserved by WORLD |
| 5F00–7F00 | 8,192 | Stage room art through coverage decode, then prepare the two-plane composition strip and consume through commit |
| 7F00–8000 | 256 | Normal stack grows from 8000, calls and IRQs throughout; [28 bytes observed](M0-AUD03-stack-high-water.md), not a maximum |
| 8000–10000 | 32,768 | Physical VRAM, repainted on room entry and updated per commit; display persists under CPU mapping |

Below 8000: 256 low + 12,673 image + 2,555 margin + 132 state + 8,192 mask + 512 dirty + 8,192 strip + 256 stack = 32,768. Image ceiling `3C7C − 0100 = 15,228`. Use `scratch = 24320` and `dirty_now = scratch - 512` in the active listing, not the generic build summary's 5E00 workspace start. During mask clear SP temporarily starts at 5D00 and writes downward into the mask with interrupts disabled; restore before calls or IRQs. This is not a second stack allocation.

## Inside the image

Cold load initializes all rows. Code and tables stay live for the session; mutable slots stay allocated even between uses. Grouped disjoint ranges:

| Owner | Ranges | Bytes |
|---|---|---:|
| Executable, including patched instructions | 0100–0103, 0107–0310, 0320–0482, 04AA–0646, 0F82–0FDF, 0FE0–1041, 1050–10CF, 10F8–2A25, 2B06–2BF4, 2BF6–2E4C, 2E51–3007, 3008–3281 | 9,959 |
| Sector count and band offsets, black palette, rotate templates, palette | 0103–0107, 0310–0320, 0482–04AA, 0646–0656 | 76 |
| Generated scene directory and room records | 0672–0F82 | 2,320 |
| Time glyphs, health art, action lengths and frame pointers | 2A25–2AF2 | 205 |
| Pose/input counters, bank load, patch and movement work, combat/time, slam and hazard/exit state; rewritten by their respective runtime paths | 0656–0672, 0FDF–0FE0, 1041–1050, 10CF–10F8, 2AF2–2B06, 2BF4–2BF6, 2E4C–2E51, 3007–3008 | 113 |

`pair_rotate_lo/hi` at 0535 and 0543 are four executable bytes each despite `.db`: stores at 046D, 0470, 0478 and 047B patch the fall-through path. Conversely the 56 bytes at 2A57 are embedded art. `program_end` follows RET at 3280. The remaining 480 bytes of the 13,153-byte assembly are link input for room code, not resident bytes or disk padding.

## Aliases, not additional RAM

The CPU sees one selected 8000–10000 window instead of VRAM. Cold preload supplies padded phases from 8000 to EE00, E300, F100 and EF00 respectively for E0–E3. E2 continues with terrain F100–F3D0 and support F3D0–F47F. E3 reserves EF00–FF00 for one room overlay; load or establish absence before use, never retain a prior room's entry. Remaining tails (4,608 / 7,424 / 2,945 / 256 bytes) have no initialization guarantee. E4–E7 each denote a nominal 32,768-byte window with no assigned lifetime or verified independent capacity; count zero. See [bank accounting](../specifications/memory.md#current-edd-usage).

## Reproduction and overlap control

Use a disposable checkout with the reference inputs. With v6asm `2026.12.06-4f1f333`, run `mkdir -p build && touch build/shift.inc` for the inactive include, then `python -m tools.build` and `sha256sum build/prototype.{lst,rom} prince.fdd`. All three match [RES01](M0-RES01-architecture-map.md#what-was-audited). The two boot assemblies report 160 and 28 bytes. Run the following from the root. It uses successive emitting addresses, not the truncated byte column or inactive source lines.

```python
from pathlib import Path
import re

rom = Path('build/prototype.rom').read_bytes()
disk = Path('prince.fdd').read_bytes()
assert disk[10240:10240+len(rom)] == rom and rom[3] == 13
rows = [(int(s[:4], 16), s[39:].split(';')[0])
        for s in Path('build/prototype.lst').read_text().splitlines()
        if re.match(r'^[0-9A-F]{4}   [0-9A-F]{2} ', s)]
assert rows[0][0] == 0x100 and 0x100 + len(rom) == 0x3281
runs = []
for (a, text), (b, _) in zip(rows, rows[1:]):
    if a == 0x3281:
        break
    data = bool(re.search(r'\.(db|dw|incbin)\b', text)) and a not in (0x535, 0x543)
    if runs and runs[-1][2] == data:
        runs[-1][1] = b
    else:
        runs.append([a, b, data])
for kind in (False, True):
    spans = [(a,b) for a,b,k in runs if k == kind]
    print('data' if kind else 'code', sum(b-a for a,b in spans),
          ' '.join(f'{a:04X}-{b:04X}' for a,b in spans))
assert [sum(b-a for a,b,k in runs if k == kind) for kind in (False, True)] == [9959, 2714]

def check(spans):
    end = 0
    for a,b in spans:
        if a < end:
            raise ValueError(f'overlap at {a:04X}: {end-a} byte(s)')
        assert a == end and b > a
        end = b
    assert end == 0x10000

edges = [0,0x38,0x40,0x48,0xe8,0x100,0x3281,0x3c7c,0x3d00,0x5d00,
         0x5d40,0x5d80,0x5dc0,0x5f00,0x7f00,0x8000,0x10000]
spans = list(zip(edges, edges[1:]))
check(spans)
spans[6] = (0x3281, 0x3c7d)  # grow into the first guard byte
try:
    check(spans)
except ValueError as error:
    assert str(error) == 'overlap at 3C7C: 1 byte(s)'
    print(error)
else:
    raise AssertionError('overlap accepted')
```
