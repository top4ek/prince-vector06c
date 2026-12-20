"""Measure the game's stack high-water mark through the built boot disk.

The tool attaches the v6emul debugger before the cold boot, installs a Lua
script that observes every executed instruction, and replays the heaviest
scenarios used by the acceptance checks: cold boot, the room 21 -> 5 load,
repeated hanging, and an unarmed guard encounter. It reports the lowest
normal SP and the lowest SP during the intentional world_mask stack
relocation, together with the steady SP returned at the main-loop HLT.

Run from the repository root after building:

    xvfb-run -a python -m tools.measure_stack --output build/stack.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, Sequence

from . import replay
from .replay import (
    DEFAULT_BOOT_ROM,
    DEFAULT_DISK,
    DEFAULT_EMULATOR,
    DEFAULT_LISTING,
    ReplayError,
    Listing,
)

STACK_TOP = 0x8000
STACK_RESERVE_START = 0x7F00
MASK_SIZE = 0x2000

LEFT, UP, RIGHT, DOWN, SHIFT = 37, 38, 39, 40, 160
LEFT_DIR, RIGHT_DIR = 1, 4
SYMBOL_RE = re.compile(
    r'^\s*([0-9a-f]{4})\s+(?:[0-9a-f]{2}\s+)+[^\n]*?\b(\w+):',
    re.M | re.I,
)

MEASURE_SCRIPT = """\
local sp = GetSP()
if sp >= 1 and sp <= 0x8000 then
  local pc = GetPC()
  local changed = false
  if pc >= {reloc_start} and pc < {reloc_end} and sp <= {mask_end} then
    if _rmin == nil or sp < _rmin then _rmin = sp; _rpc = pc; changed = true end
  else
    if _nmin == nil or sp < _nmin then _nmin = sp; _npc = pc; changed = true end
  end
  if changed then
    DrawText(1, string.format("%04X;%04X;%04X;%04X",
      _nmin or 0, _npc or 0, _rmin or 0, _rpc or 0), 0, 0)
  end
