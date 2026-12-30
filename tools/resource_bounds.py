"""Read a default WORLD build and its stdout; emit a JSON map of half-open byte ranges.

python -m tools.build > build/world.log
python -m tools.resource_bounds build/world.log
"""
import hashlib
import json
import re
import sys
from pathlib import Path

from .build import (ASSET_CYLINDER, CYLINDER_BYTES, DIRECTORY_BYTES, DIRECTORY_START,
                    DISK_BYTES, SECTOR_BYTES,
                    WORLD_ROOMS, WORLD_STAGE_BYTES, room_layout)
from .paths import ROOT
from .replay import Listing


def require(condition, message):
    if not condition:
        raise ValueError(message)


def region(start, end, owner, lifetime, init, source):
    return dict(start=start, end=end, size=end-start, owner=owner, lifetime=lifetime,
                init=init, source=source)


def partition(rows, low, high, space):
    cursor = low
    for row in sorted(rows, key=lambda r: r['start']):
        start, end = row['start'], row['end']
        require(cursor <= start < end <= high, f"{space}: overlap or overflow: {row}")
        if cursor < start:
            yield region(cursor, start, 'unassigned', 'unused', 'none', space + ' bounds')
        yield row
        cursor = end
    if cursor < high:
        yield region(cursor, high, 'unassigned', 'unused', 'none', space + ' bounds')


def number(text, name):
    values = re.findall(rf'^ *{name} = (\d+)$', text, re.M)
    require(len(values) == 1, f'missing or ambiguous {name}')
    return int(values[0])


def ram_map(listing, scene, rom):
    scratch = number(scene, 'scratch')
    # Read the assembled operands: the budget gate also maps older two-page builds.
    symbols = Listing(listing)
    dirty = symbols.address('dirty_now')
    require(dirty % 256 == 0 and symbols.address('copy_spans') + 64 <= scratch,
            'unaligned coverage or copy spans overlap staging')
    mask = dirty - number(listing, r'\d+ +world_mask_size')
    limit = mask - number(scene, 'world_object_bytes')
    end = 0x100 + len(rom)
    rows = [region(0, 0x38, 'system', 'always', 'firmware', 'MEM-01'),
            region(0x38, 0x40, 'IRQ vector', 'run', 'game_start', 'prototype.asm'),
            region(0x40, 0x48, 'reserved', 'always', 'none', 'boot.asm'),
            region(0x48, 0x100, 'loader reservation', 'run', 'boot stub', 'boot.asm')]
    resident, marker, overlay = listing.partition('program_end:')
    first = re.search(r'^([0-9A-F]{4})   [0-9A-F]{2} ', overlay, re.M)
    require(marker and first and int(first[1], 16) == end, 'listing/ROM end mismatch')
    for line in resident.splitlines():
        if not re.match(r'^[0-9A-F]{4}   [0-9A-F]{2} ', line):
            continue
        addr = int(line[:4], 16)
        data = bytes.fromhex(line[7:18].split('+')[0])
        require(0x100 <= addr < end and rom.startswith(data, addr-0x100),
                f'listing/ROM mismatch at {addr:04X}')
        text = line[39:].split(';')[0]
        # The pair spill slots are four executable NOPs, not table entries.
        table = re.search(r'\.(db|dw|incbin)\b', text) and text.strip() != '.db 0,0,0,0'
        owner = 'resident tables/state' if table else 'resident code'
        if rows[-1]['owner'] != owner:
            if rows[-1]['source'] == 'prototype.lst':
                rows[-1].update(end=addr, size=addr-rows[-1]['start'])
            rows.append(region(addr, end, owner, 'run', 'boot reader', 'prototype.lst'))
    require(len(rows) > 4 and rows[4]['start'] == 0x100, 'missing entry')
    for a, b, owner, life, init in [
            (limit, mask, 'world objects', 'attempt', 'reset'),
            (mask, dirty, 'coverage', 'room', 'clear and decode'),
            (dirty, scratch, 'dirty/copy reservation', 'pose', 'reset bounds'),
            (scratch, scratch+WORLD_STAGE_BYTES, 'staging then composition', 'entry then pose',
             'read room; reuse only after coverage decode'),
            (scratch+WORLD_STAGE_BYTES, 0x8000, 'stack', 'run', 'SP=8000h'),
            (0x8000, 0x10000, 'VRAM / mapped EDD', 'mapping scope', 'draw / switch bank')]:
        rows.append(region(a, b, owner, life, init, 'prototype.asm + scene.inc'))
    return list(partition(rows, 0, 65536, 'RAM')), limit-0x100


def vector(log, label):
    match = re.search(rf'^{re.escape(label)}: (\[[0-9, ]+\])$', log, re.M)
    require(match, label)
    return json.loads(match[1])


