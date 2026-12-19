"""Compare baseline disks with the same emulator scenarios and paired listings.

This is bounded M0 diagnostic tooling for issue #32.  It runs the stock
cold-boot prelude and the ``tests/room_entry.py`` room 21 -> 5 seam on an
isolated copy of a built disk.  It never writes result state: the room
scenario uses only ``room_entry.py``'s documented initial-state staging and
restores it.  Output is JSON without timestamps or paths so two runs of the
same build can be compared byte-for-byte.
"""
import argparse
import hashlib
import importlib.util
import json
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import msgpack

REPO = Path(__file__).resolve().parent.parent
CYLINDER_BYTES = 2 * 5 * 1024
ROM_LOAD_ADDR = 0x0100
DEFAULT_BOOT = '/usr/share/v6emul/boot/boots.bin'


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def load_room_entry():
    path = REPO / 'tests' / 'room_entry.py'
    spec = importlib.util.spec_from_file_location('baseline_room_entry', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_pairing(root):
    """Verify the listing bytes and ROM are paired with the tested disk."""
    listing_path = root / 'build' / 'prototype.lst'
    rom_path = root / 'build' / 'prototype.rom'
    disk_path = root / 'prince.fdd'
    disk = disk_path.read_bytes()
    rom = rom_path.read_bytes()
    listing_bytes = listing_path.read_bytes()
    listing = listing_bytes.decode()
    if len(disk) != 819200:
        raise SystemExit(f'{disk_path}: expected 819200 bytes, got {len(disk)}')
    if disk[CYLINDER_BYTES:CYLINDER_BYTES + len(rom)] != rom:
        raise SystemExit(f'{root}: build/prototype.rom is not the disk code image')
    checked_lines = checked_bytes = 0
    for line in listing.splitlines():
        match = re.match(r'^([0-9a-f]{4})\s+((?:[0-9a-f]{2} )+)', line, re.I)
        if not match:
            continue
        address = int(match[1], 16)
        values = bytes(int(token, 16) for token in match[2].split())
        offset = address - ROM_LOAD_ADDR
        if offset < 0 or offset + len(values) > len(rom):
            continue
        if rom[offset:offset + len(values)] != values:
            raise SystemExit(
                f'{root}: listing bytes at {address:04X} disagree with prototype.rom')
        checked_lines += 1
        checked_bytes += len(values)
    if not checked_lines:
        raise SystemExit(f'{root}: no listing byte lines verified')
    return {
        'disk': {'bytes': len(disk), 'sha256': sha256(disk)},
        'listing': {
            'bytes': len(listing_bytes), 'sha256': sha256(listing_bytes),
            'verified_lines': checked_lines, 'verified_bytes': checked_bytes,
        },
        'rom': {'bytes': len(rom), 'sha256': sha256(rom)},
    }


def parse_labels(listing):
    labels = {name: int(addr, 16) for addr, name in re.findall(
        r'^\s*([0-9a-f]{4})\s+(?:[0-9a-f]{2}\s+)+[^\n]*?\b(\w+):',
        listing, re.M | re.I)}
    lines = listing.splitlines()

    def symbol(name):
        if name in labels:
            return labels[name]
        marker = re.compile(rf'^\s*(?:\d+\s+)?{re.escape(name)}:\s*$')
        for index, line in enumerate(lines):
            if not marker.match(line):
                continue
            for follow in lines[index + 1:index + 5]:
                match = re.match(r'^([0-9a-f]{4})\s', follow, re.I)
                if match:
                    return int(match[1], 16)
        raise KeyError(name)

    return labels, symbol


class Emulator:
    def __init__(self, disk_path, boot_path):
        self.temp = tempfile.TemporaryDirectory(prefix='vector-baseline-')
        self.disk = Path(self.temp.name) / 'prince.fdd'
        shutil.copyfile(disk_path, self.disk)
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            self.port = listener.getsockname()[1]
        self.proc = subprocess.Popen(
            ['v6emul', '--boot-rom', str(boot_path), '-fdd', str(self.disk),
             '--fdd-autoboot', '--serve', '--tcp-port', str(self.port),
             '--frame-mode', 'borderless'],
            stdout=subprocess.DEVNULL)
        self.sock = self.stream = None
        try:
            deadline = time.monotonic() + 5
            while True:
                try:
                    self.sock = socket.create_connection(
                        ('127.0.0.1', self.port), timeout=1)
                    break
                except OSError:
                    if self.proc.poll() is not None or time.monotonic() >= deadline:
                        raise
                    time.sleep(.025)
            self.sock.settimeout(30)
            self.stream = self.sock.makefile('rb')
        except Exception:
            self.close()
            raise

    def cmd(self, number, **data):
        payload = msgpack.packb({'cmd': number, 'data': data})
        self.sock.sendall(struct.pack('<I', len(payload)) + payload)
        size, = struct.unpack('<I', self.stream.read(4))
        reply = msgpack.unpackb(self.stream.read(size))
        if not reply['ok']:
            raise AssertionError(reply)
        return reply.get('data', {})

    def read(self, address, size=1):
        return bytes(self.cmd(93, addr=address, len=size)['data'])

    def frame(self):
        data = self.cmd(-3)
        width, height, pixels = data['width'], data['height'], data['pixels']
        if len(pixels) != width * height * 4:
            raise AssertionError((len(pixels), width, height))
        black = not (any(pixels[0::4]) or any(pixels[1::4]) or any(pixels[2::4]))
        return black, sha256(pixels)

    def close(self):
        if self.stream is not None:
            try:
                self.cmd(4)
            except Exception:
                pass
            try:
                self.stream.close()
            except Exception:
                pass
        if self.sock is not None:
            try:
                self.sock.close()
            except Exception:
                pass
        try:
            self.proc.wait(timeout=5)
        except Exception:
            if self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=5)
                except Exception:
                    self.proc.kill()
                    self.proc.wait()
        self.temp.cleanup()


