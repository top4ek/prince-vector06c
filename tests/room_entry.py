"""Stage emulator scenarios with the room's real disk assets and overlay."""
import re


def restart_at(cmd, frames, listing, room, row, x, direction):
    """Set only the reset routine's starting coordinates, then restore them."""
    reset = listing.split('world_motion_reset:', 1)[1]
    saved = []
    try:
        for operand, value, size in (('world_start_row', row, 1),
                                     ('world_start_direction', direction, 1),
                                     ('walk_start_room', room, 2),
                                     ('walk_initial_dx', (x - 159) % 256, 1)):
            match = re.search(rf'^([0-9a-f]{{4}}) .*?,{operand}\b', reset, re.M | re.I)
            addr = int(match[1], 16) + 1
            saved.append((addr, cmd(93, addr=addr, len=size)['data']))
            cmd(42, addr=addr, data=list(value.to_bytes(size, 'little')))
        restart = re.search(r'^([0-9a-f]{4}) .*?\bwalk_restart:', listing, re.M | re.I)
        cmd(42, addr=int(restart[1], 16), data=[1])
        frames(70)
    finally:
        for addr, data in saved:
            cmd(42, addr=addr, data=list(data))


def enter_room_5(cmd, frames, labels, listing):
    def pointer(number):
        match = re.search(rf'walk_room_{number}:\s*\n([0-9a-f]{{4}})', listing, re.I)
        return int(match[1], 16)

    def read(name, size=1):
        return int.from_bytes(cmd(93, addr=labels[name], len=size)['data'], 'little')

    restart_at(cmd, frames, listing, pointer(21), 0, 235, 4)
    target = pointer(5)
    cmd(47, scancode=39, action=1)
    try:
        for _ in range(60):
            frames(1)
            if read('world_state') == 2:
                break
        cmd(47, scancode=38, action=1)
        frames(4)
        cmd(47, scancode=38, action=0)
        for _ in range(180):
            frames(1)
            if read('walk_room', 2) == target:
                break
        else:
            raise AssertionError('Prince did not enter room 5')
    finally:
        cmd(47, scancode=39, action=0)
    # Include the disk transition, running jump and landing recovery.
    for _ in range(180):
        frames(1)
        if read('world_state') == 0:
            break
    else:
        raise AssertionError('Prince did not settle in room 5')
    assert read('world_life') == 3, 'the doorway crossing fell to death'
    frames(30)
