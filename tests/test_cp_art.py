"""The menus and drills must survive the SNES encoder without distortion."""

import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'converter')]

import cp_art
import cp_cards
from cp_video import preview, tile_convert


class ArtworkTests(unittest.TestCase):
    def test_menu_round_trip(self):
        for card in range(16):
            with self.subTest(card=card):
                source = cp_art.screen(card)
                file = io.BytesIO()
                source.save(file, 'PNG')
                file.seek(0)
                encoded = tile_convert.convert_frame_to_bytes(file, num_palettes=1)
                self.assertLessEqual(len(encoded[0]), 512 * 32)
                self.assertEqual(preview.reconstruct_to_pil(*encoded).tobytes(), source.tobytes())

    def test_range_matches_input_normalization(self):
        zones = json.loads((ROOT / 'data/crimepatrol/hotspots.json').read_text(encoding='utf-8'))
        for index, zone in enumerate(zones):
            with self.subTest(zone=index):
                rect = tuple(zone[name] for name in ('left', 'right', 'top', 'bottom'))
                x = [i for i in range(256) if rect[0] <= (100 * i + 127) // 255 <= rect[1]]
                y = [i for i in range(160) if rect[2] <= (100 * i + 79) // 159 <= rect[3]]
                self.assertEqual(cp_art._bounds(rect), (x[0], y[0], x[-1], y[-1]))
                active = cp_art.target(index, rect, 1)
                self.assertIsNotNone(active.getcolors(15))
                # Every pixel across the bright surface can be selected.
                surface = active.crop((x[0], y[0], x[-1] + 1, y[-1] + 1))
                for _, color in surface.getcolors():
                    self.assertIn(color, (cp_art.GOLD, cp_art.LEMON, cp_art.WHITE,
                                          cp_art.RED, cp_art.ORANGE))

    def test_training_targets(self):
        for i in range(124, 130):
            rect = (41, 54, 38, 64)
            a, b, c = (cp_art.target(i, rect, phase) for phase in range(3))
            self.assertNotEqual(a.tobytes(), b.tobytes())
            self.assertNotEqual(b.tobytes(), c.tobytes())


class CardTests(unittest.TestCase):
    def test_menu_lengths_and_silence(self):
        with tempfile.TemporaryDirectory() as tmp:
            chapters = []
            cp_cards.add_menus(tmp, chapters)
            self.assertEqual([entry[0] for entry in chapters], list(range(14)))
            for number, count, frames, audio in chapters:
                self.assertEqual(count, 25 if number in (11, 13) else 1)
                self.assertEqual(len(list(frames)), count)
                self.assertEqual(audio, b'')
                track = (Path(tmp) / f'CrimePatrol-{number}.pcm').read_bytes()
                samples = round(44100 * count * 1001 / 24000)
                self.assertEqual(track, b'MSU1' + bytes(4 + 4 * samples))

    def test_activation_cue_and_holds(self):
        with tempfile.TemporaryDirectory() as tmp:
            chapters = []
            cp_cards.add_range(tmp, chapters, 124, (44, 56, 41, 59))
            number, count, frames, audio = chapters[0]
            self.assertEqual((number, count, audio), (156, 60, b''))
            frames = list(frames)
            self.assertEqual(frames, [frames[0]] * 12 + [frames[12]] * 24 + [frames[36]] * 24)
            self.assertEqual(len({frames[i].tiles for i in (0, 12, 36)}), 3)
            track = (Path(tmp) / 'CrimePatrol-156.pcm').read_bytes()
            self.assertEqual(track[:8], b'MSU1' + bytes(4))
            self.assertEqual(len(track), 8 + 4 * round(44100 * 60 * 1001 / 24000))
            start = 8 + 4 * round(44100 * 12 * 1001 / 24000)
            self.assertFalse(any(track[8:start]))
            self.assertTrue(any(track[start:start + 400]))
            self.assertFalse(any(track[start + 44100:]))


if __name__ == '__main__':
    unittest.main()