def boot_prelude(emu):
    emu.cmd(2)
    emu.cmd(50, maxFrames=140, maxCycles=0, haltExit=False)
    emu.cmd(6)
    emu.cmd(50, maxFrames=400, maxCycles=0, haltExit=False)


def cold_scenario(root, boot, labels, symbol):
    emu = Emulator(root / 'prince.fdd', boot)
    try:
        emu.cmd(2)
        emu.cmd(50, maxFrames=140, maxCycles=0, haltExit=False)
        emu.cmd(6)
        frame = 0
        first_visible = None
        changes = []
        previous = None
        final_black = final_digest = None
        for _ in range(400):
            emu.cmd(50, maxFrames=1, maxCycles=0, haltExit=False)
            frame += 1
            black, digest = emu.frame()
            if not black and first_visible is None:
                first_visible = frame
            if digest != previous:
                changes.append(frame)
                previous = digest
            final_black, final_digest = black, digest
        room_ptr = int.from_bytes(emu.read(symbol('walk_room'), 2), 'little')
        room1 = symbol('walk_room_1')
        room = emu.read(room_ptr + 18)[0] if room_ptr else None
        life = emu.read(labels['world_life'])[0]
        state = emu.read(labels['world_state'])[0]
        if room != 1 or room_ptr != room1 or life != 3 or state != 0:
            raise AssertionError((room, hex(room_ptr), hex(room1), life, state))
        return {
            'frames': frame,
            'first_visible_frame': first_visible,
            'last_visible_change_frame': changes[-1] if changes else None,
            'visible_change_count': len(changes),
            'final_black': final_black,
            'initial_frame_sha256': final_digest,
            'room': room,
            'life': life,
            'state': state,
        }
    finally:
        emu.close()


