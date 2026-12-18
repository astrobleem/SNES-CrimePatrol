"""Exercise the stock and movie-specific Crime Patrol controller upgrade."""
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import cp_campaign as cp
import upgrade_input as update


def checksum(rom):
    data = bytearray(rom)
    struct.pack_into('<HH', data, 0xffdc, 0xffff, 0)
    total = sum(data) & 0xffff
    struct.pack_into('<HH', data, 0xffdc, total ^ 0xffff, total)
    return bytes(data)


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)
        self.target = self.folder / 'CrimePatrol.sfc'
        self.stock = (ROOT / 'prebuilt' / 'CrimePatrol.sfc').read_bytes()
        old = bytearray(self.stock)
        old[0x2000] ^= 1  # Emulate a different revision of the input code.
        self.old = checksum(old)
        self.target.write_bytes(self.old)

    def test_layout_and_variants(self):
        self.assertEqual(update.OFFSET, cp.OFFSET)
        self.assertEqual(update.MARKER, cp.MARKER)
        self.assertEqual(update.ROW.format, cp.ROW.format)
        self.assertEqual(update.BOUNDS, cp.BOUNDS)
        self.assertEqual(update.START, cp.OFFSET + len(cp.MARKER))
        self.assertEqual(self.stock[update.START:update.END], cp.pack(cp.records()))
        for count in (0, 1, 12):
            with self.subTest(movie_count=count):
                flags = [i < count for i in range(12)]
                rows = cp.records()
                for case, entries in enumerate(list(cp.read_cases().values())[:count]):
                    start = 0
                    for i, entry in enumerate(entries, cp.BOUNDS[case]):
                        first, stop = cp.window(entry, 30000 / 1001)
                        rows[i][0:2] = [first - start, stop - start - 1]
                        rows[i][7] = 320 + i if first - start > 48 else 0
                        rows[i][9] = 192 + i // 2 * 2  # Shared failure videos.
                        start = stop
                source = cp.patch_rom(self.old, rows, flags)
                expected = cp.patch_rom(self.stock, rows, flags)
                self.assertTrue(update.transplant(source, self.stock) == expected)
                source[0xffd9] = expected[0xffd9] = 2
                self.assertTrue(update.transplant(checksum(source), self.stock) == checksum(expected))

    def test_invalid_rom_rejected_before_backup(self):
        for offset, data in [(0xffc0, b'OTHER'), (0xffd5, b'\x20'), (cp.OFFSET, b'?'),
                             (0x12000, cp.MARKER), (update.INDEX, b'\x01'),
                             (update.INDEX + 28, b'\x02'), (update.END-2, b'\x01'),
                             (update.START, b'\xff\xff'), (update.START+4, b'\xff'),
                             (update.START+10, b'\x02'), (update.START+12, b'\x00'),
                             (update.START+14, b'\x01')]:
            with self.subTest(offset=offset):
                broken = bytearray(self.old)
                broken[offset:offset + len(data)] = data
                self.target.write_bytes(checksum(broken))
                with self.assertRaises(ValueError):
                    update.upgrade(self.target)
                self.assertEqual(self.target.read_bytes(), checksum(broken))
        self.assertEqual(list(self.folder.iterdir()), [self.target])
        for invalid in (self.old[:-1], bytes(128)+self.old, self.old[:1]+b'bad'+self.old[4:]):
            with self.assertRaises(ValueError):
                update.transplant(invalid, self.stock)
            with self.assertRaises(ValueError):
                update.transplant(self.stock, invalid)

    def test_bad_movie_links_and_reversed_inputs(self):
        rows = cp.records()
        movies = [True] + [False] * 11
        original = cp.patch_rom(self.old, rows, movies)
        with self.assertRaisesRegex(ValueError, 'stock'):
            update.transplant(self.stock, original)
        for index, value in [(7, 320), (9, 193)]:
            broken = cp.records()
            broken[0][index] = value
            with self.assertRaisesRegex(ValueError, 'movie chapter'):
                update.transplant(cp.patch_rom(self.old, broken, movies), self.stock)
        rows[0][1] = 65535  # Exclusive chapter end would overflow.
        with self.assertRaisesRegex(ValueError, 'Invalid encounter'):
            update.transplant(cp.patch_rom(self.old, rows, movies), self.stock)

    def test_backup_retry_and_media_preserved(self):
        old_backup = self.target.with_suffix('.sfc.bak')
        old_backup.write_bytes(b'older')
        siblings = [self.target.with_suffix(ext) for ext in ('.msu', '.pcm', '.srm')]
        for sibling in siblings:
            sibling.write_bytes(b'keep')
        backup = update.upgrade(self.folder)
        self.assertEqual(backup.name, 'CrimePatrol.sfc.bak1')
        self.assertEqual(backup.read_bytes(), self.old)
        self.assertEqual(old_backup.read_bytes(), b'older')
        self.assertEqual(self.target.read_bytes(), self.stock)
        self.assertIsNone(update.upgrade(self.target))
        self.assertFalse(self.target.with_suffix('.sfc.bak2').exists())
        for sibling in siblings:
            self.assertEqual(sibling.read_bytes(), b'keep')
        with self.assertRaises(ValueError):
            update.upgrade(self.target, self.target)

    def test_failure_keeps_original(self):
        with patch.object(Path, 'replace', side_effect=OSError('could not replace')):
            with self.assertRaises(OSError):
                update.upgrade(self.target)
        self.assertEqual(self.target.read_bytes(), self.old)
        self.assertEqual(self.target.with_suffix('.sfc.bak').read_bytes(), self.old)

    def test_standalone(self):
        bundle = self.folder / 'Controller update'
        bundle.mkdir()
        script = bundle / 'upgrade_input.py'
        script.write_bytes(Path(update.__file__).read_bytes())
        stock = bundle / 'CrimePatrol.sfc'
        stock.write_bytes(self.stock)
        subprocess.run([sys.executable, str(script), str(self.target)],
                       capture_output=True, check=True)
        self.assertEqual(self.target.read_bytes(), self.stock)
        self.assertEqual(self.target.with_suffix('.sfc.bak').read_bytes(), self.old)


if __name__ == '__main__':
    unittest.main()
