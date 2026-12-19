# M0-AUD06 — EDD preload after restart (#39)

**Decision:** retain the four current windows. The 131,072-byte transfer contains
111,036 bytes of resident payload, 707 bytes of phase alignment, 4,096 bytes of
reserved workspace and 15,233 bytes of unassigned tails. Thus 115,839 bytes are
committed, not all payload. The largest contiguous tail is 7,424 bytes in E1.
No upper window, alignment gap or idle overlay byte is credited as capacity.

## Ownership in one EDD

Addresses are hexadecimal, end exclusive. Each phase starts at 8000 and stays
resident for rendering. The [builder](../../tools/build.py) rounds each phase up
to a page before placing other owners. Sizes below are bytes, not nonzero counts.

| Mapping | Phase owner / bytes | Alignment | Other resident owner / bytes | Writable workspace | Unassigned tail / bytes |
|---|---:|---:|---|---|---|
| E0 | phase 0 / 27,916 | 244 | — | — | EE00–10000 / 4,608 |
| E1 | phase 1 / 25,203 | 141 | — | — | E300–10000 / 7,424 |
| E2 | phase 2 / 28,686 | 242 | LEVEL1 terrain F100–F3D0 / 720; room tables F3D0–F47F / 175 | — | F47F–10000 / 2,945 |
| E3 | phase 3 / 28,336 | 80 | — | room overlay EF00–FF00 / 4,096 | FF00–10000 / 256 |

The [room reader](../../src/fdd.inc) replaces the shared slot at room entry.
Room 1 transfers one sector after five art sectors on cylinder 18: 929 bytes
of overlay and 95 padding. Compared with the zero-filled preload, 824 bytes
changed in E3, all inside that sector. The other 3,072 slot bytes still matched
the preload at this stop; they are not guaranteed cleared on later transitions.
All four complete windows matched the expected post-load image byte for byte.
This verifies final contents, not writes of identical zeros, independent upper
windows, interrupt safety or physical hardware.

## Reproduction

Base `6570583`, v6asm `2026.12.06-4f1f333`, v6emul `1.1.0.r0.g5db448a`,
stock timing, [baseline inputs and boot ROM](M0-AUD01-integration-baseline.md).
From a disposable checkout with `apple2/` available, compare the `EDD` lines
and `FDD C18` with the table and [disk map](M0-AUD05-disk.md). The empty include
is the clean-build workaround for the inactive assembler branch.

```sh
mkdir -p build && touch build/shift.inc
python -m tools.build
cp prince.fdd build/check.fdd
xvfb-run -a python - <<'PY'
from hashlib import sha256
from pathlib import Path
from tools.replay import launch_session

disk = Path('build/check.fdd')
fdd = disk.read_bytes()
assert sha256(fdd).hexdigest() == '8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d'
size = 0x8000
preload = Path('build/phases.fdd').read_bytes()[:4*size]
assert len(preload) == 4*size and preload == fdd[40960:40960+4*size]
slot = 3*size + 0x6f00
assert preload[slot:slot+4096] == bytes(4096)
expected = bytearray(preload)
sector = (18*10 + 5)*1024
expected[slot:slot+1024] = fdd[sector:sector+1024]
with launch_session(boot_rom='/usr/share/v6emul/boot/boots.bin', disk=disk) as s:
    s.stop()
    s.run_frames(140)
    s.restart()
    s.run_frames(400)
    print(s.request(20))  # mapping 0, ramdiskIdx 0 at the stop
    for i, phase in enumerate((27916, 25203, 28686, 28336)):
        start = i*size
        pad = -phase % 256
        used = phase + pad + (0, 0, 720+175, 4096)[i]
        block = preload[start:start+size]
        assert block[phase:phase+pad] == bytes(pad)
        assert block[used:] == bytes(size-used)
        # IPC 93: upper half of each physical 64 KiB page after base RAM.
        live = s.read((i+1)*65536 + 0x8000, size)
        print(i, 'tail', size-used, 'changed', sum(a != b for a,b in zip(live, block)))
        assert live == expected[start:start+size], i
PY
```

The debugger reads global memory, not the current CPU view. The observed
changed-byte counts were `0, 0, 0, 824` in E0–E3 order. The restart is the
boot-ROM handoff in the [replay driver](../../tools/replay.py), not a second
cold power cycle. See [STOR-06](../specifications/storage.md) for the separate
build-manifest requirement; this comparison is pinned to the audited image.