def edd_map(log, scene, preload):
    phases = vector(log, 'EDD phase payloads (bytes)')
    free = vector(log, 'EDD free bytes by window')
    require(len(phases) == len(free) == number(scene, 'preload_banks') == 4,
            'expected four verified windows')
    banks = [[] for _ in phases]
    for bank, size in zip(banks, phases):
        end = 0x8000 + size
        bank.append(region(0x8000, end, 'sprite phase', 'run', 'preload', 'build log'))
        if end % 256:
            bank.append(region(end, (end+255) & ~255, 'alignment', 'run', 'zero', 'build.py'))
    sources = re.findall(r'^EDD (.+): window (\d+), ([0-9A-F]+)h, (\d+) bytes$', log, re.M)
    require(sorted(s[0] for s in sources) == ['room overlay', 'room tables', 'source LEVEL1'],
            'missing or duplicate EDD sources')
    for owner, index, address, length in sources:
        i, start, size = int(index), int(address, 16), int(length)
        require(i < len(banks), 'unverified EDD window')
        slot = owner == 'room overlay'
        if slot:
            require((i+0xe0, start) == (number(scene, 'world_overlay_bank'),
                                       number(scene, 'world_overlay')), 'overlay mapping')
        banks[i].append(region(start, start+size, owner, 'room' if slot else 'run',
                               'replace on entry' if slot else 'preload', 'build log'))
    result = {}
    for i, rows in enumerate(banks):
        name = f'E{i}'
        spans = list(partition(rows, 0x8000, 0x10000, name))
        slack = sum(r['size'] for r in spans if r['owner'] == 'unassigned')
        require(slack == free[i], f'{name} free mismatch')
        for r in spans:
            if r['owner'] in ('alignment', 'unassigned', 'room overlay'):
                offset = i*0x8000 + r['start']-0x8000
                require(not any(preload[offset:offset+r['size']]), f'{name} nonzero reserve')
        result[name] = dict(used=32768-slack, free=slack, regions=spans)
    for i in range(4, 8):
        result[f'E{i}'] = dict(used=None, free=None, regions=[
            region(0x8000, 0x10000, 'unverified', 'unavailable', 'none', 'MEM-05')])
    return result


def disk_map(disk, rom, preload, scene, log, slot):
    require(len(disk) == DISK_BYTES, 'disk size')
    rows = []

    def transfer(start, size, allocated, owner, life):
        rows.append(region(start, start+size, owner, life, 'disk image', 'build.py + world.log'))
        if allocated > size:
            rows.append(region(start+size, start+allocated, 'padding', life, 'zero', owner))

    transfer(0, SECTOR_BYTES, SECTOR_BYTES, 'boot', 'startup')
    require(disk.startswith(rom, CYLINDER_BYTES) and rom[3] == (len(rom)+1023)//1024,
            'resident disk transfer')
    transfer(CYLINDER_BYTES, len(rom), rom[3]*SECTOR_BYTES, 'resident', 'startup')
    transfer(DIRECTORY_START, DIRECTORY_BYTES, DIRECTORY_BYTES, 'CP/M directory', 'disk')
    base = ASSET_CYLINDER*CYLINDER_BYTES
    require(len(preload) == 4*32768 and disk.startswith(preload, base), 'EDD disk transfer')
    transfer(base, len(preload), len(preload), 'EDD preload', 'startup')
    records = re.findall(r'^walk_room_(\d+):\n    \.dw .*\n    \.db (\d+),(\d+),(\d+)\n'
                         r'    \.dw (\d+),(\d+)$', scene, re.M)
    sizes = re.findall(r'^FDD C(\d+): art (\d+)/(\d+), overlay (\d+)/(\d+) bytes$', log, re.M)
    require(sorted(int(r[0]) for r in records) == sorted(WORLD_ROOMS)
            and len(sizes) == len(records), 'room inventory')
    by_cylinder = {int(c): tuple(map(int, values)) for c, *values in sizes}
    largest = 0
    for record in records:
        n, sectors, cyl, extra, bg, mask = map(int, record)
        require(cyl in by_cylinder, f'room {n} cylinder')
        art, staged, overlay, loaded = by_cylinder.pop(cyl)
        require(room_layout(n, art, overlay) == (sectors, cyl, extra)
                and (art, staged, loaded) == (bg+mask, sectors*SECTOR_BYTES, extra*SECTOR_BYTES),
                f'room {n} loader record')
        start = cyl*CYLINDER_BYTES
        transfer(start, art, staged, f'room {n} art', 'entry')
        if overlay:
            transfer(start+staged, overlay, loaded, f'room {n} overlay', 'room')
        largest = max(largest, loaded)
    require(largest == slot, 'overlay reservation mismatch')
    spans = list(partition(rows, 0, DISK_BYTES, 'FDD'))
    for r in spans:
        if r['owner'] in ('unassigned', 'padding'):
            require(not any(disk[r['start']:r['end']]), f"nonzero disk gap at {r['start']}")
    return spans


def report(root, log):
    build = root / 'build'
    rom = (build / 'prototype.rom').read_bytes()
    scene = (build / 'scene.inc').read_text()
    disk = (root / 'prince.fdd').read_bytes()
    with (build / 'phases.fdd').open('rb') as f:
        preload = f.read(4*32768)
    ram, limit = ram_map((build / 'prototype.lst').read_text(), scene, rom)
    banks = edd_map(log, scene, preload)
    slot = next(r['size'] for b in banks.values() for r in b['regions'] if r['owner'] == 'room overlay')
    spans = disk_map(disk, rom, preload, scene, log, slot)
    digest = hashlib.sha256(disk).hexdigest()
    stack = next(r['size'] for r in ram if r['owner'] == 'stack')
    measured = 28 if digest == '8038af044bef9fd2acd5b336d63f57079a10694912a7d0f01c75048e46064f0d' else None
    require(measured is None or measured <= stack, 'AUD03 stack overflow')
    return dict(sha256=digest, rom=len(rom), limit=limit, headroom=limit-len(rom),
                stack_reserve=stack, aud03_observed_depth=measured, ram=ram, edd=banks,
                sector_bytes=SECTOR_BYTES, cylinder_bytes=CYLINDER_BYTES, fdd=spans,
                transferred=sum(r['size'] for r in spans if r['owner'] != 'unassigned'))


if __name__ == '__main__':
    print(json.dumps(report(ROOT, Path(sys.argv[1]).read_text()), indent=2))
