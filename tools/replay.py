"""Deterministic v6emul replay, per-retrace frame capture and symbol traces.

The tool drives an unmodified built disk or boot ROM through the v6emul IPC
server, sends timed real-key edges in retraces, captures the visible frame at
every measured retrace, optionally snapshots the physical VRAM planes, and
records read-only state from the paired assembler listing.  The report is
deterministic JSON with image/ROM/listing hashes, emulator identity, scenario
provenance, the input log and series digests.

Run ``python -m tools.replay --help`` for the CLI or see ``docs/replay.md``.

Initial-state staging is the only memory-write hook.  It is applied once after
boot/startup and before measurement starts; ``stage`` raises afterwards and no
code writes memory during the measured action.  The replay tool never modifies
game code or the disk image.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import socket
import struct
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import msgpack

from . import paths

SCHEMA_VERSION = 1
DEFAULT_BOOT_ROM = '/usr/share/v6emul/boot/boots.bin'
DEFAULT_EMULATOR = 'v6emul'
DEFAULT_DISK = paths.PRINCE_FDD
DEFAULT_LISTING = paths.BUILD / 'prototype.lst'
DEFAULT_TIMEOUT = 30.0
DEFAULT_CONNECT_TIMEOUT = 5.0

VRAM_BASE = 0x8000
VRAM_SIZE = 0x8000
PLANE_SIZE = 0x2000
# Plane weight and its physical (global) address window.
VRAM_PLANES = (('8', 0x8000), ('4', 0xA000), ('2', 0xC000), ('1', 0xE000))
FRAME_CHANNELS = 4
MAX_REPLY_BYTES = 64 * 1024 * 1024


class ReplayError(RuntimeError):
    """Invalid scenario, emulator IPC failure or replay error."""


def _absolute(path: os.PathLike[str] | str) -> Path:
    return Path(os.path.abspath(os.fspath(path)))


def display_path(path: os.PathLike[str] | str) -> str:
    """Show paths inside the repository relative to its root."""
    absolute = _absolute(path)
    try:
        return absolute.relative_to(_absolute(paths.ROOT)).as_posix()
    except ValueError:
        return str(absolute)


def _display_token(token: os.PathLike[str] | str) -> str:
    text = os.fspath(token)
    if os.sep not in text and (os.altsep is None or os.altsep not in text):
        return text
    return display_path(text)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _file_info(path: os.PathLike[str] | str, label: str) -> dict[str, Any]:
    file_path = Path(path)
    try:
        stat = file_path.stat()
    except OSError as exc:
        raise ReplayError(f'{label} not found: {path}') from exc
    if not file_path.is_file():
        raise ReplayError(f'{label} is not a regular file: {path}')
    return {
        'path': display_path(file_path),
        'size': stat.st_size,
        'sha256': _sha256_file(file_path),
    }


def _canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True).encode('utf-8')


def _sha256_json(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value)).hexdigest()


def encode_report(report: Mapping[str, Any]) -> str:
    """Serialize a report deterministically for byte-for-byte comparison."""
    return json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + '\n'


def write_report(report: Mapping[str, Any], output: os.PathLike[str] | str | None) -> None:
    text = encode_report(report)
    if output is None:
        sys.stdout.write(text)
        return
    path = Path(output)
    if path.parent != Path('.'):
        path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


# ---------------------------------------------------------------------------
# Assembler listing symbols


_EMITTED_LINE = re.compile(r'^([0-9a-fA-F]{4})\s+((?:[0-9a-fA-F]{2}\s+)+)(.*)$')
_SOURCE_ONLY_LABELS = re.compile(
    r'^\s*(?:\d+\s+)?((?:[A-Za-z_]\w*:\s*)+)(?:;.*)?$')
_LABEL_AT_START = re.compile(r'^([A-Za-z_]\w*)\s*:\s*')
_SYMBOL_NAME = re.compile(r'^[A-Za-z_]\w*$')
_INSTRUCTION = re.compile(r'^([A-Za-z]+)\s+(.+?)\s*$')


class Listing:
    """Minimal assembler listing symbol table.

    Handles labels on emitted lines, labels on source-only lines followed by
    the next emitted line, and equate values encoded as instruction operands
    (``mvi``, ``lxi``, ``lda``/``sta``/``lhld``/``shld``, immediate ALU ops).
    """

    def __init__(self, text: str, source: str | None = None):
        self.source = source
        self._labels: dict[str, int] = {}
        self._immediates: dict[str, int] = {}
        pending: list[str] = []
        for raw_line in text.splitlines():
            emitted = _EMITTED_LINE.match(raw_line)
            if emitted:
                address = int(emitted.group(1), 16)
                data = [int(token, 16) for token in emitted.group(2).split()]
                rest = emitted.group(3).lstrip()
                source_match = re.match(r'^(\d+)\s+(.*)$', rest)
                code = source_match.group(2) if source_match else rest
                code = code.split(';', 1)[0].strip()
                labels, remainder = self._leading_labels(code)
                for label in pending:
                    self._labels[label] = address
                pending.clear()
                for label in labels:
                    self._labels[label] = address
                self._record_immediate(remainder, data)
                continue
            source_only = _SOURCE_ONLY_LABELS.match(raw_line)
            if source_only:
                for token in source_only.group(1).split():
                    name = token[:-1]
                    if _SYMBOL_NAME.match(name):
                        pending.append(name)

    @staticmethod
    def _leading_labels(code: str) -> tuple[list[str], str]:
        labels: list[str] = []
        while True:
            match = _LABEL_AT_START.match(code)
            if not match:
                break
            labels.append(match.group(1))
            code = code[match.end():]
        return labels, code

    def _record_immediate(self, code: str, data: list[int]) -> None:
        if not code:
            return
        match = _INSTRUCTION.match(code)
        if not match:
            return
        mnemonic = match.group(1).lower()
        operands = match.group(2).strip()
        if mnemonic == 'mvi' and len(data) >= 2:
            parts = [part.strip() for part in operands.split(',', 1)]
            if len(parts) == 2 and _SYMBOL_NAME.match(parts[1]):
                self._immediates.setdefault(parts[1], data[1])
        elif mnemonic == 'lxi' and len(data) >= 3:
            parts = [part.strip() for part in operands.split(',', 1)]
            if len(parts) == 2 and _SYMBOL_NAME.match(parts[1]):
                self._immediates.setdefault(parts[1], data[1] | data[2] << 8)
        elif mnemonic in ('lda', 'sta', 'lhld', 'shld') and len(data) >= 3:
            if _SYMBOL_NAME.match(operands):
                self._immediates.setdefault(operands, data[1] | data[2] << 8)
        elif mnemonic in ('adi', 'aci', 'sui', 'sbi', 'ani', 'xri', 'ori',
                          'cpi') and len(data) >= 2:
            if _SYMBOL_NAME.match(operands):
                self._immediates.setdefault(operands, data[1])

    def address(self, name: str) -> int:
        if name in self._labels:
            return self._labels[name]
        if name in self._immediates:
            return self._immediates[name]
        where = f' in {self.source}' if self.source else ''
        raise KeyError(f'symbol {name!r} not found{where}')

    def __contains__(self, name: object) -> bool:
        return name in self._labels or name in self._immediates


# ---------------------------------------------------------------------------
# Scenario model and validation


def _expect_bool(value: Any, field: str) -> bool:
    if type(value) is not bool:
        raise ReplayError(f'{field} must be a boolean')
    return value


def _expect_int(value: Any, field: str, *, minimum: int | None = None,
                maximum: int | None = None) -> int:
    if type(value) is not int:
        raise ReplayError(f'{field} must be an integer')
    if minimum is not None and value < minimum:
        raise ReplayError(f'{field} must be >= {minimum}')
    if maximum is not None and value > maximum:
        raise ReplayError(f'{field} must be <= {maximum}')
    return value


def _expect_str(value: Any, field: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise ReplayError(f'{field} must be a string')
    if not allow_empty and not value:
        raise ReplayError(f'{field} must not be empty')
    return value


def _expect_mapping(value: Any, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ReplayError(f'{field} must be an object')
    return value


def _expect_list(value: Any, field: str) -> list[Any]:
    if not isinstance(value, list):
        raise ReplayError(f'{field} must be a list')
    return value


def _reject_unknown(mapping: Mapping[str, Any], allowed: set[str], field: str) -> None:
    unknown = sorted(set(mapping) - allowed)
    if unknown:
        raise ReplayError(f'{field} has unknown field(s): {", ".join(unknown)}')


def _expect_symbol(value: Any, field: str) -> str:
    name = _expect_str(value, field)
    if not _SYMBOL_NAME.match(name):
        raise ReplayError(f'{field} must be an assembler symbol name: {name!r}')
    return name


@dataclass(frozen=True)
class BootConfig:
    stop: bool = True
    loader_frames: int = 140
    restart: bool = True
    startup_frames: int = 400


@dataclass(frozen=True)
class CaptureConfig:
    vram: bool = False
    frame_mode: str = 'bordered'
    color_format: str = 'abgr'


@dataclass(frozen=True)
class StateSpec:
    name: str
    kind: str
    symbol: str
    size: int = 1
    offset: int = 0


@dataclass(frozen=True)
class StagingWrite:
    symbol: str | None
    address: int | None
    data: bytes
    comment: str | None = None


@dataclass(frozen=True)
class InputEvent:
    frame: int
    scancode: int
    action: int
    held_retraces: int | None = None

    @property
    def action_name(self) -> str:
        return 'down' if self.action else 'up'


@dataclass(frozen=True)
class Scenario:
    name: str
    description: str
    frames: int
    inputs: tuple[InputEvent, ...]
    staging: tuple[StagingWrite, ...]
    settle_frames: int
    state: tuple[StateSpec, ...]
    boot: BootConfig
    capture: CaptureConfig
    source: str | None = None
    sha256: str = ''


@dataclass(frozen=True)
class ResolvedStaging:
    symbol: str | None
    address: int
    data: bytes
    comment: str | None = None


@dataclass(frozen=True)
class ResolvedState:
    spec: StateSpec
    base: int


@dataclass(frozen=True)
class ResolvedScenario:
    scenario: Scenario
    staging: tuple[ResolvedStaging, ...]
    states: tuple[ResolvedState, ...]


def _parse_boot(value: Any) -> BootConfig:
    if value is None:
        return BootConfig()
    data = _expect_mapping(value, 'boot')
    _reject_unknown(data, {'stop', 'loader_frames', 'restart', 'startup_frames'}, 'boot')
    return BootConfig(
        stop=_expect_bool(data.get('stop', True), 'boot.stop'),
        loader_frames=_expect_int(data.get('loader_frames', 140),
                                  'boot.loader_frames', minimum=0),
        restart=_expect_bool(data.get('restart', True), 'boot.restart'),
        startup_frames=_expect_int(data.get('startup_frames', 400),
                                   'boot.startup_frames', minimum=0),
    )


def _parse_capture(value: Any) -> CaptureConfig:
    if value is None:
        return CaptureConfig()
    data = _expect_mapping(value, 'capture')
    _reject_unknown(data, {'vram', 'frame_mode', 'color_format'}, 'capture')
    frame_mode = _expect_str(data.get('frame_mode', 'bordered'), 'capture.frame_mode')
    if frame_mode not in ('full', 'bordered', 'borderless'):
        raise ReplayError(
            'capture.frame_mode must be full, bordered or borderless')
    color_format = _expect_str(data.get('color_format', 'abgr'),
                               'capture.color_format')
    if color_format not in ('abgr', 'argb'):
        raise ReplayError('capture.color_format must be abgr or argb')
    return CaptureConfig(
        vram=_expect_bool(data.get('vram', False), 'capture.vram'),
        frame_mode=frame_mode,
        color_format=color_format,
    )


def _parse_state_item(name: str, spec: Any, field: str) -> StateSpec:
    name = _expect_str(name, field)
    if not name or name[0].isdigit():
        raise ReplayError(f'{field} name must start with a non-digit')
    if isinstance(spec, int) and not isinstance(spec, bool):
        return StateSpec(name=name, kind='symbol', symbol=name,
                         size=_expect_int(spec, f'{field}.size'),
                         offset=0)
    data = _expect_mapping(spec, field)
    _reject_unknown(data, {'symbol', 'pointer', 'size', 'offset'}, field)
    has_symbol = 'symbol' in data
    has_pointer = 'pointer' in data
    if has_symbol == has_pointer:
        raise ReplayError(f'{field} must specify exactly one of symbol or pointer')
    size = _expect_int(data.get('size', 1), f'{field}.size')
    if size not in (1, 2, 4):
        raise ReplayError(f'{field}.size must be 1, 2 or 4')
    if has_symbol:
        if 'offset' in data:
            raise ReplayError(f'{field}.offset is only valid with pointer')
        return StateSpec(
            name=name, kind='symbol',
            symbol=_expect_symbol(data['symbol'], f'{field}.symbol'),
            size=size, offset=0)
    offset = _expect_int(data.get('offset', 0), f'{field}.offset',
                         minimum=0, maximum=0xFFFF)
    return StateSpec(
        name=name, kind='pointer',
        symbol=_expect_symbol(data['pointer'], f'{field}.pointer'),
        size=size, offset=offset)


def _parse_state(value: Any) -> tuple[StateSpec, ...]:
    if value is None:
        return ()
    specs: list[StateSpec] = []
    names: set[str] = set()
    if isinstance(value, dict):
        for name, item in value.items():
            if not isinstance(name, str):
                raise ReplayError('state keys must be strings')
            spec = _parse_state_item(name, item, f'state.{name}')
            if spec.name in names:
                raise ReplayError(f'duplicate state name: {spec.name}')
            names.add(spec.name)
            specs.append(spec)
        return tuple(specs)
    items = _expect_list(value, 'state')
    for index, item in enumerate(items):
        data = _expect_mapping(item, f'state[{index}]')
        _reject_unknown(data, {'name', 'symbol', 'pointer', 'size', 'offset'},
                        f'state[{index}]')
        if 'name' not in data:
            raise ReplayError(f'state[{index}] requires name')
        name = _expect_str(data['name'], f'state[{index}].name')
        rest = {key: val for key, val in data.items() if key != 'name'}
        spec = _parse_state_item(name, rest, f'state[{index}]')
        if spec.name in names:
            raise ReplayError(f'duplicate state name: {spec.name}')
        names.add(spec.name)
        specs.append(spec)
    return tuple(specs)


def _parse_staging(value: Any) -> tuple[StagingWrite, ...]:
    if value is None:
        return ()
    items = _expect_list(value, 'staging')
    writes: list[StagingWrite] = []
    for index, item in enumerate(items):
        field = f'staging[{index}]'
        data = _expect_mapping(item, field)
        comment = None
        if 'comment' in data:
            comment = _expect_str(data['comment'], f'{field}.comment',
                                  allow_empty=True)
        if 'symbol' in data and 'address' in data:
            raise ReplayError(f'{field} must specify either symbol or address, not both')
        if 'symbol' in data:
            _reject_unknown(data, {'symbol', 'value', 'size', 'comment'}, field)
            symbol = _expect_symbol(data['symbol'], f'{field}.symbol')
            if 'value' not in data:
                raise ReplayError(f'{field} requires value with symbol')
            value = _expect_int(data['value'], f'{field}.value', minimum=0)
            size = _expect_int(data.get('size', 1), f'{field}.size')
            if size not in (1, 2, 4, 8):
                raise ReplayError(f'{field}.size must be 1, 2, 4 or 8')
            if value >= 1 << (8 * size):
                raise ReplayError(f'{field}.value does not fit in {size} byte(s)')
            writes.append(StagingWrite(
                symbol=symbol, address=None,
                data=value.to_bytes(size, 'little'), comment=comment))
        elif 'address' in data:
            _reject_unknown(data, {'address', 'data', 'comment'}, field)
            address = _expect_int(data['address'], f'{field}.address',
                                  minimum=0, maximum=0xFFFF)
            if 'data' not in data:
                raise ReplayError(f'{field} requires data with address')
            raw = _expect_list(data['data'], f'{field}.data')
            if not raw:
                raise ReplayError(f'{field}.data must not be empty')
            bytes_ = []
            for offset, byte in enumerate(raw):
                bytes_.append(_expect_int(byte, f'{field}.data[{offset}]',
                                          minimum=0, maximum=255))
            if address + len(bytes_) > 0x10000:
                raise ReplayError(f'{field} exceeds 16-bit memory')
            writes.append(StagingWrite(
                symbol=None, address=address, data=bytes(bytes_),
                comment=comment))
        else:
            raise ReplayError(f'{field} requires symbol or address')
    return tuple(writes)


def _parse_inputs(value: Any, frames: int) -> tuple[InputEvent, ...]:
    if value is None:
        return ()
    items = _expect_list(value, 'inputs')
    scheduled: list[tuple[int, int, int, int]] = []
    for index, item in enumerate(items):
        field = f'inputs[{index}]'
        data = _expect_mapping(item, field)
        _reject_unknown(data, {'frame', 'scancode', 'action'}, field)
        for required in ('frame', 'scancode', 'action'):
            if required not in data:
                raise ReplayError(f'{field} requires {required}')
        frame = _expect_int(data['frame'], f'{field}.frame',
                            minimum=0, maximum=frames)
        scancode = _expect_int(data['scancode'], f'{field}.scancode',
                               minimum=0, maximum=255)
        raw_action = data['action']
        if isinstance(raw_action, str):
            actions = {'down': 1, 'up': 0}
            if raw_action not in actions:
                raise ReplayError(f'{field}.action must be down, up, 1 or 0')
            action = actions[raw_action]
        elif type(raw_action) is int and raw_action in (0, 1):
            action = raw_action
        else:
            raise ReplayError(f'{field}.action must be down, up, 1 or 0')
        scheduled.append((frame, index, scancode, action))
    scheduled.sort(key=lambda entry: (entry[0], entry[1]))
    pressed: dict[int, int] = {}
    events: list[InputEvent] = []
    for frame, _, scancode, action in scheduled:
        if action == 1:
            if scancode in pressed:
                raise ReplayError(
                    f'key {scancode} pressed again at retrace {frame} '
                    f'while held from retrace {pressed[scancode]}')
            pressed[scancode] = frame
            events.append(InputEvent(frame=frame, scancode=scancode, action=1))
        else:
            if scancode not in pressed:
                raise ReplayError(
                    f'key {scancode} released at retrace {frame} without a press')
            started = pressed.pop(scancode)
            events.append(InputEvent(
                frame=frame, scancode=scancode, action=0,
                held_retraces=frame - started))
    return tuple(events)


def parse_scenario(data: Any, *, source: str | None = None,
                   source_sha256: str | None = None) -> Scenario:
    """Validate and normalize a scenario mapping."""
    raw = _expect_mapping(data, 'scenario')
    _reject_unknown(raw, {
        'schema', 'name', 'description', 'frames', 'boot', 'staging',
        'settle_frames', 'inputs', 'state', 'capture'}, 'scenario')
    if 'schema' in raw:
        schema = _expect_int(raw['schema'], 'scenario.schema', minimum=1)
        if schema != SCHEMA_VERSION:
            raise ReplayError(f'unsupported scenario schema: {schema}')
    if 'name' not in raw:
        raise ReplayError('scenario requires name')
    if 'frames' not in raw:
        raise ReplayError('scenario requires frames')
    name = _expect_str(raw['name'], 'scenario.name')
    description = _expect_str(raw.get('description', ''),
                              'scenario.description', allow_empty=True)
    frames = _expect_int(raw['frames'], 'scenario.frames', minimum=0)
    settle_frames = _expect_int(raw.get('settle_frames', 0),
                                'scenario.settle_frames', minimum=0)
    boot = _parse_boot(raw.get('boot'))
    capture = _parse_capture(raw.get('capture'))
    staging = _parse_staging(raw.get('staging'))
    state = _parse_state(raw.get('state'))
    inputs = _parse_inputs(raw.get('inputs'), frames)
    scenario = Scenario(
        name=name, description=description, frames=frames, inputs=inputs,
        staging=staging, settle_frames=settle_frames, state=state,
        boot=boot, capture=capture, source=source,
        sha256=source_sha256 or '')
    if not scenario.sha256:
        scenario = replace(
            scenario, sha256=_sha256_json(_scenario_definition(scenario)))
    return scenario


def _scenario_definition(scenario: Scenario) -> dict[str, Any]:
    return {
        'name': scenario.name,
        'description': scenario.description,
        'frames': scenario.frames,
        'settle_frames': scenario.settle_frames,
        'boot': {
            'stop': scenario.boot.stop,
            'loader_frames': scenario.boot.loader_frames,
            'restart': scenario.boot.restart,
            'startup_frames': scenario.boot.startup_frames,
        },
        'capture': {
            'vram': scenario.capture.vram,
            'frame_mode': scenario.capture.frame_mode,
            'color_format': scenario.capture.color_format,
        },
        'staging': [
            {
                'symbol': write.symbol,
                'address': write.address,
                'data': list(write.data),
                'comment': write.comment,
            }
            for write in scenario.staging
        ],
        'inputs': [
            {'frame': event.frame, 'scancode': event.scancode,
             'action': event.action}
            for event in scenario.inputs
        ],
        'state': [
            {'name': spec.name, 'kind': spec.kind, 'symbol': spec.symbol,
             'size': spec.size, 'offset': spec.offset}
            for spec in scenario.state
        ],
    }


def load_scenario(source: Scenario | Mapping[str, Any] | os.PathLike[str] | str) -> Scenario:
    if isinstance(source, Scenario):
        return source
    if isinstance(source, Mapping):
        return parse_scenario(dict(source))
    path = Path(source)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ReplayError(f'scenario not found: {source}') from exc
    try:
        data = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReplayError(f'invalid scenario JSON {source}: {exc}') from exc
    return parse_scenario(
        data, source=display_path(path),
        source_sha256=hashlib.sha256(raw).hexdigest())


def _lookup(listing: Listing, name: str) -> int:
    try:
        return listing.address(name)
    except KeyError as exc:
        raise ReplayError(exc.args[0]) from exc


def resolve_scenario(scenario: Scenario, listing: Listing) -> ResolvedScenario:
    staging: list[ResolvedStaging] = []
    for index, write in enumerate(scenario.staging):
        if write.symbol is not None:
            address = _lookup(listing, write.symbol)
        else:
            assert write.address is not None
            address = write.address
        if not 0 <= address or address + len(write.data) > 0x10000:
            raise ReplayError(
                f'staging[{index}] address 0x{address:04X} + {len(write.data)} '
                'does not fit in 16-bit memory')
        staging.append(ResolvedStaging(
            symbol=write.symbol, address=address, data=write.data,
            comment=write.comment))
    states: list[ResolvedState] = []
    for spec in scenario.state:
        base = _lookup(listing, spec.symbol)
        if spec.kind == 'symbol':
            if base + spec.size > 0x10000:
                raise ReplayError(
                    f'state {spec.name!r} at 0x{base:04X} size {spec.size} '
                    'exceeds 16-bit memory')
        elif base + 2 > 0x10000:
            raise ReplayError(
                f'state pointer {spec.name!r} at 0x{base:04X} is out of range')
        states.append(ResolvedState(spec=spec, base=base))
    return ResolvedScenario(scenario=scenario, staging=tuple(staging),
                            states=tuple(states))


# ---------------------------------------------------------------------------
# v6emul IPC client and process session


class ReplayClient:
    """Length-prefixed MessagePack request/response client."""

    def __init__(self, sock: socket.socket, timeout: float):
        self.sock = sock
        self.timeout = timeout
        sock.settimeout(timeout)
        self.stream = sock.makefile('rb')

    def request(self, cmd: int, data: Mapping[str, Any] | None = None) -> dict[str, Any]:
        payload = msgpack.packb({'cmd': cmd, 'data': dict(data or {})},
                                use_bin_type=True)
        try:
            self.sock.sendall(struct.pack('<I', len(payload)) + payload)
            raw_size = self._read_exact(4)
            size, = struct.unpack('<I', raw_size)
            if size <= 0 or size > MAX_REPLY_BYTES:
                raise ReplayError(
                    f'invalid IPC reply length {size} for command {cmd}')
            raw = self._read_exact(size)
            reply = msgpack.unpackb(raw, raw=False, strict_map_key=False)
        except ReplayError:
            raise
        except (OSError, TimeoutError, struct.error) as exc:
            raise ReplayError(
                f'IPC error for command {cmd}: {exc}') from exc
        except Exception as exc:
            raise ReplayError(
                f'invalid IPC reply for command {cmd}: {exc}') from exc
        if not isinstance(reply, dict):
            raise ReplayError(f'IPC reply for command {cmd} is not an object')
        if not reply.get('ok'):
            code = reply.get('code', 'error')
            message = reply.get('error', 'request failed')
            details = reply.get('details')
            suffix = f' ({code})'
            if details is not None:
                suffix += f' {details}'
            raise ReplayError(f'IPC command {cmd} failed: {message}{suffix}')
        result = reply.get('data', {})
        if result is None:
            return {}
        if not isinstance(result, dict):
            raise ReplayError(f'IPC data for command {cmd} is not an object')
        return result

    def _read_exact(self, size: int) -> bytes:
        chunks: list[bytes] = []
        remaining = size
        while remaining:
            chunk = self.stream.read(remaining)
            if not chunk:
                raise ReplayError('emulator closed the IPC connection')
            chunks.append(chunk)
            remaining -= len(chunk)
        return b''.join(chunks)

    def close(self) -> None:
        try:
            self.stream.close()
        finally:
            self.sock.close()


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(('127.0.0.1', 0))
        return int(sock.getsockname()[1])


def _emulator_argv(emulator: os.PathLike[str] | str,
                   boot_rom: os.PathLike[str] | str,
                   disk: os.PathLike[str] | str,
                   port: int | str,
                   frame_mode: str,
                   color_format: str,
                   extra_args: Sequence[os.PathLike[str] | str] = ()) -> list[str]:
    argv = [
        os.fspath(emulator),
        '--boot-rom', os.fspath(boot_rom),
        '-fdd', os.fspath(disk),
        '--fdd-autoboot',
        '--serve',
        '--tcp-port', str(port),
        '--frame-mode', frame_mode,
        '--color-format', color_format,
    ]
    argv.extend(os.fspath(arg) for arg in extra_args)
    return argv


def _report_emulator_argv(emulator: os.PathLike[str] | str,
                          boot_rom: os.PathLike[str] | str,
                          disk: os.PathLike[str] | str,
                          frame_mode: str,
                          color_format: str,
                          extra_args: Sequence[os.PathLike[str] | str] = ()) -> list[str]:
    return _emulator_argv(
        _display_token(emulator), display_path(boot_rom), display_path(disk),
        '<free>', frame_mode, color_format,
        [str(arg) for arg in extra_args])


def _stderr_text(stderr_file: Any) -> str:
    if stderr_file is None:
        return ''
    try:
        stderr_file.seek(0)
        data = stderr_file.read()
    except Exception:
        return ''
    if isinstance(data, bytes):
        return data.decode('utf-8', errors='replace').strip()
    return str(data).strip()


def _emulator_version(emulator: os.PathLike[str] | str) -> str | None:
    try:
        result = subprocess.run(
            [os.fspath(emulator), '--version'], capture_output=True, text=True,
            timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    output = (result.stdout or result.stderr).strip()
    return output or None


class ReplaySession:
    """One emulator session with staging, key and capture helpers."""

    def __init__(self, client: ReplayClient, *, proc: subprocess.Popen[bytes] | None = None,
                 server_info: Mapping[str, Any] | None = None,
                 stderr_file: Any = None):
        self.client = client
        self._proc = proc
        self._server_info = dict(server_info or {})
        self._stderr_file = stderr_file
        self._closed = False
        self._measurement_started = False
        self.held: dict[int, int] = {}
        self.input_log: list[dict[str, Any]] = []
        self.memory_writes: list[dict[str, Any]] = []

    @property
    def server_info(self) -> dict[str, Any]:
        return dict(self._server_info)

    @property
    def emulator_version(self) -> str | None:
        value = self._server_info.get('emulatorVersion')
        return str(value) if value is not None else None

    @property
    def measurement_started(self) -> bool:
        return self._measurement_started

    def request(self, cmd: int, **data: Any) -> dict[str, Any]:
        return self.client.request(cmd, data)

    def stop(self) -> None:
        self.request(2)

    def restart(self) -> None:
        self.request(6)

    def run_frames(self, count: int) -> None:
        count = _expect_int(count, 'frame count', minimum=0)
        if count == 0:
            return
        self.request(50, maxFrames=count, maxCycles=0, haltExit=False)

    def read(self, address: int, size: int) -> bytes:
        address = _expect_int(address, 'address', minimum=0)
        size = _expect_int(size, 'size', minimum=1)
        data = self.request(93, addr=address, len=size).get('data')
        if isinstance(data, bytes):
            raw = data
        elif isinstance(data, (bytearray, list)):
            raw = bytes(data)
        else:
            raise ReplayError('GET_MEM returned no byte data')
        if len(raw) != size:
            raise ReplayError(
                f'GET_MEM returned {len(raw)} bytes, expected {size}')
        return raw

    def frame(self) -> tuple[int, int, bytes]:
        reply = self.request(-3)
        width = reply.get('width')
        height = reply.get('height')
        pixels = reply.get('pixels')
        if type(width) is not int or type(height) is not int or width <= 0 or height <= 0:
            raise ReplayError('GET_FRAME returned invalid dimensions')
        if not isinstance(pixels, (bytes, bytearray, list)):
            raise ReplayError('GET_FRAME returned no pixel bytes')
        raw = bytes(pixels)
        expected = width * height * FRAME_CHANNELS
        if len(raw) != expected:
            raise ReplayError(
                f'GET_FRAME returned {len(raw)} bytes for {width}x{height} '
                f'RGBA ({expected} expected)')
        return width, height, raw

    def mapping(self) -> tuple[int, int]:
        reply = self.request(20)
        mapping = reply.get('mapping')
        ramdisk_idx = reply.get('ramdiskIdx')
        if type(mapping) is not int or type(ramdisk_idx) is not int:
            raise ReplayError('GET_MEMORY_MAPPING returned invalid fields')
        return mapping, ramdisk_idx

    def stage(self, writes: Iterable[ResolvedStaging]) -> None:
        if self._measurement_started:
            raise ReplayError(
                'initial staging is allowed only before measurement starts')
        pending = tuple(writes)
        for write in pending:
            if not isinstance(write, ResolvedStaging):
                raise ReplayError('stage expects ResolvedStaging items')
            if not 0 <= write.address or write.address + len(write.data) > 0x10000:
                raise ReplayError('staged write does not fit in 16-bit memory')
        for write in pending:
            self.request(42, addr=write.address, data=list(write.data))
            self.memory_writes.append({
                'symbol': write.symbol,
                'address': write.address,
                'data': list(write.data),
                'comment': write.comment,
            })

    def start_measurement(self) -> None:
        self._measurement_started = True

    def key(self, scancode: int, action: int, *, retrace: int,
            cleanup: bool = False) -> None:
        scancode = _expect_int(scancode, 'scancode', minimum=0, maximum=255)
        if type(action) is not int or action not in (0, 1):
            raise ReplayError('key action must be 0 or 1')
        retrace = _expect_int(retrace, 'retrace', minimum=0)
        if action == 1:
            if scancode in self.held:
                raise ReplayError(
                    f'scancode {scancode} is already down since retrace '
                    f'{self.held[scancode]}')
        elif scancode not in self.held:
            raise ReplayError(f'scancode {scancode} is not down')
        self.request(47, scancode=scancode, action=action)
        if action == 1:
            self.held[scancode] = retrace
            held_retraces = None
        else:
            started = self.held.pop(scancode)
            held_retraces = retrace - started
        entry: dict[str, Any] = {
            'retrace': retrace,
            'scancode': scancode,
            'action': 'down' if action else 'up',
        }
        if held_retraces is not None:
            entry['held_retraces'] = held_retraces
        if cleanup:
            entry['cleanup'] = True
        self.input_log.append(entry)

    def release_all(self, retrace: int) -> None:
        for scancode in sorted(self.held):
            self.key(scancode, 0, retrace=retrace, cleanup=True)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            if self.client is not None:
                try:
                    self.client.sock.settimeout(min(self.client.timeout, 2.0))
                    self.client.request(4)
                except Exception:
                    pass
                try:
                    self.client.close()
                except Exception:
                    pass
        finally:
            proc = self._proc
            if proc is not None:
                if proc.poll() is None:
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.terminate()
                        try:
                            proc.wait(timeout=2)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            proc.wait(timeout=2)
            if self._stderr_file is not None:
                try:
                    self._stderr_file.close()
                except Exception:
                    pass
                self._stderr_file = None


@contextmanager
def launch_session(*, boot_rom: os.PathLike[str] | str,
                   disk: os.PathLike[str] | str,
                   emulator: os.PathLike[str] | str = DEFAULT_EMULATOR,
                   frame_mode: str = 'bordered',
                   color_format: str = 'abgr',
                   timeout: float = DEFAULT_TIMEOUT,
                   connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
                   extra_args: Sequence[os.PathLike[str] | str] = ()):
    port = _free_port()
    argv = _emulator_argv(emulator, boot_rom, disk, port, frame_mode,
                          color_format, extra_args)
    stderr_file = tempfile.TemporaryFile()
    proc: subprocess.Popen[bytes] | None = None
    client: ReplayClient | None = None
    session: ReplaySession | None = None
    try:
        try:
            proc = subprocess.Popen(argv, stdout=subprocess.DEVNULL,
                                    stderr=stderr_file)
        except OSError as exc:
            raise ReplayError(f'could not launch {argv[0]}: {exc}') from exc
        deadline = time.monotonic() + connect_timeout
        sock: socket.socket | None = None
        while True:
            exited = proc.poll()
            if exited is not None:
                raise ReplayError(
                    f'emulator exited with status {exited} before IPC connect: '
                    f'{_stderr_text(stderr_file)}')
            try:
                sock = socket.create_connection(('127.0.0.1', port), timeout=1.0)
                break
            except OSError as exc:
                if time.monotonic() >= deadline:
                    raise ReplayError(
                        f'emulator IPC did not accept connections on port '
                        f'{port} within {connect_timeout}s: {exc}') from exc
                time.sleep(0.025)
        sock.settimeout(timeout)
        client = ReplayClient(sock, timeout)
        info = client.request(-5)
        if info.get('protocolVersion') != 2:
            raise ReplayError(
                f"unsupported v6emul IPC protocol version "
                f"{info.get('protocolVersion')!r}; expected 2")
        commands = info.get('commands')
        if not isinstance(commands, list):
            raise ReplayError('GET_SERVER_INFO did not advertise commands')
        required = {-5, -3, 2, 6, 20, 42, 47, 50, 93}
        missing = sorted(required - {value for value in commands if isinstance(value, int)})
        if missing:
            raise ReplayError(
                'v6emul IPC is missing required command(s): '
                + ', '.join(str(value) for value in missing))
        session = ReplaySession(client, proc=proc, server_info=info,
                                stderr_file=stderr_file)
        yield session
    finally:
        if session is not None:
            session.close()
        else:
            if client is not None:
                try:
                    client.sock.settimeout(min(client.timeout, 2.0))
                    client.request(4)
                except Exception:
                    pass
                try:
                    client.close()
                except Exception:
                    pass
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=2)
            try:
                stderr_file.close()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Deterministic replay execution


def _format_staging(staging: Sequence[ResolvedStaging]) -> list[dict[str, Any]]:
    return [
        {
            'symbol': write.symbol,
            'address': write.address,
            'address_hex': f'0x{write.address:04X}',
            'data': list(write.data),
            'size': len(write.data),
            'comment': write.comment,
        }
        for write in staging
    ]


def _format_states(states: Sequence[ResolvedState]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for resolved in states:
        spec = resolved.spec
        entry: dict[str, Any] = {
            'kind': spec.kind,
            'symbol': spec.symbol,
            'address': resolved.base,
            'address_hex': f'0x{resolved.base:04X}',
            'size': spec.size,
        }
        if spec.kind == 'pointer':
            entry['offset'] = spec.offset
        result[spec.name] = entry
    return result


def _read_state(states: Sequence[ResolvedState],
                session: ReplaySession) -> dict[str, int]:
    values: dict[str, int] = {}
    for resolved in states:
        spec = resolved.spec
        if spec.kind == 'symbol':
            address = resolved.base
        else:
            raw_pointer = session.read(resolved.base, 2)
            pointer = int.from_bytes(raw_pointer, 'little')
            address = (pointer + spec.offset) & 0xFFFF
            if address + spec.size > 0x10000:
                raise ReplayError(
                    f'state {spec.name!r} pointer 0x{pointer:04X} + offset '
                    f'{spec.offset} + size {spec.size} exceeds 16-bit memory')
        raw = session.read(address, spec.size)
        values[spec.name] = int.from_bytes(raw, 'little')
    return values


def _frame_digest(width: int, height: int, pixels: bytes) -> str:
    digest = hashlib.sha256()
    digest.update(struct.pack('<II', width, height))
    digest.update(pixels)
    return digest.hexdigest()


def _vram_snapshot(raw: bytes, mapping: int, ramdisk_idx: int) -> dict[str, Any]:
    if len(raw) != VRAM_SIZE:
        raise ReplayError(
            f'VRAM snapshot has {len(raw)} bytes, expected {VRAM_SIZE}')
    planes: dict[str, str] = {}
    for weight, base in VRAM_PLANES:
        offset = base - VRAM_BASE
        planes[weight] = hashlib.sha256(
            raw[offset:offset + PLANE_SIZE]).hexdigest()
    return {
        'mapping': mapping,
        'ramdisk_idx': ramdisk_idx,
        'planes': planes,
        'sha256': hashlib.sha256(raw).hexdigest(),
    }


def _save_frame_png(artifacts: Path, retrace: int, width: int, height: int,
                    pixels: bytes, color_format: str) -> None:
    try:
        from PIL import Image
    except ImportError as exc:
        raise ReplayError('saving frames requires Pillow') from exc
    if color_format == 'argb':
        rgba = bytearray(pixels)
        rgba[0::4] = pixels[2::4]
        rgba[2::4] = pixels[0::4]
        pixels = bytes(rgba)
    path = artifacts / f'frame-{retrace:04d}.png'
    Image.frombytes('RGBA', (width, height), pixels).save(path)


def _save_vram_raw(artifacts: Path, retrace: int, raw: bytes) -> None:
    (artifacts / f'vram-{retrace:04d}.bin').write_bytes(raw)


def _capture_state(states: Sequence[ResolvedState],
                   session: ReplaySession) -> tuple[dict[str, int], str] | None:
    if not states:
        return None
    values = _read_state(states, session)
    return values, _sha256_json(values)


def _capture_vram(session: ReplaySession) -> tuple[bytes, dict[str, Any]]:
    raw = session.read(VRAM_BASE, VRAM_SIZE)
    mapping, ramdisk_idx = session.mapping()
    return raw, _vram_snapshot(raw, mapping, ramdisk_idx)


def execute_plan(resolved: ResolvedScenario, session: ReplaySession, *,
                 artifacts: os.PathLike[str] | str | None = None,
                 vram: bool | None = None) -> dict[str, Any]:
    """Execute a resolved scenario against a session and return the trace.

    The trace excludes provenance (which ``run_scenario`` adds).  Tests can
    supply a lightweight in-process session with the same low-level methods.
    """
    scenario = resolved.scenario
    capture_vram = scenario.capture.vram if vram is None else bool(vram)
    color_format = scenario.capture.color_format
    artifact_dir = Path(artifacts) if artifacts is not None else None
    if artifact_dir is not None:
        artifact_dir.mkdir(parents=True, exist_ok=True)
    state_symbols = _format_states(resolved.states)
    events: dict[int, list[InputEvent]] = {}
    for event in scenario.inputs:
        events.setdefault(event.frame, []).append(event)

    boot = scenario.boot
    if boot.stop:
        session.stop()
    if boot.loader_frames:
        session.run_frames(boot.loader_frames)
    if boot.restart:
        session.restart()
    if boot.startup_frames:
        session.run_frames(boot.startup_frames)
    if resolved.staging:
        session.stage(resolved.staging)
    if scenario.settle_frames:
        session.run_frames(scenario.settle_frames)
    session.start_measurement()

    current_retrace = 0
    initial_frame: dict[str, Any] | None = None
    initial_state: tuple[dict[str, int], str] | None = None
    initial_vram: dict[str, Any] | None = None
    frames: list[dict[str, Any]] = []
    previous_pixels: bytes | None = None
    previous_vram: str | None = None
    error: BaseException | None = None
    try:
        width, height, pixels = session.frame()
        previous_pixels = pixels
        initial_frame = {
            'sha256': _frame_digest(width, height, pixels),
            'width': width,
            'height': height,
            'bytes': len(pixels),
        }
        if artifact_dir is not None:
            _save_frame_png(artifact_dir, 0, width, height, pixels, color_format)
        initial_state = _capture_state(resolved.states, session)
        if capture_vram:
            raw_vram, initial_vram = _capture_vram(session)
            previous_vram = initial_vram['sha256']
            if artifact_dir is not None:
                _save_vram_raw(artifact_dir, 0, raw_vram)
        for event in events.get(0, ()):
            session.key(event.scancode, event.action, retrace=0)
        for retrace in range(1, scenario.frames + 1):
            current_retrace = retrace
            session.run_frames(1)
            frame_width, frame_height, frame_pixels = session.frame()
            if (frame_width, frame_height) != (width, height):
                raise ReplayError(
                    f'frame dimensions changed at retrace {retrace}: '
                    f'{width}x{height} -> {frame_width}x{frame_height}')
            digest = _frame_digest(frame_width, frame_height, frame_pixels)
            entry: dict[str, Any] = {
                'retrace': retrace,
                'frame_sha256': digest,
                'changed': frame_pixels != previous_pixels,
            }
            previous_pixels = frame_pixels
            if artifact_dir is not None:
                _save_frame_png(artifact_dir, retrace, frame_width, frame_height,
                                frame_pixels, color_format)
            state_result = _capture_state(resolved.states, session)
            if state_result is not None:
                state_values, state_digest = state_result
                entry['state'] = state_values
                entry['state_sha256'] = state_digest
            if capture_vram:
                raw_vram, snapshot = _capture_vram(session)
                entry['vram'] = snapshot
                entry['vram_changed'] = snapshot['sha256'] != previous_vram
                previous_vram = snapshot['sha256']
                if artifact_dir is not None:
                    _save_vram_raw(artifact_dir, retrace, raw_vram)
            frames.append(entry)
            for event in events.get(retrace, ()):
                session.key(event.scancode, event.action, retrace=retrace)
    except BaseException as exc:
        error = exc
        raise
    finally:
        try:
            session.release_all(current_retrace)
        except Exception as cleanup_exc:
            if error is not None:
                if hasattr(error, 'add_note'):
                    error.add_note(f'cleanup release failed: {cleanup_exc}')
            else:
                raise

    assert initial_frame is not None
    inputs = [dict(entry) for entry in session.input_log]
    initial_report: dict[str, Any] = {'frame': initial_frame}
    if initial_state is not None:
        initial_report['state'] = initial_state[0]
        initial_report['state_sha256'] = initial_state[1]
    if initial_vram is not None:
        initial_report['vram'] = initial_vram

    hashes: dict[str, str] = {
        'frame_series_sha256': hashlib.sha256(
            '\n'.join(
                [f"0:{initial_frame['sha256']}"]
                + [f"{entry['retrace']}:{entry['frame_sha256']}" for entry in frames]
            ).encode('utf-8')
        ).hexdigest(),
    }
    if initial_state is not None:
        hashes['state_trace_sha256'] = _sha256_json({
            'initial': initial_state[0],
            'frames': [
                {'retrace': entry['retrace'], 'state': entry['state']}
                for entry in frames
            ],
        })
    if initial_vram is not None:
        hashes['vram_trace_sha256'] = hashlib.sha256(
            '\n'.join(
                [f"0:{initial_vram['sha256']}"]
                + [f"{entry['retrace']}:{entry['vram']['sha256']}"
                   for entry in frames]
            ).encode('utf-8')
        ).hexdigest()

    return {
        'boot': {
            'stop': boot.stop,
            'loader_frames': boot.loader_frames,
            'restart': boot.restart,
            'startup_frames': boot.startup_frames,
            'settle_frames': scenario.settle_frames,
        },
        'capture': {
            'vram': capture_vram,
            'frame_mode': scenario.capture.frame_mode,
            'color_format': color_format,
        },
        'staging': _format_staging(resolved.staging),
        'state_symbols': state_symbols,
        'initial': initial_report,
        'inputs': inputs,
        'frames': frames,
        'hashes': hashes,
    }


def _reproduce_command(scenario: Scenario,
                       *,
                       disk: os.PathLike[str] | str,
                       boot_rom: os.PathLike[str] | str,
                       listing: os.PathLike[str] | str,
                       emulator: os.PathLike[str] | str,
                       vram_override: bool | None) -> str:
    parts = [
        'python3', '-m', 'tools.replay',
        '--scenario', scenario.source or '<scenario>',
        '--disk', display_path(disk),
        '--boot-rom', display_path(boot_rom),
        '--listing', display_path(listing),
    ]
    if _display_token(emulator) != DEFAULT_EMULATOR:
        parts.extend(['--emulator', _display_token(emulator)])
    if vram_override and not scenario.capture.vram:
        parts.append('--vram')
    parts.extend(['--output', '<report>'])
    return shlex.join(parts)


def run_scenario(scenario: Scenario | Mapping[str, Any] | os.PathLike[str] | str,
                 *,
                 disk: os.PathLike[str] | str = DEFAULT_DISK,
                 boot_rom: os.PathLike[str] | str = DEFAULT_BOOT_ROM,
                 listing: os.PathLike[str] | str = DEFAULT_LISTING,
                 emulator: os.PathLike[str] | str = DEFAULT_EMULATOR,
                 artifacts: os.PathLike[str] | str | None = None,
                 timeout: float = DEFAULT_TIMEOUT,
                 connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
                 vram: bool | None = None,
                 extra_args: Sequence[os.PathLike[str] | str] = ()) -> dict[str, Any]:
    """Run one replay scenario and return a deterministic report mapping."""
    loaded = load_scenario(scenario)
    listing_path = Path(listing)
    try:
        listing_text = listing_path.read_text(encoding='utf-8')
    except OSError as exc:
        raise ReplayError(f'listing not found: {listing}') from exc
    listing_info = _file_info(listing_path, 'listing')
    listing_table = Listing(listing_text, source=display_path(listing_path))
    resolved = resolve_scenario(loaded, listing_table)
    disk_info = _file_info(disk, 'disk image')
    boot_info = _file_info(boot_rom, 'boot ROM')
    version_output = _emulator_version(emulator)
    with launch_session(
            boot_rom=boot_rom, disk=disk, emulator=emulator,
            frame_mode=loaded.capture.frame_mode,
            color_format=loaded.capture.color_format,
            timeout=timeout, connect_timeout=connect_timeout,
            extra_args=extra_args) as session:
        server_info = session.server_info
        provenance = {
            'disk': disk_info,
            'boot_rom': boot_info,
            'listing': listing_info,
            'emulator': {
                'binary': _display_token(emulator),
                'version': server_info.get('emulatorVersion') or version_output,
                'version_output': version_output,
                'protocol_version': server_info.get('protocolVersion'),
                'server_info': server_info,
            },
            'emulator_argv': _report_emulator_argv(
                emulator, boot_rom, disk, loaded.capture.frame_mode,
                loaded.capture.color_format, extra_args),
            'reproduce': _reproduce_command(
                loaded, disk=disk, boot_rom=boot_rom, listing=listing,
                emulator=emulator, vram_override=vram),
        }
        trace = execute_plan(resolved, session, artifacts=artifacts, vram=vram)
    return {
        'schema': SCHEMA_VERSION,
        'scenario': {
            'name': loaded.name,
            'description': loaded.description,
            'source': loaded.source,
            'sha256': loaded.sha256,
            'frames': loaded.frames,
        },
        'provenance': provenance,
        **trace,
    }


# ---------------------------------------------------------------------------
# CLI


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='python -m tools.replay',
        description='Deterministic v6emul replay with per-retrace frames, '
                    'optional VRAM planes and read-only listing-symbol state.',
        epilog='Initial staging is applied once after boot and before '
               'measurement; the report records every staged write.')
    parser.add_argument('--scenario', required=True,
                        help='scenario JSON file')
    parser.add_argument('--disk', default=str(DEFAULT_DISK),
                        help='built floppy image (default: prince.fdd)')
    parser.add_argument('--boot-rom', default=DEFAULT_BOOT_ROM,
                        help=f'boot ROM path (default: {DEFAULT_BOOT_ROM})')
    parser.add_argument('--listing', default=str(DEFAULT_LISTING),
                        help='assembler listing paired with the disk '
                             '(default: build/prototype.lst)')
    parser.add_argument('--emulator', default=DEFAULT_EMULATOR,
                        help=f'v6emul executable (default: {DEFAULT_EMULATOR})')
    parser.add_argument('--output',
                        help='write the deterministic JSON report here '
                             '(default: stdout)')
    parser.add_argument('--artifacts',
                        help='write per-retrace frame-<retrace>.png and, when '
                             'VRAM capture is enabled, vram-<retrace>.bin')
    parser.add_argument('--vram', action='store_true',
                        help='capture physical VRAM plane snapshots every retrace')
    parser.add_argument('--timeout', type=float, default=DEFAULT_TIMEOUT,
                        help=f'per-request IPC timeout in seconds '
                             f'(default: {DEFAULT_TIMEOUT:g})')
    parser.add_argument('--connect-timeout', type=float,
                        default=DEFAULT_CONNECT_TIMEOUT,
                        help='emulator startup timeout in seconds '
                             f'(default: {DEFAULT_CONNECT_TIMEOUT:g})')
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        report = run_scenario(
            args.scenario, disk=args.disk, boot_rom=args.boot_rom,
            listing=args.listing, emulator=args.emulator,
            artifacts=args.artifacts, timeout=args.timeout,
            connect_timeout=args.connect_timeout,
            vram=True if args.vram else None)
        write_report(report, args.output)
    except ReplayError as exc:
        print(f'replay failed: {exc}', file=sys.stderr)
        return 1
    if args.output:
        print(f"wrote {args.output}: {len(report['frames'])} retraces, "
              f"frame series {report['hashes']['frame_series_sha256'][:12]}",
              file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
