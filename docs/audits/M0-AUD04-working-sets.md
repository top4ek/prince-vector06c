# M0-AUD04 — Working sets across a room change

[#41](https://github.com/top4ek/prince-vector06c/issues/41) · [MEM-08](../specifications/memory.md#mem-08--lifetime-and-reuse-correctness) · default WORLD disk at `c58f4e2`, stock configuration, one EDD.

**Decision: credit zero additional cache bytes.** Staged art and actor composition already share one 8,192-byte allocation. The decoded mask cannot share it: clearing the mask would destroy the compressed coverage still needed as input. The [RAM ledger](M0-AUD02-resident-ram.md) uses half-open hexadecimal ranges, as below.

| Phase | Actors and coverage | Data that must survive | Transfer or overwrite boundary |
|---|---|---|---|
| Cold boot | No live pose or mask until first room initialization | Relocated reader at 0048–00E8, resident program and stack; keep reader for later seeks | Load 13 sectors at 0100, preload four 32 KiB windows E0–E3, then stage room 1. Only the original boot source can die after relocation. |
| Active room | Player, mutable coverage at 3D00–5D00, dirty workspace at 5D00–5F00 and strip at 5F00–7F00 coexist | Attempt state at 3C7C–3D00, resident records, E2 terrain/support, phase art, current object streams and physical VRAM | No room I/O. Prepare strip, compose, build spans from previous and current bounds, copy to actor planes. Do not clear previous bounds before commit. |
| Duel | Player and guard need distinct state and pose sources but contribute to the same strip and coverage test | Active-room set plus combat state and guard history; switching phase banks does not evict their contents | Neither a second strip nor a free first strip. Preserve both contributions until copy; do not borrow the mask for a second actor. |
| Changeover | Black palette, erase previous pose, stop using old strip and mask; new actors wait for coverage | Keep attempt state, preload, resident loader, normal stack reserve 7F00–8000 and VRAM. Discard old room-local cache validity, not persistent world state | Read art into strip, optional overlay directly into E3:EF00–FF00. Draw background, clear and decode mask, reset workspace and spans, enter combat room, invalidate patches, redraw objects, reveal after actor commit. |

## Heavy room 5 → left neighbor 21 → 5

The [disk ledger](M0-AUD05-disk.md) gives payload sizes. Compare the same physical buffers, not the sum of both room allocations:

| Snapshot | Scratch at 5F00 | Mask at 3D00 | E3:EF00 |
|---|---|---|---|
| Before leaving 5 | Composed pose; staged bytes no longer valid | Room 5, including gate changes | 3,591 valid bytes in four sectors |
| After reading 21 | 3,817 background + 455 coverage + 848 padding | Old, unusable | Still room 5 bytes; zero extra sectors means **skip**, not clear |
| After decoding 21 | Available for new composition | Room 21 | No callable entry |
| Return transfer to 5 | 4,641 background + 326 coverage + 153 padding | Not yet valid for 5 | Reload all four sectors, including 505 padding bytes |
| After room 5 initialization | New pose, not old strip contents | Rebuilt, then updated by objects | New draw list and patch streams usable |

Both reads overwrite `[5F00,7300)`. The untouched suffix is not a cache: the next composition owns the full strip. The return transfer writes 9,216 bytes across two address spaces, not a 9 KiB RAM buffer. Never switch rooms with a pending return into the overlay. Restore E3 before returning to mapped code and unmap after the outer return. No upper banks or unused sector tails are credited.

Trace [show_walk_room and restart_walk](../../src/prototype.asm), [world_stage_room and world_load_mask](../../src/world_room_io.inc), [world_room_drawn](../../src/world_objects.inc) and [world_draw_objects](../../src/world_patches.inc). During mask clear, interrupts remain disabled and SP temporarily writes zeros down from 5D00; restore SP before calls. Coverage reads from `scratch + background_length`, not a sector boundary. Ctrl+Down resets motion and world state before the same redraw; a normal crossing does not reset the attempt.

## Reproduce

Static ownership trace plus a byte-level transfer replay on a private in-memory disk copy. This verifies linked neighbors, stream boundaries and stale-slot behavior, not emulator timing, walkability or hardware bank independence. Run from the repository root:

```python
from hashlib import sha256
from pathlib import Path

disk = Path('prince.fdd').read_bytes()
assert sha256(disk).hexdigest() == '8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d'
rom = disk[10240:10240 + 12673]
slot = bytearray(4096)
records = {}
for room, bg, mask, extra in [(5, 4641, 326, 4), (21, 3817, 455, 0), (5, 4641, 326, 4)]:
    cylinder = room + 17
    key = bytes([5, cylinder, extra]) + bg.to_bytes(2, 'little') + mask.to_bytes(2, 'little')
    assert rom.count(key) == 1
    records[room] = rom.index(key) - 6
    start = cylinder * 10240
    art = disk[start:start + 5120]
    assert not any(art[bg + mask:]) and any(art[bg:bg + mask])
    end = start + 5120
    slot[:extra * 1024] = disk[end:end + extra * 1024]
    assert slot == disk[230400:234496] and any(slot[:3591]) and not any(slot[3591:])
    print(room, 'bytes transferred', 5120 + extra * 1024, 'overlay enabled', bool(extra))
for room, offset, neighbor in [(5, 2, 21), (21, 4, 5)]:
    p = records[room] + offset
    assert int.from_bytes(rom[p:p+2], 'little') == 0x100 + records[neighbor]
```
