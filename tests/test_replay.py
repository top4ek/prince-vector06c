"""Unit tests for the reusable replay tool without launching v6emul.

Run with ``python -m unittest -v tests.test_replay`` or
``python -m tests.test_replay``.
"""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tools import replay
from tools.replay import (
    Listing,
    ReplayError,
    ReplaySession,
    ResolvedStaging,
    encode_report,
    execute_plan,
    load_scenario,
    parse_scenario,
    resolve_scenario,
)

LISTING = """\
ADDR   BYTES                    SOURCE
0010   00                          1  world_life: .db 0
0011   00                          2  world_row: .db 0
0012   00                          3  world_state: .db 0
0014   B0 0B                       4  walk_room: .dw 0BB0h
0016   00                          5  placement_dx: .db 0
0020   3E 03                       6  init: mvi a,const
                                    7  table:
0022   01 02                       8  .db 1,2
"""


def scenario_data(**overrides):
    data = {
        'schema': 1,
        'name': 'unit_scenario',
        'description': 'Staged unit scenario',
        'frames': 4,
        'boot': {
            'stop': True,
            'loader_frames': 2,
            'restart': True,
            'startup_frames': 3,
        },
        'settle_frames': 1,
        'staging': [
            {'symbol': 'world_life', 'value': 3, 'size': 1},
            {'symbol': 'placement_dx', 'value': 1, 'size': 1},
        ],
        'inputs': [
            {'frame': 1, 'scancode': 39, 'action': 'down'},
            {'frame': 3, 'scancode': 39, 'action': 'up'},
        ],
        'state': [
            {'name': 'world_life', 'symbol': 'world_life', 'size': 1},
            {'name': 'world_state', 'symbol': 'world_state', 'size': 1},
            {'name': 'placement_dx', 'symbol': 'placement_dx', 'size': 1},
            {'name': 'room', 'pointer': 'walk_room', 'offset': 18, 'size': 1},
        ],
        'capture': {
            'vram': False,
            'frame_mode': 'bordered',
            'color_format': 'abgr',
        },
    }
    data.update(overrides)
    return data


class FakeSession:
    """In-process session implementing the replay session contract."""

    def __init__(self, *, fail_after=None):
        self.memory = bytearray(0x10000)
        self.memory[0x14:0x16] = (0x0BB0).to_bytes(2, 'little')
        self.memory[0x0BC2] = 1
        self.tick = 0
        self.measured_ticks = 0
        self.measurement_started = False
        self.held = {}
        self.input_log = []
        self.memory_writes = []
        self.write_ticks = []
        self.commands = []
        self.run_calls = []
        self.fail_after = fail_after

    def stop(self):
        self.commands.append(('stop',))

    def restart(self):
        self.commands.append(('restart',))

    def run_frames(self, count):
        self.run_calls.append((self.tick, count, self.measurement_started))
        for _ in range(count):
            self.tick += 1
            if not self.measurement_started:
                continue
            self.measured_ticks += 1
            if self.fail_after is not None and self.measured_ticks == self.fail_after:
                raise ReplayError(
                    f'simulated failure at measured frame {self.measured_ticks}')
            if 39 in self.held:
                self.memory[0x12] = 1
                self.memory[0x16] = (self.memory[0x16] + 1) & 0xFF
            else:
                self.memory[0x12] = 0
            self.memory[0x8000 + (self.measured_ticks % 0x8000)] ^= (
                self.measured_ticks & 0xFF)

    def stage(self, writes):
        if self.measurement_started:
            raise ReplayError('staging after measurement')
        for write in writes:
            if write.address + len(write.data) > len(self.memory):
                raise ReplayError('staged write outside memory')
            self.memory[write.address:write.address + len(write.data)] = write.data
            self.write_ticks.append(self.tick)
            self.memory_writes.append({
                'symbol': write.symbol,
                'address': write.address,
                'data': list(write.data),
                'comment': write.comment,
            })

    def start_measurement(self):
        self.measurement_started = True

    def key(self, scancode, action, *, retrace, cleanup=False):
        if action == 1:
            if scancode in self.held:
                raise ReplayError('key already down')
            self.held[scancode] = retrace
            held_retraces = None
        else:
            if scancode not in self.held:
                raise ReplayError('key not down')
            held_retraces = retrace - self.held.pop(scancode)
        entry = {
            'retrace': retrace,
            'scancode': scancode,
            'action': 'down' if action else 'up',
        }
        if held_retraces is not None:
            entry['held_retraces'] = held_retraces
        if cleanup:
            entry['cleanup'] = True
        self.input_log.append(entry)
        self.commands.append(('key', scancode, action, retrace, cleanup))

    def release_all(self, retrace):
        for scancode in sorted(self.held):
            self.key(scancode, 0, retrace=retrace, cleanup=True)

    def read(self, address, size):
        if address < 0 or address + size > len(self.memory):
            raise ReplayError('read outside memory')
        return bytes(self.memory[address:address + size])

    def frame(self):
        state = self.memory[0x12]
        life = self.memory[0x10]
        return 2, 1, bytes([state, life, 0, 255] * 2)

    def mapping(self):
        return 0, 0


