"""Media inventory, extraction and lossless chapter slicing with generated clips."""

from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import cp_media as media


class MediaTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "50% [input]"
        self.group = "Rookie/Electronics Store"
        self.store = self.root / "Crime Patrol" / "ROOKIE" / "Electronics STORE"
        self.store.mkdir(parents=True)
        self.items = [{"failure_clip": self.group + "/death1.mpg"},
                      {"failure_clip": self.group + "/death49mpg"}]

    def test_fps_fallback(self):
        for missing in (None, "N/A", "0/0", "0/1"):
            data = {"avg_frame_rate": missing, "r_frame_rate": "24000/1001"}
            self.assertAlmostEqual(media.frame_extract._source_fps(data), 24000 / 1001)

    def test_folder_preference_and_typo(self):
        movie = self.store / "electRONICSstore.MPG"
        extra = self.store / "alternative Intro.mpg"
        first = self.store / "DEATH1.MPG"
        last = self.store / "death49.mpg"
        for path in movie, extra, first, last:
            path.touch()
        main, failed = media.resolve_media(self.root, self.items + self.items[:1])
        self.assertEqual(main[self.group], movie)
        self.assertEqual(failed, [first, last, first])

    def test_missing_and_ambiguous_overrides(self):
        (self.store / "DEATH1.MPG").touch()
        with self.assertRaisesRegex(FileNotFoundError, self.group):
            media.resolve_media(self.root, self.items)
        clip = self.store / "take1.avi"
        clip.touch()
        with self.assertLogs("cp_media", "WARNING"):
            main, failed = media.resolve_media(self.root, self.items)
        self.assertEqual(main[self.group], clip)
        self.assertIsNone(failed[1])
        other = self.store / "take2.avi"
        other.touch()
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            media.resolve_media(self.root, self.items)
        override = self.root / "files.json"
        override.write_text(json.dumps({
            self.group: str(other.relative_to(self.root)).upper().replace("/", "\\"),
            self.group + "/death49.mpg": clip.relative_to(self.root).as_posix()}))
        main, failed = media.resolve_media(self.root, self.items, override)
        self.assertEqual(main[self.group], other)
        self.assertEqual(failed[1], clip)
        override.write_text(json.dumps({self.group: "does-not-exist.avi"}))
        with self.assertRaisesRegex(FileNotFoundError, "Override"):
            media.resolve_media(self.root, self.items, override)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
    def test_mpeg1_frame_clock_is_not_the_field_rate(self):
        clip = self.store / "sample.mpg"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "color=blue:s=352x240:r=30000/1001:d=1", "-f", "lavfi", "-i",
                        "sine=frequency=220:sample_rate=44100:duration=1",
                        "-c:v", "mpeg1video", "-b:v", "1150k", "-c:a", "mp2", str(clip)], check=True)
        rates = media.inventory(self.root)[0]
        self.assertAlmostEqual(rates["fps"], 30000 / 1001)
        self.assertIn("r_frame_rate", rates)
        self.assertIn("avg_frame_rate", rates)
        obj = media.encode_clip(clip, self.root)
        self.assertAlmostEqual(obj.fps, 30000 / 1001)
        self.assertEqual(obj.count, 24)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
    def test_source_clock_slicing_and_pcm(self):
        clip = self.store / "footage.mkv"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=s=96x64:r=30000/1001:d=0.22", "-f", "lavfi", "-i",
                        "sine=frequency=380:sample_rate=48000:duration=0.22",
                        "-c:v", "ffv1", "-c:a", "pcm_s16le", str(clip)], check=True)
        listing = media.inventory(self.root)
        self.assertEqual(len(listing), 1)
        self.assertEqual(listing[0]["path"], clip.relative_to(self.root).as_posix())
        self.assertAlmostEqual(listing[0]["fps"], 30000/1001)
        self.assertGreater(listing[0]["duration_s"], .2)
        with patch.object(media.frame_extract, "extract_frames",
                          wraps=media.frame_extract.extract_frames) as extract:
            obj = media.encode_clip(clip, self.root, workers=2)
            self.assertEqual(obj.count, 6)
            self.assertAlmostEqual(obj.fps, 30000 / 1001)
            chunks = [list(obj.frames(a, b)) for a, b in [(2, 6), (0, 2)]]
            self.assertEqual(chunks[1] + chunks[0], list(obj.frames(0, 6)))
            self.assertEqual(extract.call_count, 1)
        self.assertFalse(list(self.root.rglob("*.png")))
        for tiles, tilemap, palette in chunks[0]:
            self.assertTrue(0 < len(tiles) <= 16384)
            self.assertEqual(len(tilemap), 1280)
            self.assertEqual(len(palette), 256)
        whole = self.root / "full.pcm"
        media.audio_extract.extract_audio_from_video(clip, whole, target_samples=round(6 * 44100 * 1001 / 24000))
        joined = b""
        for start, stop in ((0, 1), (1, 4), (4, 6)):
            part = self.root / "part.pcm"
            obj.pcm(start, stop, part)
            track = part.read_bytes()
            self.assertEqual(track[:8], b"MSU1" + bytes(4))
            joined += track[8:]
        self.assertEqual(joined, whole.read_bytes()[8:])
        self.assertTrue(any(joined))
        for a, b in [(-1, 2), (0, 0), (6, 2), (0, 7)]:
            with self.assertRaises(ValueError):
                list(obj.frames(a, b))
            with self.assertRaises(ValueError):
                obj.pcm(a, b, self.root / "bad.pcm")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
    def test_silent_repeated_frames_and_failed_cleanup(self):
        from cp_video import tile_convert
        clip = self.store / "flat.mkv"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "color=blue:s=80x80:r=24:d=0.5", "-c:v", "ffv1", str(clip)], check=True)
        with patch.object(tile_convert, "convert_frame_to_bytes", side_effect=ValueError("bad frame")):
            with self.assertRaisesRegex(ValueError, "bad frame"):
                media.encode_clip(clip, self.root)
            self.assertFalse(list(self.root.glob("cp-*")))
        with patch.object(tile_convert, "convert_frame_to_bytes",
                          wraps=tile_convert.convert_frame_to_bytes) as convert:
            obj = media.encode_clip(clip, self.root)
            self.assertEqual(convert.call_count, 1)
        self.assertEqual(obj.count, 12)
        dest = self.root / "silent.pcm"
        obj.pcm(0, obj.count, dest)
        self.assertEqual(dest.read_bytes(), b"MSU1" + bytes(4 + round(44100 * 1001 / 2000) * 4))


if __name__ == "__main__":
    unittest.main()
