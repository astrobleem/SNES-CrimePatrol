"""Checks for selective builds, timing checks, chapter cuts and cache reuse."""

import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import build_campaign as builder
from build_campaign import cp_campaign, cp_media


class CampaignTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.media = self.root / "My videos"
        self.store = self.media / builder.STORE_CASE
        self.store.mkdir(parents=True)
        self.source = self.store / "store.mkv"
        self.output = self.root / "store-test"
        self.cache = self.root / ".campaign-cache"
        self.rom = self.root / "sample.sfc"
        base = bytearray(0x100000)
        start = cp_campaign.OFFSET
        base[start:start+len(cp_campaign.MARKER)] = cp_campaign.MARKER
        self.rom.write_bytes(base)

    def test_store_is_required_and_movies_protected(self):
        with self.assertRaisesRegex(FileNotFoundError, builder.STORE_CASE):
            builder.build(self.rom, self.output, self.media, store_only=True)
        with self.assertRaisesRegex(ValueError, "separate output"):
            builder.build(self.rom, self.root / "movies", self.media, store_only=True)
        self.source.touch()
        with self.assertRaisesRegex(FileNotFoundError, "Rookie/Gang"):
            builder.build(self.rom, self.output, self.media)
        self.assertFalse(self.output.exists())

    def test_preflight_all_cases_before_encoding(self):
        cases = cp_campaign.read_cases()
        for group in cases:
            folder = self.media / group
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "source.mkv").touch()
        rate = 24000 / 1001
        with patch.object(cp_media.frame_extract, "get_video_info") as probe, \
             patch.object(cp_media, "encode_clip") as encode, self.assertLogs(level="WARNING"):
            probe.return_value = {"duration_s": 4.0, "fps": rate}
            with self.assertRaisesRegex(ValueError, "Delta/Hangar"):
                builder.build(self.rom, self.output, self.media)
            self.assertEqual(probe.call_count, 12)
            probe.side_effect = [{"duration_s": (rows[-1]["frame_end"] + 1) / rate - 0.1,
                                  "fps": rate} for rows in cases.values()]
            builder.build(None, None, self.media, preflight_only=True)
            self.assertEqual(probe.call_count, 24)
            encode.assert_not_called()
        self.assertFalse(self.output.exists())

    def _mark_auto_player(self):
        base = bytearray(self.rom.read_bytes())
        offset = cp_campaign.OFFSET + len(cp_campaign.MARKER) + 2134
        base[offset:offset + 8] = b"CPAUTO01"
        stock = cp_campaign.patch_rom(base, cp_campaign.records())
        self.rom.write_bytes(stock)
        return stock

    def _check_metadata(self, msu, expected):
        self.assertEqual(msu[31], 0x43)
        slots, = struct.unpack_from("<H", msu, 29)
        dummy = 32 + 4 * slots
        self.assertEqual(msu[dummy:dummy + 8], b"\xff\0\0\0CPM1")
        table = msu[dummy + 8:dummy + 8 + 2134]
        self.assertEqual(table, expected)
        word_sum = sum(int.from_bytes(table[i:i + 2], "little") for i in range(0, len(table), 2))
        self.assertEqual(struct.unpack_from("<H", msu, dummy + 2142)[0], word_sum & 0xffff)
        self.assertEqual(struct.unpack_from("<H", msu, dummy + 2140)[0], 0)  # Training flag
        return dummy

    def test_auto_player_and_sparse_directory(self):
        stock = self._mark_auto_player()
        writer = builder.msu_package
        blank = writer.MsuFrame(bytes(32), bytes(1280), bytes(32))
        chapters = [(322, 1, [blank], b""), (0, 2, [blank, blank], b"")]

        def menus(folder, output):
            folder.mkdir()
            output.extend(chapters)

        with patch.object(builder.cp_cards, "add_menus", side_effect=menus), \
             patch.object(builder.cp_cards, "add_range"):
            builder.build(self.rom, self.output)
        self.assertEqual((self.output / "CrimePatrol.sfc").read_bytes(), stock)
        msu = (self.output / "CrimePatrol.msu").read_bytes()
        dummy = self._check_metadata(msu, cp_campaign.pack(cp_campaign.records()))
        self.assertEqual(dummy, 32 + 4 * 323)
        first, unused = struct.unpack_from("<II", msu, 32)
        last, = struct.unpack_from("<I", msu, 32 + 4 * 322)
        self.assertEqual((first, unused, last), (dummy + 2144, dummy, first + 12))
        self.assertEqual(struct.unpack_from("<I", msu, first)[0], 2 << 8)
        self.assertEqual(struct.unpack_from("<I", msu, last)[0], (1 << 8) | (322 & 255))
        start, second = struct.unpack_from("<II", msu, first + 4)
        end, = struct.unpack_from("<I", msu, last + 4)
        size = 6 + blank.length
        self.assertEqual((start, second, end, len(msu)),
                         (last + 8, start + size, start + size * 2, start + size * 3))
        self.assertEqual(struct.unpack_from("<H", msu, second)[0], 1)

        # Non-campaign writers still produce the old byte layout by default.
        old = self.root / "legacy.msu"
        writer._write_msu(old, chapters, writer.MSU_TITLE, writer.FPS, writer.BPP)
        legacy = old.read_bytes()
        self.assertEqual(legacy[31], 0)
        self.assertEqual(struct.unpack_from("<II", legacy, 32), (dummy + 4, dummy))
        self.assertEqual(legacy[start - 2140:], msu[start:])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
    def test_store_build_timing_flags_and_shared_cache(self):
        # A conflicting clip outside the selected case must not block a store trial.
        other = self.media / "Rookie/Gang"
        other.mkdir()
        (other / "A.mkv").touch()
        (other / "B.mkv").touch()
        for path, count in ((self.source, 900), (self.store / "death1.mkv", 6)):
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "color=blue:s=96x64:r=24000/1001", "-frames:v", str(count),
                            "-c:v", "ffv1", str(path)], check=True)
        custom = self.root / "clips.json"
        custom.write_text(json.dumps({builder.STORE_CASE + "/death2.mpg":
                                      builder.STORE_CASE + "/death1.mkv"}))

        with patch.object(builder.cp_cards, "add_menus", side_effect=lambda d, c: d.mkdir()), \
             patch.object(builder.cp_cards, "add_range") as add_range, \
             patch.object(cp_media, "encode_clip", wraps=cp_media.encode_clip) as encode, \
             self.assertLogs(level="WARNING"):
            result = builder.build(self.rom, self.output, self.media, overrides=custom,
                                   store_only=True, cache=self.cache)
            self.assertEqual(result["mode"], "store")
            self.assertEqual(len(result["range_cases"]), 11)
            self.assertEqual([a.args[2] for a in add_range.call_args_list], list(range(5, 130)))
            self.assertEqual(encode.call_count, 2)
            self.assertEqual(result["chapters"][32], 414)
            self.assertEqual(result["chapters"][320], 62)
            self.assertEqual(result["chapters"][192], 6)
            self.assertEqual(result["windows"][1]["failure_chapter"], 192)
            self.assertEqual(result["windows"][1]["first"], 71)
            self.assertEqual(result["windows"][1]["last"], 89)
            self.assertEqual(result["windows"][4]["clip_stop"], 900)
            self.assertEqual(result["windows"][4]["retry_chapter"], 0)
            self.assertEqual(len(result["unresolved_failures"]), 3)
            self.assertEqual((self.output / "CrimePatrol-320.pcm").stat().st_size,
                             8 + 4 * (cp_media._sample_index(414) - cp_media._sample_index(352)))
            rom = (self.output / "CrimePatrol.sfc").read_bytes()
            offset = cp_campaign.OFFSET + len(cp_campaign.MARKER) + cp_campaign.ROW.size * 130 + 28
            self.assertEqual(struct.unpack_from("<13H", rom, offset), (1,) + (0,) * 12)
            self.assertEqual(struct.unpack_from("<H", rom, 0xffde)[0], sum(rom) & 0xffff)
            start = cp_campaign.OFFSET + len(cp_campaign.MARKER)
            table = rom[start:start + 2134]
            self.assertEqual(cp_campaign.ROW.unpack_from(table, cp_campaign.ROW.size)[-1], 192)
            self._check_metadata((self.output / "CrimePatrol.msu").read_bytes(), table)
            with self.assertRaisesRegex(ValueError, "Ambiguous"):
                builder.build(self.rom, self.output, self.media, allow_range=True)
            shutil.rmtree(other)
            stock = self._mark_auto_player()
            builder.build(self.rom, self.root / "movies", self.media, overrides=custom,
                          allow_range=True, cache=self.cache)
            self.assertEqual(encode.call_count, 2)
            self.assertEqual((self.root / "movies/CrimePatrol.sfc").read_bytes(), stock)
            self._check_metadata((self.root / "movies/CrimePatrol.msu").read_bytes(), table)
            # A damaged cache entry should rebuild only the affected clip.
            next(self.cache.glob("*.bin")).write_bytes(b"broken")
            builder.build(self.rom, self.output, self.media, overrides=custom,
                          store_only=True, cache=self.cache)
            self.assertEqual(encode.call_count, 3)


if __name__ == "__main__":
    unittest.main()