class CommandClient:
    timeout = 1.0

    def __init__(self):
        self.commands = []

    def request(self, cmd, data=None):
        self.commands.append((cmd, dict(data or {})))
        if cmd == -3:
            return {'width': 2, 'height': 1,
                    'pixels': bytes([0, 0, 0, 255] * 2)}
        return {}


class ListingTests(unittest.TestCase):
    def test_labels_source_only_and_lxi_equates(self):
        table = Listing(LISTING, source='fixture.lst')
        self.assertEqual(table.address('world_life'), 0x10)
        self.assertEqual(table.address('walk_room'), 0x14)
        self.assertEqual(table.address('table'), 0x22)
        self.assertEqual(table.address('const'), 3)
        self.assertIn('world_state', table)
        with self.assertRaises(KeyError):
            table.address('missing')

    def test_lxi_equate(self):
        text = ('0100   21 10 0D                    1  lxi h,room_ptr\n'
                '                                    2  room_ptr = 0D10h\n')
        table = Listing(text)
        self.assertEqual(table.address('room_ptr'), 0x0D10)


class ScenarioTests(unittest.TestCase):
    def test_valid_scenario_normalizes_inputs(self):
        data = scenario_data(inputs=[
            {'frame': 3, 'scancode': 39, 'action': 'up'},
            {'frame': 1, 'scancode': 39, 'action': 1},
        ])
        scenario = parse_scenario(data)
        self.assertEqual(scenario.name, 'unit_scenario')
        self.assertEqual([event.frame for event in scenario.inputs], [1, 3])
        self.assertEqual(scenario.inputs[0].action_name, 'down')
        self.assertEqual(scenario.inputs[1].held_retraces, 2)
        self.assertTrue(scenario.sha256)

    def test_rejects_unknown_or_malformed_fields(self):
        cases = [
            scenario_data(extra=1),
            scenario_data(schema=2),
            scenario_data(frames=-1),
            scenario_data(frames=True),
            scenario_data(capture={'frame_mode': 'stretched'}),
            scenario_data(inputs=[{'frame': 5, 'scancode': 39, 'action': 1}]),
            scenario_data(inputs=[{'frame': 0, 'scancode': 39, 'action': 0}]),
            scenario_data(inputs=[
                {'frame': 0, 'scancode': 39, 'action': 1},
                {'frame': 0, 'scancode': 39, 'action': 'down'},
            ]),
            scenario_data(inputs=[{'frame': 0, 'scancode': 39, 'action': 'hold'}]),
            scenario_data(staging=[{'symbol': 'world_life', 'address': 1, 'value': 1}]),
            scenario_data(staging=[{'symbol': 'world_life', 'value': 256}]),
            scenario_data(staging=[{'address': 0x100, 'data': [256]}]),
            scenario_data(staging=[{'address': 0xFFFF, 'data': [1, 2]}]),
            scenario_data(state=[
                {'name': 'a', 'symbol': 'world_life'},
                {'name': 'a', 'symbol': 'world_state'},
            ]),
            scenario_data(state=[
                {'name': 'bad', 'symbol': 'world_life', 'pointer': 'walk_room'},
            ]),
            scenario_data(state=[
                {'name': 'bad', 'symbol': 'world_life', 'offset': 1},
            ]),
        ]
        for data in cases:
            with self.subTest(data=data):
                with self.assertRaises(ReplayError):
                    parse_scenario(data)

    def test_state_shorthand_and_byte_staging(self):
        scenario = parse_scenario(scenario_data(
            state={
                'life': 1,
                'room': {'pointer': 'walk_room', 'offset': 18},
            },
            staging=[{'address': 0x10, 'data': [1, 2, 3], 'comment': 'bytes'}],
        ))
        self.assertEqual(scenario.state[0].name, 'life')
        self.assertEqual(scenario.state[0].size, 1)
        self.assertEqual(scenario.state[1].kind, 'pointer')
        self.assertEqual(scenario.staging[0].data, b'\x01\x02\x03')

    def test_resolve_uses_listing_and_reports_missing_symbols(self):
        scenario = parse_scenario(scenario_data())
        resolved = resolve_scenario(scenario, Listing(LISTING))
        self.assertEqual(resolved.staging[0].address, 0x10)
        self.assertEqual(resolved.staging[0].data, b'\x03')
        self.assertEqual(resolved.states[-1].base, 0x14)
        missing = parse_scenario(scenario_data(
            staging=[{'symbol': 'no_such_symbol', 'value': 1}]))
        with self.assertRaises(ReplayError):
            resolve_scenario(missing, Listing(LISTING))

    def test_load_scenario_hashes_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'scenario.json'
            raw = json.dumps(scenario_data()).encode('utf-8')
            path.write_bytes(raw)
            loaded = load_scenario(path)
            self.assertEqual(loaded.source, replay.display_path(path))
            self.assertEqual(loaded.sha256,
                             hashlib.sha256(raw).hexdigest())