def room_scenario(root, boot, labels, symbol):
    emu = Emulator(root / 'prince.fdd', boot)
    try:
        boot_prelude(emu)
        room = int.from_bytes(emu.read(symbol('walk_room'), 2), 'little')
        if room != symbol('walk_room_1') or emu.read(labels['world_life'])[0] != 3:
            raise AssertionError('cold boot prelude did not reach room 1')
        pointer_to_room = {symbol(f'walk_room_{number}'): number
                           for number in range(1, 25)}
        frame = 0
        previous_pointer = int.from_bytes(emu.read(symbol('walk_room'), 2), 'little')
        pointer_changes = []
        black_runs = []
        current_black = None
        post_black_visible = []
        previous_black = None
        digest = None

        def capture_frames(count):
            nonlocal frame, previous_pointer, current_black, previous_black, digest
            for _ in range(count):
                emu.cmd(50, maxFrames=1, maxCycles=0, haltExit=False)
                frame += 1
                black, digest = emu.frame()
                pointer = int.from_bytes(emu.read(symbol('walk_room'), 2), 'little')
                if pointer != previous_pointer:
                    pointer_changes.append({
                        'frame': frame,
                        'from': pointer_to_room.get(previous_pointer),
                        'to': pointer_to_room.get(pointer),
                    })
                    previous_pointer = pointer
                if black:
                    if current_black is None:
                        current_black = frame
                elif current_black is not None:
                    black_runs.append({
                        'start': current_black, 'end': frame - 1,
                        'frames': frame - current_black,
                    })
                    current_black = None
                if previous_black and not black:
                    post_black_visible.append({
                        'frame': frame, 'sha256': digest,
                        'room': pointer_to_room.get(pointer),
                    })
                previous_black = black

        room_entry = load_room_entry()
        try:
            room_entry.enter_room_5(emu.cmd, capture_frames, labels,
                                    (root / 'build' / 'prototype.lst').read_text())
        finally:
            if current_black is not None:
                black_runs.append({
                    'start': current_black, 'end': frame,
                    'frames': frame - current_black + 1,
                })
            emu.cmd(47, scancode=38, action=0)
            emu.cmd(47, scancode=39, action=0)
        final_pointer = int.from_bytes(emu.read(symbol('walk_room'), 2), 'little')
        final_room = pointer_to_room.get(final_pointer)
        life = emu.read(labels['world_life'])[0]
        state = emu.read(labels['world_state'])[0]
        if final_room != 5 or life != 3 or state != 0:
            raise AssertionError((final_room, life, state))
        # The final black run is the room 21 -> 5 transition; the first is
        # room_entry's restart staging into room 21.
        if len(black_runs) < 2:
            raise AssertionError(f'expected restart and transition blackouts: {black_runs}')
        transition = black_runs[-1]
        first_visible = next((item for item in post_black_visible
                              if item['frame'] == transition['end'] + 1), None)
        return {
            'frames': frame,
            'pointer_changes': pointer_changes,
            'black_runs': black_runs,
            'transition': {
                'blackout': transition,
                'first_visible': first_visible,
            },
            'final_room': final_room,
            'life': life,
            'state': state,
            'final_frame_sha256': digest,
            'final_frame_black': previous_black,
        }
    finally:
        emu.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path,
                        help='build root with prince.fdd and build/prototype.{rom,lst}')
    parser.add_argument('--scenario', choices=('cold', 'room', 'all'), default='all')
    parser.add_argument('--boot', type=Path, default=Path(DEFAULT_BOOT))
    args = parser.parse_args()
    root = args.root.resolve()
    identity = check_pairing(root)
    listing = (root / 'build' / 'prototype.lst').read_text()
    labels, symbol = parse_labels(listing)
    boot_bytes = args.boot.read_bytes()
    emulator_version = subprocess.run(['v6emul', '--version'], capture_output=True,
                                      text=True, check=True).stdout.strip()
    report = {
        **identity,
        'boot_rom': {'sha256': sha256(boot_bytes)},
        'emulator': {'version': emulator_version},
    }
    if args.scenario in ('cold', 'all'):
        report['cold_boot'] = cold_scenario(root, args.boot, labels, symbol)
    if args.scenario in ('room', 'all'):
        report['room_21_to_5'] = room_scenario(root, args.boot, labels, symbol)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