end
"""

RESET_SCRIPT = """\
_nmin = 0x8001
_rmin = 0x5D01
_npc = 0
_rpc = 0
"""


def _parse_min_text(text: str) -> dict[str, int | None]:
    parts = text.split(';')
    if len(parts) != 4:
        raise ReplayError(f'invalid stack overlay text: {text!r}')
    try:
        nmin, npc, rmin, rpc = (int(part, 16) for part in parts)
    except ValueError as exc:
        raise ReplayError(f'invalid stack overlay text: {text!r}') from exc
    return {
        'normal_min_sp': nmin if nmin <= STACK_TOP else None,
        'normal_pc': npc if nmin <= STACK_TOP else None,
        'relocated_min_sp': rmin if rmin <= 0xFFFF and rmin != 0x5D01 else None,
        'relocated_pc': rpc if rmin <= 0xFFFF and rmin != 0x5D01 else None,
    }


class StackDriver:
    """Frame-stepped driver that keeps the Lua stack observer executing."""

    def __init__(self, session: replay.ReplaySession, listing: Listing,
                 listing_text: str, measure_id: int, reset_id: int,
                 measure_path: str):
        self.session = session
        self.listing = listing
        self.listing_text = listing_text
        self.measure_id = measure_id
        self.reset_id = reset_id
        self.measure_path = measure_path
        self.labels = {name: int(addr, 16)
                       for addr, name in SYMBOL_RE.findall(listing_text)}
        self.frames_stepped = 0

    def cmd(self, number: int, **data: Any) -> dict[str, Any]:
        return self.session.request(number, **data)

    def frames(self, count: int) -> None:
        for _ in range(count):
            self.session.request(8)
            self.frames_stepped += 1

    def key(self, scancode: int, down: bool = True) -> None:
        self.cmd(47, scancode=scancode, action=int(down))

    def read(self, name: str, size: int = 1) -> int:
        address = self.labels.get(name)
        if address is None:
            address = self.listing.address(name)
        raw = self.session.request(93, addr=address, len=size)['data']
        return int.from_bytes(bytes(raw), 'little')

    def write(self, name: str, data: Sequence[int]) -> None:
        address = self.labels.get(name)
        if address is None:
            address = self.listing.address(name)
        self.cmd(42, addr=address, data=list(data))

    def room(self) -> int:
        pointer = self.read('walk_room', 2)
        raw = self.cmd(93, addr=pointer + 18, len=1)['data']
        return int(raw[0])

    def reset_measurement(self) -> None:
        # Remove the retained overlay before the next phase so an identical
        # minimum text still publishes as an update.
        for active in (False, True):
            self.cmd(105, scriptId=self.measure_id,
                     name='stack-measure', path=self.measure_path,
                     active=active)
        self.cmd(107, scriptId=self.reset_id)
        self.frames_stepped = 0

    def read_minimum(self) -> dict[str, int | None]:
        reply = self.cmd(110)
        overlays = reply.get('overlays', [])
        for overlay in overlays:
            if (overlay.get('scriptId') == self.measure_id
                    and overlay.get('itemId') == 1
                    and overlay.get('type') == 'text'):
                return _parse_min_text(str(overlay.get('text', '')))
        raise ReplayError('stack overlay was not published')

    def wait_for_hlt(self, limit: int = 80) -> tuple[int, int]:
        hlt = self.listing.address('pace_wait') + 1
        for _ in range(limit):
            regs = self.cmd(11)
            if regs.get('pc') == hlt:
                return int(regs['sp']), int(regs['pc'])
            self.session.run_frames(1)
        raise ReplayError(
            f'game did not reach main-loop HLT 0x{hlt:04X}')

    def fast_boot_game(self) -> None:
        self.session.request(6)
        self.session.run_frames(400)

    def fast_boot_rom(self) -> None:
        self.session.request(5)
        self.session.run_frames(140)
        self.session.request(6)
        self.session.run_frames(400)


def _stack_script(listing: Listing) -> str:
    mask_end = listing.address('dirty_now')
    reloc_start = listing.address('world_load_mask')
    reloc_end = listing.address('world_decode_mask_col')
    return MEASURE_SCRIPT.format(
        reloc_start=reloc_start,
        reloc_end=reloc_end,
        mask_end=mask_end,
    )


def _install_scripts(session: replay.ReplaySession, listing: Listing,
                     workdir: Path) -> tuple[int, int, str]:
    measure_path = workdir / 'measure.lua'
    reset_path = workdir / 'reset.lua'
    measure_path.write_text(_stack_script(listing), encoding='utf-8')
    reset_path.write_text(RESET_SCRIPT, encoding='utf-8')
    session.request(51, data=True)
    measure = session.request(
        84, name='stack-measure', path=str(measure_path), active=True)
    reset = session.request(
        84, name='stack-reset', path=str(reset_path), active=False)
    return (int(measure['script']['scriptId']),
            int(reset['script']['scriptId']),
            str(measure_path))


def _stage_hang(driver: StackDriver) -> None:
    room_label = driver.listing.address('walk_room_2')
    driver.write('walk_room', (room_label & 0xFF, room_label >> 8))
    driver.write('world_row', (1,))
    band = driver.listing.address('world_band_table')
    raw = driver.cmd(93, addr=band + 1, len=1)['data'][0]
    driver.write('world_band_base', (raw,))
    driver.write('placement_dx', ((14 - 159) & 0xFF,))
    driver.write('walk_direction', (LEFT_DIR,))
    driver.frames(12)


def _wait_for_state(driver: StackDriver, predicate, limit: int,
                    message: str) -> None:
    for _ in range(limit):
        driver.frames(1)
        if predicate():
            return
    raise ReplayError(message)


def scenario_cold_boot(driver: StackDriver) -> dict[str, Any]:
    driver.reset_measurement()
    driver.cmd(5)
    driver.frames(140)
    driver.cmd(6)
    driver.frames(400)
    result = driver.read_minimum()
    steady_sp, steady_pc = driver.wait_for_hlt()
    if driver.read('world_life') != 3 or driver.room() != 1:
        raise ReplayError('cold boot did not reach room 1 at full health')
    result.update(steady_sp=steady_sp, steady_pc=steady_pc)
    return result


def scenario_room_transition(driver: StackDriver) -> dict[str, Any]:
    from tests.room_entry import enter_room_5

    driver.fast_boot_rom()
    driver.reset_measurement()
    enter_room_5(driver.cmd, driver.frames, driver.labels, driver.listing_text)
    result = driver.read_minimum()
    steady_sp, steady_pc = driver.wait_for_hlt()
    if driver.room() != 5 or driver.read('world_life') != 3:
        raise ReplayError('room 21 -> 5 transition did not settle healthy')
    result.update(steady_sp=steady_sp, steady_pc=steady_pc)
    return result


def scenario_repeated_hang(driver: StackDriver) -> dict[str, Any]:
    driver.fast_boot_game()
    driver.reset_measurement()

    # Sustained Shift-held hang at the room 2 -> 6 seam, release, then three
    # grab / pull-up cycles. Only the staged starting coordinates are written;
    # the grab and pull-up come from real key edges.
    _stage_hang(driver)
    driver.key(SHIFT)
    driver.key(UP)
    try:
        _wait_for_state(driver, lambda: driver.read('world_state') == 5,
                        150, 'Up did not produce the seam hang')
    finally:
        driver.key(UP, False)
    for _ in range(5):
        driver.frames(20)
        if driver.read('world_state') != 5:
            raise ReplayError('the Shift-held hang ended early')
    driver.key(SHIFT, False)
    _wait_for_state(
        driver,
        lambda: driver.read('world_state') == 0,
        180, 'releasing Shift did not settle after the hang')
    sustained_sp, sustained_pc = driver.wait_for_hlt()

    cycle_steady: list[int] = []
    for cycle in range(3):
        driver.fast_boot_game()
        _stage_hang(driver)
        driver.key(SHIFT)
        driver.key(UP)
        try:
            _wait_for_state(driver, lambda: driver.read('world_state') == 5,
                            150, f'cycle {cycle}: no hang')
        finally:
            driver.key(UP, False)
        driver.frames(8)
        driver.key(UP)
        try:
            _wait_for_state(
                driver,
                lambda: (driver.read('world_state') == 0
                         and driver.read('world_row') == 0),
                300, f'cycle {cycle}: no pull-up')
        finally:
            driver.key(UP, False)
            driver.key(SHIFT, False)
        if driver.read('world_life') != 3:
            raise ReplayError(f'cycle {cycle}: hanging lost health')
        sp, _ = driver.wait_for_hlt()
        cycle_steady.append(sp)

    result = driver.read_minimum()
    if result['normal_min_sp'] is None:
        raise ReplayError('repeated hang produced no stack samples')
    result.update(
        steady_sp=sustained_sp,
        cycle_steady_sp=cycle_steady,
        steady_pc=sustained_pc,
    )
    return result


def scenario_guard_encounter(driver: StackDriver) -> dict[str, Any]:
    driver.fast_boot_game()
    driver.reset_measurement()

    # Same staged approach as tests.test_world_hazards: enter room 3 through
    # the real doorway and let its guard deliver the first unarmed strike.
    room_label = driver.listing.address('walk_room_2')
    driver.write('walk_room', (room_label & 0xFF, room_label >> 8))
    driver.write('world_row', (1,))
    band = driver.listing.address('world_band_table')
    raw = driver.cmd(93, addr=band + 1, len=1)['data'][0]
    driver.write('world_band_base', (raw,))
    driver.write('placement_dx', ((235 - 159) & 0xFF,))
    driver.write('walk_direction', (RIGHT_DIR,))
    driver.frames(12)

    driver.key(RIGHT)
    try:
        _wait_for_state(driver, lambda: driver.room() == 3,
                        80, 'could not enter guard room')
    finally:
        driver.key(RIGHT, False)
    driver.frames(50)
    driver.write('placement_dx', ((174 - 159) & 0xFF,))
    _wait_for_state(
        driver,
        lambda: driver.read('world_life') != 3,
        150, 'guard did not strike')
    if driver.read('world_life') != 0:
        raise ReplayError('first unarmed guard strike was not lethal')
    driver.frames(2)
    result = driver.read_minimum()
    steady_sp, steady_pc = driver.wait_for_hlt()
    result.update(steady_sp=steady_sp, steady_pc=steady_pc)
    return result


def scenario_hang_release(driver: StackDriver) -> dict[str, Any]:
    """Three consecutive drops onto the same floor, without resetting SP."""
    from tests.room_entry import restart_at
    from tests.test_world_ledge import LEFT_GRAB_X, LOWER_BOX, crop, differences

    driver.fast_boot_game()
    restart_at(driver.cmd, driver.session.run_frames, driver.listing_text,
               driver.listing.address('walk_room_9'), 1, LEFT_GRAB_X, LEFT_DIR)
    driver.session.run_frames(100)
    driver.reset_measurement()
    hlt = driver.listing.address('pace_wait') + 1
    cycles = []
    pixels = crop(driver.cmd(-3), LOWER_BOX)
    changes = []

    def step():
        nonlocal pixels
        driver.frames(1)
        current = crop(driver.cmd(-3), LOWER_BOX)
        if current != pixels:
            changes.append(driver.frames_stepped)
            pixels = current

    def boundary(state):
        for _ in range(80):
            regs = driver.cmd(11)
            if regs['pc'] == hlt:
                break
            step()
        else:
            raise ReplayError('missing steady HLT')
        actual = (driver.room(), driver.read('world_row'), driver.read('world_life'),
                  driver.read('world_state'), regs['sp'])
        if actual != (9, 1, 3, state, STACK_TOP):
            raise ReplayError(f'cycle {len(cycles)+1}, expected state {state} at HLT: {actual}')
        return dict(frame=driver.frames_stepped, sp=regs['sp'],
                    x=(159 + driver.read('placement_dx')) % 256)

    def advance_to(state):
        for _ in range(180):
            step()
            if driver.read('world_state') == state:
                return driver.frames_stepped
        raise ReplayError(f'cycle {len(cycles)+1}: missing state {state}')

    before = boundary(0)
    for _ in range(3):
        standing = pixels
        changes = []
        driver.key(SHIFT)
        driver.key(UP)
        try:
            try:
                grab = advance_to(5)
            finally:
                driver.key(UP, False)
            for _ in range(40):
                step()
            contact = boundary(5)
            hanging = pixels
        finally:
            driver.key(SHIFT, False)
        # The floor is directly under the ledge; release can settle in one tick.
        idle = advance_to(0)
        for _ in range(20):
            step()
        after = boundary(0)
        if min(differences(standing, hanging), differences(hanging, pixels)) <= 300:
            raise ReplayError('missing visible hang or recovery')
        cycles.append(dict(before=before, grab=grab, release=contact,
                           idle=idle, after=after, visible_changes=changes))
        before = after
    result = driver.read_minimum()
    if result['normal_min_sp'] is None or result['normal_min_sp'] < STACK_RESERVE_START:
        raise ReplayError(f'invalid action stack minimum: {result}')
    return dict(result, steady_sp=before['sp'], cycles=cycles)


SCENARIOS = {
    'cold_boot': scenario_cold_boot,
    'room_transition': scenario_room_transition,
    'repeated_hang': scenario_repeated_hang,
    'hang_release': scenario_hang_release,
    'guard_encounter': scenario_guard_encounter,
}


def _requested_session_info(session: replay.ReplaySession) -> dict[str, Any]:
    info = session.server_info
    capabilities = info.get('capabilities')
    if not isinstance(capabilities, dict) or not capabilities.get('debugger'):
        raise ReplayError('v6emul debugger capability is unavailable')
    commands = info.get('commands')
    if not isinstance(commands, list):
        raise ReplayError('v6emul did not advertise its commands')
    required = {-5, 2, 4, 5, 6, 8, 11, 20, 42, 47, 50, 51, 84,
                93, 105, 107, 110}
    missing = sorted(required - {value for value in commands
                                 if isinstance(value, int)})
    if missing:
        raise ReplayError(
            'v6emul IPC is missing required command(s): '
            + ', '.join(str(value) for value in missing))
    return info


def run_measurement(
        *,
        disk: str = str(DEFAULT_DISK),
        boot_rom: str = DEFAULT_BOOT_ROM,
        listing: str = str(DEFAULT_LISTING),
        emulator: str = DEFAULT_EMULATOR,
        scenarios: Sequence[str] = tuple(SCENARIOS),
        timeout: float = replay.DEFAULT_TIMEOUT,
        connect_timeout: float = replay.DEFAULT_CONNECT_TIMEOUT) -> dict[str, Any]:
    listing_path = Path(listing)
    try:
        listing_text = listing_path.read_text(encoding='utf-8')
    except OSError as exc:
        raise ReplayError(f'listing not found: {listing}') from exc
    listing_table = Listing(listing_text, source=str(listing_path))
    disk_info = replay._file_info(disk, 'disk image')
    boot_info = replay._file_info(boot_rom, 'boot ROM')
    listing_info = replay._file_info(listing_path, 'listing')
    version_output = replay._emulator_version(emulator)
    results: dict[str, Any] = {}
    with tempfile.TemporaryDirectory(prefix='stack-measure-') as temp:
        workdir = Path(temp)
        with replay.launch_session(
                boot_rom=boot_rom, disk=disk, emulator=emulator,
                timeout=timeout, connect_timeout=connect_timeout) as session:
            info = _requested_session_info(session)
            session.request(2)
            measure_id, reset_id, measure_path = _install_scripts(
                session, listing_table, workdir)
            driver = StackDriver(
                session, listing_table, listing_text,
                measure_id, reset_id, measure_path)
            # Boot once from the ROM so later scenarios can use the resident
            # game image; the cold-boot scenario performs its own reset.
            driver.fast_boot_rom()
            if driver.room() != 1 or driver.read('world_life') != 3:
                raise ReplayError('initial boot did not reach room 1')
            for name in scenarios:
                if name not in SCENARIOS:
                    raise ReplayError(f'unknown scenario: {name}')
                result = SCENARIOS[name](driver)
                results[name] = _summarize(name, result, driver)
    return {
        'schema': 1,
        'provenance': {
            'disk': disk_info,
            'boot_rom': boot_info,
            'listing': listing_info,
            'emulator': {
                'binary': emulator,
                'version': info.get('emulatorVersion') or version_output,
                'protocol_version': info.get('protocolVersion'),
            },
            'stack_top': STACK_TOP,
            'stack_reserve_start': STACK_RESERVE_START,
            'mask_start': listing_table.address('dirty_now') - MASK_SIZE,
            'mask_end': listing_table.address('dirty_now'),
            'relocation_code': [
                listing_table.address('world_load_mask'),
                listing_table.address('world_decode_mask_col'),
            ],
            'method': (
                'Lua per-instruction observer attached before the boot; '
                'command 8 executes each measured frame with debug callbacks; '
                'minimum SP is read from the retained overlay. Steady SP is '
                'read at the main-loop HLT after command-50 frame stepping.'
            ),
        },
        'scenarios': results,
    }


def _summarize(name: str, result: dict[str, Any],
               driver: StackDriver) -> dict[str, Any]:
    normal_min = result['normal_min_sp']
    reloc_min = result['relocated_min_sp']
    if normal_min is None:
        raise ReplayError(f'{name}: no normal stack samples')
    normal_depth = STACK_TOP - normal_min
    margin = normal_min - STACK_RESERVE_START
    entry: dict[str, Any] = {
        'normal_min_sp': normal_min,
        'normal_min_sp_hex': f'0x{normal_min:04X}',
        'normal_depth_bytes': normal_depth,
        'margin_to_reserve_bytes': margin,
        'normal_pc': result.get('normal_pc'),
        'normal_pc_hex': (
            f'0x{result["normal_pc"]:04X}'
            if result.get('normal_pc') is not None else None),
        'relocated_min_sp': reloc_min,
        'relocated_min_sp_hex': (
            f'0x{reloc_min:04X}' if reloc_min is not None else None),
        'relocated_pc': result.get('relocated_pc'),
        'relocated_pc_hex': (
            f'0x{result["relocated_pc"]:04X}'
            if result.get('relocated_pc') is not None else None),
        'steady_sp': result['steady_sp'],
        'steady_sp_hex': f'0x{result["steady_sp"]:04X}',
        'steady_depth_bytes': STACK_TOP - result['steady_sp'],
        'frames_stepped': driver.frames_stepped,
    }
    cycle = result.get('cycle_steady_sp')
    if cycle is not None:
        entry['cycle_steady_sp_hex'] = [f'0x{value:04X}' for value in cycle]
    if 'cycles' in result:
        entry['cycles'] = result['cycles']
    return entry


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='python -m tools.measure_stack',
        description='Measure stack high-water marks through the boot disk.')
    parser.add_argument('--disk', default=str(DEFAULT_DISK))
    parser.add_argument('--boot-rom', default=DEFAULT_BOOT_ROM)
    parser.add_argument('--listing', default=str(DEFAULT_LISTING))
    parser.add_argument('--emulator', default=DEFAULT_EMULATOR)
    parser.add_argument('--scenario', action='append', choices=tuple(SCENARIOS),
                        help='measure only this scenario (repeatable)')
    parser.add_argument('--output', help='write deterministic JSON report')
    parser.add_argument('--timeout', type=float, default=replay.DEFAULT_TIMEOUT)
    parser.add_argument('--connect-timeout', type=float,
                        default=replay.DEFAULT_CONNECT_TIMEOUT)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        report = run_measurement(
            disk=args.disk, boot_rom=args.boot_rom, listing=args.listing,
            emulator=args.emulator,
            scenarios=tuple(args.scenario) if args.scenario else tuple(SCENARIOS),
            timeout=args.timeout, connect_timeout=args.connect_timeout)
    except ReplayError as exc:
        print(f'stack measurement failed: {exc}', file=sys.stderr)
        return 1
    text = json.dumps(report, indent=2, sort_keys=True) + '\n'
    if args.output:
        path = Path(args.output)
        if path.parent != Path('.'):
            path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        print(f'wrote {path}', file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
