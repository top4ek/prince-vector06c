"""Encode a Vector screen for draw_background in prototype.asm."""


def pack_room(video: bytes) -> bytes:
    # 00..7f: token+1 literal bytes. 80..ff: (token&7f)+3 bytes from an
    # absolute VRAM address (little endian); forward copies allow overlap.
    # Walk rooms carry the stone tones in the two background planes, so the
    # hardware maps tone 1/2/3 to palette entries 8/4/12. Two planes, 16 KiB.
    assert len(video) == 0x4000
    packed = bytearray()
    literals = bytearray()
    recent = {}

    def flush():
        if literals:
            packed.append(len(literals) - 1)
            packed.extend(literals)
            literals.clear()

    i = 0
    while i < len(video):
        key = video[i:i + 3]
        previous = recent.get(key) if len(key) == 3 else None
        if previous is None:
            literals.append(video[i])
            if len(literals) == 128:
                flush()
            length = 1
        else:
            stop = min(130, len(video) - i)
            length = 3
            while length < stop and video[previous + length] == video[i + length]:
                length += 1
            flush()
            packed.append(0x80 | (length - 3))
            packed.extend((0x8000 + previous).to_bytes(2, 'little'))
        for pos in range(i, min(i + length, len(video) - 2)):
            recent[video[pos:pos + 3]] = pos
        i += length
    flush()
    return bytes(packed)