class ExecuteTests(unittest.TestCase):
    def _resolved(self, **overrides):
        scenario = parse_scenario(scenario_data(**overrides))
        return resolve_scenario(scenario, Listing(LISTING, source='fixture.lst'))

    def test_deterministic_trace_input_timing_and_initial_only_writes(self):
        resolved = self._resolved()
        first_session = FakeSession()
        first = execute_plan(resolved, first_session)
        second_session = FakeSession()
        second = execute_plan(resolved, second_session)
        self.assertEqual(encode_report(first), encode_report(second))
        self.assertEqual(first['hashes'], second['hashes'])

        # Staging runs once before any measured frame, and nothing else writes.
        self.assertEqual(first_session.write_ticks, [5, 5])
        self.assertTrue(first_session.measurement_started)
        self.assertEqual(first_session.memory_writes, [
            {'symbol': 'world_life', 'address': 0x10, 'data': [3],
             'comment': None},
            {'symbol': 'placement_dx', 'address': 0x16, 'data': [1],
             'comment': None},
        ])
        measured_runs = [
            call for call in first_session.run_calls if call[2]
        ]
        self.assertEqual(measured_runs[0][0], 6)
        self.assertLess(max(first_session.write_ticks), measured_runs[0][0])

        self.assertEqual(first['staging'][0]['address_hex'], '0x0010')
        self.assertEqual(first['initial']['state'], {
            'world_life': 3, 'world_state': 0, 'placement_dx': 1, 'room': 1})
        self.assertEqual(first['inputs'], [
            {'retrace': 1, 'scancode': 39, 'action': 'down'},
            {'retrace': 3, 'scancode': 39, 'action': 'up', 'held_retraces': 2},
        ])
        states = [entry['state'] for entry in first['frames']]
        self.assertEqual([state['world_state'] for state in states],
                         [0, 1, 1, 0])
        self.assertEqual([state['placement_dx'] for state in states],
                         [1, 2, 3, 3])
        self.assertEqual([entry['changed'] for entry in first['frames']],
                         [False, True, False, True])
        self.assertEqual([entry['retrace'] for entry in first['frames']],
                         [1, 2, 3, 4])
        self.assertIn('frame_series_sha256', first['hashes'])
        self.assertIn('state_trace_sha256', first['hashes'])
        self.assertNotIn('vram_trace_sha256', first['hashes'])

    def test_artifacts_are_deterministic_and_optional_vram_planes(self):
        resolved = self._resolved(capture={
            'vram': True, 'frame_mode': 'borderless', 'color_format': 'abgr'})
        with tempfile.TemporaryDirectory() as tmp_a, \
                tempfile.TemporaryDirectory() as tmp_b:
            trace_a = execute_plan(resolved, FakeSession(), artifacts=tmp_a)
            trace_b = execute_plan(resolved, FakeSession(), artifacts=tmp_b)
            self.assertEqual(encode_report(trace_a), encode_report(trace_b))
            files_a = sorted(path.name for path in Path(tmp_a).iterdir())
            files_b = sorted(path.name for path in Path(tmp_b).iterdir())
            self.assertEqual(files_a, files_b)
            self.assertIn('frame-0000.png', files_a)
            self.assertIn('frame-0004.png', files_a)
            self.assertIn('vram-0000.bin', files_a)
            self.assertIn('vram-0004.bin', files_a)
            for name in files_a:
                self.assertEqual((Path(tmp_a) / name).read_bytes(),
                                 (Path(tmp_b) / name).read_bytes(), name)

        self.assertIn('vram', trace_a['initial'])
        self.assertEqual(sorted(trace_a['initial']['vram']['planes']),
                         ['1', '2', '4', '8'])
        self.assertEqual(len(trace_a['initial']['vram']['planes']['8']), 64)
        self.assertTrue(all('vram' in frame for frame in trace_a['frames']))
        self.assertTrue(trace_a['frames'][0]['vram_changed'])
        self.assertIn('vram_trace_sha256', trace_a['hashes'])

    def test_failure_releases_held_keys_in_log(self):
        resolved = self._resolved(inputs=[
            {'frame': 0, 'scancode': 39, 'action': 'down'},
            {'frame': 4, 'scancode': 39, 'action': 'up'},
        ])
        session = FakeSession(fail_after=2)
        with self.assertRaises(ReplayError):
            execute_plan(resolved, session)
        self.assertEqual(session.held, {})
        self.assertEqual(session.input_log[-1], {
            'retrace': 2, 'scancode': 39, 'action': 'up',
            'held_retraces': 2, 'cleanup': True,
        })


