"""Disk layout and reservation boundary tests for ``tools.build``.

Run with ``python -m unittest -v tests.test_disk_layout`` or
``python -m tests.test_disk_layout``.
"""

import tempfile
import unittest
from pathlib import Path

from tools import build


class RoomLayoutTests(unittest.TestCase):
    def test_rounds_art_and_overlay_independently(self):
        sectors, cylinder, extra = build.room_layout(
            5, build.SECTOR_BYTES + 1, 1)
        self.assertEqual(sectors, 2)
        self.assertEqual(cylinder, build.ROOM_CYLINDER + 4)
        self.assertEqual(extra, 1)

    def test_exact_staging_and_cylinder_boundaries_are_accepted(self):
        sectors, _, extra = build.room_layout(
            1, build.WORLD_STAGE_BYTES, 0)
        self.assertEqual((sectors, extra), (8, 0))

        sectors, _, extra = build.room_layout(
            24, 6 * build.SECTOR_BYTES, 4 * build.SECTOR_BYTES)
        self.assertEqual((sectors, extra), (6, 4))

    def test_rejects_room_numbers_outside_the_world(self):
        for number in (-1, 0, 25, 26):
            with self.subTest(number=number):
                with self.assertRaises(SystemExit):
                    build.room_layout(
                        number, build.SECTOR_BYTES, build.SECTOR_BYTES)

    def test_rejects_empty_art(self):
        with self.assertRaises(SystemExit):
            build.room_layout(1, 0, 0)

    def test_rejects_negative_overlay(self):
        with self.assertRaises(SystemExit):
            build.room_layout(1, build.SECTOR_BYTES, -1)

    def test_rejects_staging_above_limit(self):
        with self.assertRaises(SystemExit):
            build.room_layout(1, build.WORLD_STAGE_BYTES + 1, 0)

    def test_rejects_overlay_above_shared_slot(self):
        with self.assertRaises(SystemExit):
            build.room_layout(1, build.SECTOR_BYTES, 4096 + 1)

    def test_rejects_room_above_ten_sectors(self):
        # Both sizes individually fit their limits, but 7 + 4 > 10 sectors.
        with self.assertRaises(SystemExit):
            build.room_layout(
                1, 7 * build.SECTOR_BYTES, 4 * build.SECTOR_BYTES)


class WriteBootDiskTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='prince-disk-test-')
        self.addCleanup(self.temp.cleanup)
        self.output = Path(self.temp.name) / 'disk.fdd'

    def assert_rejected(self, *, rom=b'', assets=b'', rooms=()):
        with self.assertRaises(SystemExit):
            build.write_boot_disk(self.output, rom, assets, rooms)
        self.assertFalse(self.output.exists())

    def test_rejects_duplicate_room_numbers(self):
        self.assert_rejected(rooms=((1, b'\x01'), (1, b'\x02')))

    def test_rejects_empty_and_overlong_room_blobs(self):
        self.assert_rejected(rooms=((1, b''),))
        self.assert_rejected(
            rooms=((1, b'\x01' * (build.CYLINDER_BYTES + 1)),))

    def test_rejects_out_of_range_room_numbers(self):
        for number in (-1, 0, 25, 26):
            with self.subTest(number=number):
                self.assert_rejected(rooms=((number, b'\x01'),))

    def test_rejects_code_reservation_overflow(self):
        self.assert_rejected(
            rom=b'\x00' * (build.OVERLAY_CYLINDERS * build.CYLINDER_BYTES + 1))

    def test_rejects_preload_reservation_overflow(self):
        preload_cylinders = build.ROOM_CYLINDER - build.ASSET_CYLINDER
        self.assert_rejected(
            assets=b'\x00' * (preload_cylinders * build.CYLINDER_BYTES + 1))

    def test_exact_reservation_limits_write_without_overlap(self):
        rom = b'\x11' * (build.OVERLAY_CYLINDERS * build.CYLINDER_BYTES)
        preload_cylinders = build.ROOM_CYLINDER - build.ASSET_CYLINDER
        assets = b'\x22' * (preload_cylinders * build.CYLINDER_BYTES)
        rooms = ((1, b'\x33' * build.CYLINDER_BYTES),
                 (24, b'\x44' * build.CYLINDER_BYTES))
        build.write_boot_disk(self.output, rom, assets, rooms)
        disk = self.output.read_bytes()
        self.assertEqual(len(disk), build.DISK_BYTES)
        start = build.CYLINDER_BYTES
        self.assertEqual(disk[start:start + len(rom)], rom)
        asset_start = build.ASSET_CYLINDER * build.CYLINDER_BYTES
        self.assertEqual(disk[asset_start:asset_start + len(assets)], assets)
        for number, blob in rooms:
            start = (build.ROOM_CYLINDER + number - 1) * build.CYLINDER_BYTES
            self.assertEqual(disk[start:start + len(blob)], blob)
        unallocated = (build.ROOM_CYLINDER + 24) * build.CYLINDER_BYTES
        self.assertFalse(any(disk[unallocated:]))

    def test_directory_maps_extent_boundary_and_last_room(self):
        assets = b'a' * 16384 + b'b' * 129
        build.write_boot_disk(self.output, b'', assets, [(24, b'x' * 2049)])
        disk = self.output.read_bytes()
        directory = disk[40960:45056]
        self.assertEqual(directory[:16], b'\0PRELOAD EDD\0\0\0\x80')
        self.assertEqual(directory[16:32:2], bytes(range(5, 13)))
        self.assertEqual(directory[32:50], b'\0PRELOAD EDD\x01\0\0\x02\r\0')
        self.assertEqual(directory[64:84], b'\0ROOM24  DAT\0\0\0\x11\xb9\0\xba\0')
        self.assertEqual(directory[96:], b'\xe5' * (4096 - 96))


if __name__ == '__main__':
    unittest.main()
