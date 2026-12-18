"""Boot the disk and check fatal spikes and a guard strike with no sword."""
import re
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import msgpack


def run(port, scenario):
    deadline = time.monotonic() + 5
    while True:
        try:
            sock = socket.create_connection(('127.0.0.1', port), timeout=1)
            break
        except OSError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(.025)
    sock.settimeout(20)
    listing = Path('build/prototype.lst').read_text()
    labels = {name: int(addr, 16) for addr, name in re.findall(
        r'^([0-9a-f]{4})\s+(?:[0-9a-f]{2}\s+)+[^\n]*?\b(\w+):', listing, re.M | re.I)}

    with sock, sock.makefile('rb') as stream:
        def cmd(number, **data):
            payload = msgpack.packb({'cmd': number, 'data': data})
            sock.sendall(struct.pack('<I', len(payload)) + payload)
            size, = struct.unpack('<I', stream.read(4))
            reply = msgpack.unpackb(stream.read(size))
            assert reply['ok'], reply
            return reply.get('data', {})

        def frames(count):
            cmd(50, maxFrames=count, maxCycles=0, haltExit=False)

        def write(name, *data):
            cmd(42, addr=labels[name], data=data)

        def read(name):
            return cmd(93, addr=labels[name], len=1)['data'][0]

        def set_room(number, row, x):
            # Stage the adjacent room; real keyboard input loads the target's
            # art, terrain and actors through the normal room transition.
            addr = int(re.search(rf'walk_room_{number}:\s*\n([0-9a-f]{{4}})', listing, re.I)[1], 16)
            write('walk_room', addr & 255, addr >> 8)
            write('world_row', row)
            write('world_band_base', 181 - 82*row)
            write('placement_dx', (x - 159) % 256)
            write('walk_direction', 4)
            frames(12)

        def until(predicate, limit, failure):
            for _ in range(limit):
                frames(1)
                if predicate():
                    return
            raise AssertionError(failure)

        def hold(key, predicate, limit, failure):
            cmd(47, scancode=key, action=1)
            try:
                until(predicate, limit, failure)
            finally:
                cmd(47, scancode=key, action=0)

        def room():
            addr = int.from_bytes(bytes(cmd(93, addr=labels['walk_room'], len=2)['data']), 'little')
            return cmd(93, addr=addr + 18, len=1)['data'][0]

        cmd(2)
        frames(140)
        cmd(6)
        frames(400)
        try:
            if scenario == 'guard':
                set_room(2, 1, 235)
                hold(39, lambda: room() == 3, 80, 'could not enter guard room')
                frames(50)
                write('placement_dx', (174 - 159) % 256)
                until(lambda: read('world_life') != 3, 150, 'guard did not strike')
                assert read('world_life') == 0, 'first unarmed strike was not lethal'
            elif scenario == 'spikes':
                # Room 6, column 3: open shaft down two tiers onto spikes.
                set_room(6, 0, 68)
                assert read('world_life') == 3
                hold(39, lambda: read('world_row') == 2, 140, 'did not land in shaft')
                until(lambda: read('world_state') != 4, 45, 'fall did not finish')
                assert read('world_life') == 0, (
                    f'active spikes did not kill a full-health Prince (x={((read("placement_dx") + 159) % 256)}, '
                    f'hazard={read("world_last_hazard_tile")}, hp={read("world_life")})')
            else:
                # Stage already standing safely on the trap after a careful
                # step (including that step's last-contact marker).
                set_room(19, 1, 138)
                write('world_last_hazard_room', 19)
                write('world_last_hazard_tile', 15)
                hold(38, lambda: read('world_state') == 3, 35, 'did not jump over the trap')
                until(lambda: read('world_state') != 3, 140, 'jump did not finish')
                assert read('world_life') == 0, 'landing on the same active trap was ignored'
        finally:
            cmd(4)


if __name__ == '__main__':
    boot = sys.argv[1] if len(sys.argv) > 1 else '/usr/share/v6emul/boot/boots.bin'
    for scenario in ('guard', 'spikes', 'same-tile landing'):
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            port = listener.getsockname()[1]
        with subprocess.Popen(['v6emul', '--boot-rom', boot, '-fdd', 'prince.fdd',
                               '--fdd-autoboot', '--serve', '--tcp-port', str(port)],
                              stdout=subprocess.DEVNULL) as proc:
            try:
                run(port, scenario)
            finally:
                if proc.poll() is None:
                    proc.terminate()
        print(f'{scenario}: lethal hit at full health: OK')