class SessionTests(unittest.TestCase):
    def test_staging_rejected_after_measurement_starts(self):
        client = CommandClient()
        session = ReplaySession(client, server_info={})
        write = ResolvedStaging(symbol='world_life', address=0x10,
                                data=b'\x03', comment=None)
        session.stage([write])
        self.assertEqual(client.commands, [(42, {'addr': 0x10, 'data': [3]})])
        self.assertEqual(session.memory_writes, [{
            'symbol': 'world_life', 'address': 0x10, 'data': [3],
            'comment': None,
        }])
        session.start_measurement()
        with self.assertRaises(ReplayError):
            session.stage([write])
        self.assertEqual(len(client.commands), 1)

    def test_key_edges_track_held_and_cleanup_releases(self):
        client = CommandClient()
        session = ReplaySession(client, server_info={})
        session.key(39, 1, retrace=0)
        session.key(39, 0, retrace=5)
        self.assertEqual(session.input_log, [
            {'retrace': 0, 'scancode': 39, 'action': 'down'},
            {'retrace': 5, 'scancode': 39, 'action': 'up', 'held_retraces': 5},
        ])
        with self.assertRaises(ReplayError):
            session.key(39, 0, retrace=6)
        self.assertEqual(len(client.commands), 2)
        session.key(38, 1, retrace=7)
        session.release_all(9)
        self.assertEqual(session.held, {})
        self.assertEqual(session.input_log[-1], {
            'retrace': 9, 'scancode': 38, 'action': 'up',
            'held_retraces': 2, 'cleanup': True,
        })
        self.assertEqual(client.commands[-1],
                         (47, {'scancode': 38, 'action': 0}))


if __name__ == '__main__':
    unittest.main()
