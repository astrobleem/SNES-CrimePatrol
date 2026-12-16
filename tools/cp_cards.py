"""Encode the original menu and range graphics as MSU-1 chapters."""

from fractions import Fraction
from functools import lru_cache
from io import BytesIO
from itertools import chain, repeat
import logging
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'converter'))
from cp_video import audio_extract, frame_extract, tile_convert
from cp_video.msu_package import MsuFrame
import numpy as np

if __package__:
    from . import cp_art
else:
    import cp_art


LOG = logging.getLogger(__name__)
SAMPLES_PER_FRAME = audio_extract.AUDIO_SAMPLE_RATE / Fraction(frame_extract.TARGET_FPS)
LEAD_IN = 12
ACTIVE_HOLD = 24


def _encode(image):
    # Only encode the distinct poses. The MSU writer can repeat a prepared
    # frame without quantizing and tiling the same picture on every tick.
    with BytesIO() as png:
        image.save(png, 'PNG', compress_level=0)
        png.seek(0)
        return MsuFrame(*tile_convert.convert_frame_to_bytes(
            png, num_palettes=1, max_tiles=512, dither_method='none'))


@lru_cache(maxsize=3)
def _track(count, cue):
    """Build one stereo track per duration, with a soft-edged rising chime."""
    pcm = np.zeros((round(count * SAMPLES_PER_FRAME), 2), dtype='<i2')
    if cue:
        rate = audio_extract.AUDIO_SAMPLE_RATE
        start = round(LEAD_IN * SAMPLES_PER_FRAME)
        for hz, duration in ((659.25, 0.046), (987.77, 0.084)):
            t = np.arange(round(duration * rate)) / rate
            angle = 2 * np.pi * hz * t
            env = np.minimum(1, t / 0.003) * (1 - t / duration) ** 2
            note = 8200 * env * (np.sin(angle) + 0.2 * np.sin(2 * angle))
            pcm[start:start + len(t), :] = note[:, None]
            start += len(t) + round(0.006 * rate)
    return audio_extract.MSU1_AUDIO_HEADER + pcm.tobytes()


def _add(folder, chapters, chapter_id, holds, cue=False):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    count = sum(n for n, _ in holds)
    frames = [repeat(_encode(image), n) for n, image in holds]
    (folder / f'CrimePatrol-{chapter_id}.pcm').write_bytes(_track(count, cue))
    chapters.append((chapter_id, count, chain.from_iterable(frames), b''))


def add_menus(folder, chapters):
    """The engine holds the final screen until input, except for timed misses."""
    for chapter_id in range(14):
        count = 25 if chapter_id in (11, 13) else 1
        _add(folder, chapters, chapter_id, [(count, cp_art.screen(chapter_id))])


def add_range(folder, chapters, index, rect):
    """Append one range drill with a cue on the first active frame."""
    if index % 20 == 0:
        LOG.info('Encoding range graphics from target %d', index + 1)
    holds = [(n, cp_art.target(index, rect, phase))
             for phase, n in enumerate((LEAD_IN, ACTIVE_HOLD, ACTIVE_HOLD))]
    _add(folder, chapters, 32 + index, holds, cue=True)
