#!/usr/bin/env python3
"""Drive the generated Crime Patrol campaign in a Snes9x libretro core.

Run from the source tree after building both ROM and test media:
    python tools/check_cp_player.py /path/to/snes9x_libretro.so

For a build with local Electronics Store footage including its first miss:
    python tools/check_cp_player.py /path/to/snes9x_libretro.so --only store --folder package
For a full package made with build_campaign.py --media:
    python tools/check_cp_player.py /path/to/snes9x_libretro.so --only movies --folder package

Inputs are delivered only through libretro. WRAM is observed through the
linked ROM's WLA symbol file. No state or pointer values are injected.
"""

import argparse
import ctypes as c
import itertools
import json
import os
from pathlib import Path
import struct
import sys

import numpy as np

import cp_art

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'converter'))
from cp_video.preview import reconstruct_to_pil

# libretro.h IDs. Snes9x registers Scope and Justifier as lightgun subclasses 1 and 2.
PAD, MOUSE, LIGHTGUN, SCOPE, JUSTIFIER = 1, 2, 4, 0x104, 0x204
B, Y, SELECT, START, UP, DOWN, LEFT, RIGHT, A = range(9)
M_LEFT, M_RIGHT = 2, 3
FIRE, CURSOR, PAUSE, OFFSCREEN = 2, 3, 6, 15
GUN_START = PAUSE  # Lightgun Start is the Scope's Pause button.
SYSTEM_RAM = 2

TITLE, DIFFICULTY, CASES, PLAY, FAIL, CONTINUE, OVER, WIN, HELP, CLEAR, TRAINED = range(11)


def read_symbols(path):
    """WLA emits absolute WRAM labels as bbbb:7exxxx or bbbb:7fxxxx."""
    symbols = {}
    for line in path.read_text().splitlines():
        if line[4:7] in (':7e', ':7f'):
            addr, name = line.split()[:2]
            symbols[name] = int(addr.split(':')[1], 16) - 0x7e0000
    return symbols


class GameInfo(c.Structure):
    _fields_ = [('path', c.c_char_p), ('data', c.c_void_p), ('size', c.c_size_t), ('meta', c.c_char_p)]


class Console:
    """Minimal libretro frontend. Ports in the callback are zero-based."""

    def __init__(self, core_path, path, symbols, ports):
        self.symbols = symbols
        self.path = path
        self.ports = ports
        self.tick_count = 0
        self.frame = None
        self.peak = 0
        self.buttons = {}
        self.aim = (128, 80)
        self.callbacks = []
        core = self.core = c.CDLL(str(core_path.resolve()))
        ptr, ui, size = c.c_void_p, c.c_uint, c.c_size_t

        def register(name, fn, *types):
            callback = c.CFUNCTYPE(*types)(fn)
            self.callbacks.append(callback)
            getattr(core, 'retro_set_' + name)(callback)

        def environment(cmd, data):
            if cmd == 15 and data:  # RETRO_ENVIRONMENT_GET_VARIABLE
                option = (c.c_char_p * 2).from_address(data)
                if option[0] in (b'snes9x_superscope_crosshair', b'snes9x_justifier1_crosshair'):
                    # Compare the actual game reticle without the host overlay.
                    option[1] = b'0'
                    return True
            return cmd in (10, 11, 18, 35, 36)

        register('environment', environment, c.c_bool, ui, ptr)
        register('video_refresh', self.video, None, ptr, ui, ui, size)
        register('audio_sample', lambda l, r: None, None, c.c_int16, c.c_int16)
        register('audio_sample_batch', self.audio, size, ptr, size)
        register('input_poll', lambda: None, None)
        register('input_state', lambda p, d, i, b: self.buttons.get((p, d, b), 0),
                 c.c_int16, ui, ui, ui, ui)
        rom = path.read_bytes()
        checksum = sum(rom) & 0xffff
        if struct.unpack_from('<HH', rom, 0xffdc) != (checksum ^ 0xffff, checksum):
            raise AssertionError('Invalid HiROM checksum')
        core.retro_init()
        self.buf = c.create_string_buffer(rom)
        info = GameInfo(os.fsencode(path.resolve()), c.addressof(self.buf), len(rom), None)
        core.retro_load_game.restype = c.c_bool
        if not core.retro_load_game(c.byref(info)):
            core.retro_deinit()
            raise RuntimeError('Snes9x failed to load ROM')
        self.pal = bool(core.retro_get_region())
        self.height = 224
        core.retro_get_memory_data.restype = ptr
        core.retro_get_memory_size.restype = size
        addr = core.retro_get_memory_data(SYSTEM_RAM)
        if not addr or core.retro_get_memory_size(SYSTEM_RAM) < 0x20000:
            self.close()
            raise RuntimeError('Snes9x did not expose WRAM')
        self.ram = (c.c_ubyte * 0x20000).from_address(addr)
        for index, device in enumerate(ports):
            core.retro_set_controller_port_device(index, device)

    def video(self, data, width, height, pitch):
        if data:
            self.height = height
            pixels = (c.c_uint16 * (height * pitch // 2)).from_address(data)
            self.frame = np.ctypeslib.as_array(pixels).reshape(height, -1)[:, :width].copy()

    def audio(self, data, n):
        if n:
            samples = (c.c_int16 * (n * 2)).from_address(data)
            self.peak = max(self.peak, int(np.abs(np.ctypeslib.as_array(samples)).max()))
        return n

    def close(self):
        self.core.retro_unload_game()
        self.core.retro_deinit()

    def word(self, name):
        return struct.unpack_from('<H', self.ram, self.symbols[name])[0]

    def position(self):
        return self.word('pointerPixelX'), self.word('pointerPixelY')

    def check_reticle(self):
        x, y = self.position()
        # The gold center of the sprite must land on the selectable pixel.
        pixel = self.frame[self.word('pointerTop') + y, x]
        self.require(pixel & 0xffdf == 0xfe8b, f'Wrong reticle center at {(x, y)}')

    def require(self, condition, message):
        if not condition:
            fields = ('cpState', 'cpPage', 'cpCase', 'cpCleared', 'cpIndex', 'cpActive',
                      'cpHit', 'cpScore', 'cpLives', 'cpAmmo', 'cpContinues', 'cpPaused',
                      'pointerDevice', 'pointerPixelX', 'pointerPixelY', 'GLOBAL.currentChapter',
                      'GLOBAL.currentFrame')
            details = ' '.join(f'{k}={self.word(k)}' for k in fields if k in self.symbols)
            raise AssertionError(f'Tick {self.tick_count} on ports {self.ports}: {message}\n{details}')

    def tick(self, *, pad=(), mouse=(), delta=(0, 0), scope=(), justifier=(), aim=None):
        self.buttons.clear()
        for p, device in enumerate(self.ports):
            if device == PAD:
                self.buttons.update({(p, PAD, button): 1 for button in pad})
            elif device == MOUSE:
                self.buttons[p, MOUSE, 0], self.buttons[p, MOUSE, 1] = delta
                self.buttons.update({(p, MOUSE, button): 1 for button in mouse})
            elif device in (SCOPE, JUSTIFIER):
                # The Justifier samples the beam between button presses too.
                if aim is not None:
                    self.aim = aim
                buttons = scope if device == SCOPE else justifier
                # Send the centre of each pixel in libretro's full-screen coordinates.
                top = self.word('pointerTop')
                self.buttons[p, LIGHTGUN, 13] = int((self.aim[0] + 0.5) * 65535 / 256) - 32767
                self.buttons[p, LIGHTGUN, 14] = int((self.aim[1] + top + 0.5) * 65535 / self.height) - 32767
                self.buttons.update({(p, LIGHTGUN, button): 1 for button in buttons})
        self.core.retro_run()
        self.tick_count += 1

    def idle(self, ticks=5):
        for _ in range(ticks):
            self.tick()

    def wait(self, limit=240, **fields):
        for _ in range(limit):
            if all(self.word(k) == v for k, v in fields.items()):
                return
            self.tick()
        self.require(False, f'Timed out waiting for {fields}')

    def card(self, chapter, label):
        # Art can be identical across a chapter boundary. The ROM discards
        # button edges until the new chapter has completed its first frame.
        self.wait(**{'GLOBAL.currentChapter': chapter})
        if not self.word('GLOBAL.currentFrame'):
            self.wait(**{'GLOBAL.currentFrame': 1})
        self.wait_art(cp_art.screen(chapter), label)

    def wait_art(self, image, label, limit=40):
        """Check the actual PPU output, excluding the movable OBJ cursor."""
        # Snes9x sends RGB565. Green has one extra bit compared to CGRAM.
        r, g, b = np.rint(np.asarray(image) * (31 / 255)).astype('uint16').transpose(2, 0, 1)
        expected = (r << 11) | (g << 6) | b
        top = self.word('pointerTop')
        best = expected.size
        for _ in range(limit):
            wrong = (self.frame[top:top + 160] & 0xffdf) != expected
            x, y = self.position()
            wrong[max(0, y-7):y+9, max(0, x-7):x+9] = False
            best = min(best, np.count_nonzero(wrong))
            if not best:
                return
            self.tick()
        self.require(False, f'{label} never displayed correctly ({best} pixels differ)')

    def tap(self, **inputs):
        self.tick(**inputs)
        self.idle(5)

    def move(self, x, y):
        """Mouse deltas are signed magnitudes limited to 127 per packet."""
        for _ in range(6):
            old_x, old_y = self.position()
            if (x, y) == (old_x, old_y):
                return
            delta = tuple(max(-127, min(127, d)) for d in (x - old_x, y - old_y))
            self.tick(delta=delta)
            self.idle(3)
        self.require(self.position() == (x, y), f'Expected pointer at {(x, y)}')

    def click(self, x, y):
        self.move(x, y)
        self.tap(mouse=(M_LEFT,))

    def boot(self):
        self.idle(100)
        self.require(self.frame is not None and self.frame.shape == (224, 256),
                     'Expected 256x224 output')
        self.require(self.word('cpState') == TITLE and self.frame.any(), 'Expected visible title')
        self.require(self.word('pointerTop') == (31 if self.pal else 26), 'Incorrect video origin')


def check_pad(g):
    g.wait(pointerDevice=0, pointerPixelX=128, pointerPixelY=80)
    g.card(0, 'Title')
    title = g.frame
    for _ in range(8):
        g.tick(pad=(RIGHT,))
    g.idle()
    g.wait(pointerPixelX=152, pointerPixelY=80)
    g.check_reticle()
    y = g.word('pointerTop') + 80
    for x in (128, 152):
        patch = np.s_[y-7:y+8, x-7:x+8]
        g.require(np.count_nonzero(title[patch] != g.frame[patch]) > 10,
                  f'Reticle did not redraw at x={x}')
    g.tap(pad=(Y, LEFT))
    g.wait(pointerPixelX=151)
    g.tap(pad=(START,))
    g.wait(cpState=DIFFICULTY)
    g.card(1, 'Difficulty')
    g.tap(pad=(B,))
    g.wait(cpState=TITLE)
    # Reach the first target with just the D-pad, including fine movement.
    for _ in range(32):
        g.tick(pad=(LEFT,))
    g.tap(pad=(START,))
    g.wait(cpState=DIFFICULTY)
    g.tap(pad=(A,))
    g.wait(cpState=CASES)
    g.tap(pad=(A,))
    g.wait(cpState=PLAY, cpIndex=0)
    for _ in range(48):
        g.tick(pad=(RIGHT,))
    for _ in range(7):
        g.tick(pad=(UP,))
    g.wait(cpActive=1, pointerPixelX=199, pointerPixelY=59)
    g.tap(pad=(A,))
    g.wait(cpScore=100, cpAmmo=5)
    g.tap(pad=(B,))
    g.wait(cpAmmo=6)


def check_mouse(g):
    for x, y, value in ((0, 0, 0), (255, 159, 100)):
        g.move(x, y)
        g.tap(delta=((-50, -50) if value == 0 else (50, 50)))
        g.wait(mouseDetected=2, pointerDevice=1, pointerPixelX=x, pointerPixelY=y,
               pointerNormX=value, pointerNormY=value)
        g.check_reticle()
    g.click(208, 126)
    g.wait(cpState=HELP)
    g.card(9, 'Controls')
    g.tap(mouse=(M_RIGHT,))
    g.wait(cpState=TITLE)
    g.click(48, 126)
    g.wait(cpState=DIFFICULTY)
    g.click(180, 90)
    g.wait(cpState=CASES)
    g.click(48, 88)
    g.wait(cpState=PLAY, cpActive=1, cpLives=3, cpAmmo=6, cpContinues=7)

    g.tick(mouse=(M_LEFT, M_RIGHT))
    g.tick(mouse=(M_LEFT,))
    g.idle()
    g.wait(cpPaused=1)
    frame = g.word('GLOBAL.currentFrame')
    g.idle(40)
    g.require(frame == g.word('GLOBAL.currentFrame'), 'Video advanced while paused')
    g.tick(mouse=(M_LEFT, M_RIGHT))
    g.tick(mouse=(M_RIGHT,))
    g.idle()
    g.wait(cpPaused=0, cpAmmo=6, cpState=PLAY, cpActive=1)

    # This edge is inside the assisted rectangle but outside the arcade one.
    # Let the second attempt time out, then check both continue options.
    for credits in (7, 6):
        for lives in (3, 2, 1):
            g.wait(cpState=PLAY, cpActive=1, cpIndex=0, cpLives=lives, cpContinues=credits)
            if lives != 2:
                g.click(176, 59)
            g.wait(cpState=FAIL, cpScore=0)
            g.card(11, 'Missed')
        g.wait(cpState=CONTINUE, cpContinues=credits)
        g.card(6, 'Continue')
        if credits == 7:
            g.click(60, 90)
        else:
            g.tap(mouse=(M_RIGHT,))
    g.wait(cpState=OVER)
    g.card(7, 'Game over')
    g.tap(mouse=(M_LEFT,))
    g.wait(cpState=TITLE)


def check_scope(g):
    g.wait(scopeDetected=1)
    for x, y in ((0, 0), (255, 159), (219, 108), (38, 51)):
        g.tap(scope=(CURSOR,), aim=(x, y))
        g.wait(pointerDevice=2, pointerPixelX=x, pointerPixelY=y, cpState=TITLE)
        g.check_reticle()
    # A deliberate miss of the calibration pip should be subtracted later.
    g.tap(pad=(SELECT,), scope=(FIRE,), aim=(130, 77))
    g.wait(cpState=TITLE, scopeOffsetX=0xfffe, scopeOffsetY=3,
           pointerPixelX=128, pointerPixelY=80)
    for x, y, state in ((48, 126, DIFFICULTY), (60, 90, CASES), (48, 88, PLAY)):
        g.tap(scope=(FIRE,), aim=(x + 2, y - 3))
        g.wait(cpState=state, pointerPixelX=x, pointerPixelY=y)
    g.wait(cpIndex=0, cpActive=1)
    g.tap(scope=(PAUSE,))
    g.wait(cpPaused=1)
    g.tap(scope=(PAUSE,))
    g.wait(cpPaused=0)
    g.tap(scope=(FIRE,), aim=(178, 56))
    g.wait(cpScore=100, cpAmmo=5, pointerDevice=2, pointerPixelX=176, pointerPixelY=59)
    g.tap(scope=(OFFSCREEN, FIRE))
    g.wait(cpAmmo=6, cpScore=100)


def check_justifier(g):
    g.wait(justifierDetected=1, scopeDetected=0)
    # Only the blue gun is connected. Tracking must work with no trigger.
    for x, y in ((0, 0), (255, 159), (219, 108), (38, 51)):
        g.tick(aim=(x, y))
        g.idle(5)
        g.wait(pointerDevice=3, pointerPixelX=x, pointerPixelY=y, cpState=TITLE, limit=4)
        g.check_reticle()

    # Moving off-screen from Play and firing in the same frame must not select it.
    # Eleven frames per attempt exercise both phases of the gun selection.
    g.tick(aim=(48, 126))
    for _ in range(2):
        g.idle(5)
        g.require(g.position() == (48, 126), 'Expected to be aiming at Play')
        g.tick(justifier=(OFFSCREEN, FIRE))
        for _ in range(5):
            g.tick(justifier=(OFFSCREEN,))
        g.require(g.word('cpState') == TITLE, 'Off-screen trigger clicked the last target')

    for _ in range(3):
        g.tick(pad=(SELECT,))
    g.require(g.word('scopeCalibrating'), 'Select did not arm Justifier calibration')
    g.tap(pad=(SELECT,), justifier=(FIRE,), aim=(130, 77))
    g.wait(cpState=TITLE, scopeOffsetX=0xfffe, scopeOffsetY=3,
           pointerPixelX=128, pointerPixelY=80, scopeCalibrating=0, limit=12)
    for x, y, state in ((48, 126, DIFFICULTY), (60, 90, CASES), (48, 88, PLAY)):
        # A tap at a new position must never reuse the previous beam.
        g.tap(justifier=(FIRE,), aim=(x + 2, y - 3))
        g.wait(cpState=state, pointerPixelX=x, pointerPixelY=y, limit=24)
    g.wait(cpIndex=0, cpActive=1)
    for _ in range(8):
        g.tick(justifier=(GUN_START,))
    g.idle()
    g.wait(cpPaused=1, limit=6)
    g.tap(justifier=(GUN_START,))
    g.wait(cpPaused=0, limit=6)

    x, y = 176, 59
    g.tick(aim=(x + 2, y - 3))
    g.wait(pointerPixelX=x, pointerPixelY=y, limit=8)
    # Holding the trigger through several blue/pink selections spends one round.
    for _ in range(12):
        g.tick(justifier=(FIRE,))
    g.idle()
    g.wait(cpScore=100, cpAmmo=5, pointerDevice=3, pointerPixelX=x, pointerPixelY=y, limit=8)
    g.tick(justifier=(OFFSCREEN, FIRE))
    for _ in range(5):
        g.tick(justifier=(OFFSCREEN,))
    g.wait(cpAmmo=6, cpScore=100, cpLives=3, limit=8)


def center(rect):
    left, right, top, bottom = rect
    return round((left + right) * 255 / 200), round((top + bottom) * 159 / 200)


def hit(g, index, rect, score):
    g.wait(cpState=PLAY, cpIndex=index)
    g.wait_art(cp_art.target(index, rect, 0), f'Preview {index}')
    g.require(not g.word('cpActive'), 'Input window began during preview')
    g.peak = 0
    if g.word('cpAmmo') == 0:
        g.tap(mouse=(M_RIGHT,))
        g.wait(cpAmmo=6)
    g.move(*center(rect))
    g.wait(cpActive=1, cpIndex=index)
    g.check_reticle()
    g.wait_art(cp_art.target(index, rect, 1), f'Active target {index}', limit=1)
    g.wait_art(cp_art.target(index, rect, 2), f'Late target {index}', limit=120)
    g.require(g.word('cpActive'), 'Input window ended too early')
    g.require(g.word('GLOBAL.currentChapter') == 32 + index, 'Incorrect range chapter')
    g.require(g.peak > 500, f'Missing range cue on target {index}')
    g.tap(mouse=(M_LEFT,))
    g.wait(cpScore=score, cpHit=1, cpActive=0, limit=20)


def check_training(g):
    from cp_campaign import TRAINING
    g.click(128, 126)
    g.wait(cpCase=12, cpState=PLAY, cpActive=1)
    g.click(20, 130)
    g.wait(cpState=FAIL, cpLives=3, cpScore=0)
    g.card(13, 'Training miss')
    for offset, rect in enumerate(TRAINING):
        hit(g, 124 + offset, rect, 100 * (offset + 1))
    g.wait(cpState=TRAINED, cpScore=600, cpLives=3)
    g.card(12, 'Training cleared')
    g.tap(mouse=(M_LEFT,))
    g.wait(cpState=TITLE)


def movie_frame(path, chapter, frame):
    """Independently read one frame from the MSU pointer tables and decode its pixels."""
    with path.open('rb') as stream:
        stream.seek(32 + 4 * chapter)
        chapter_pos, = struct.unpack('<I', stream.read(4))
        stream.seek(chapter_pos + 4 + 4 * frame)
        frame_pos, = struct.unpack('<I', stream.read(4))
        stream.seek(frame_pos)
        index, lengths = struct.unpack('<HI', stream.read(6))
        if index != frame:
            raise ValueError(f'Wrong frame ID in chapter {chapter}: expected {frame}, got {index}')
        tilemap = stream.read((lengths & 0x7ff) * 2)
        tiles = stream.read(((lengths >> 11) & 0x7ff) * 32)
        palette = stream.read((lengths >> 22) * 2)
    return reconstruct_to_pil(tiles, tilemap, palette)


def movie_window(g, index, rect, row, retry=False):
    chapter = 320 if retry else 32 + index
    first = 48 if retry else row['first']
    last = first + row['last'] - row['first']
    g.wait(cpState=PLAY, cpIndex=index, **{'GLOBAL.currentChapter': chapter})
    g.peak = 0
    # Some windows are only three frames long. Move and reload during lead-in.
    g.move(*center(rect))
    if not g.word('cpAmmo'):
        g.tap(mouse=(M_RIGHT,))
        g.wait(cpAmmo=6)
    g.wait(limit=4 * first + 50, cpActive=1)
    g.require(g.word('cpClock') == first and g.word('cpLast') == last,
              f'Expected frames {first}..{last} in chapter {chapter}')
    image = movie_frame(g.path.with_suffix('.msu'), chapter, first)
    g.wait_art(image, f'Chapter {chapter} frame {first}', limit=1)


def hit_movie(g, index, rect, score, report):
    row = report['windows'][index]
    chapter = row['chapter']
    count = report['chapters'][str(chapter)]
    movie_window(g, index, rect, row)
    g.tick(mouse=(M_LEFT,))
    g.wait(cpHit=1, cpScore=score, cpActive=0, limit=5)
    g.tick()
    if count > row['last'] + 3:
        # A successful click must leave the mission outro playing to the end.
        g.wait(limit=4 * count, cpIndex=index, cpHit=1, cpClock=count - 2)
        image = movie_frame(g.path.with_suffix('.msu'), chapter, count - 2)
        g.wait_art(image, f'Chapter {chapter} outro', limit=1)


def check_store(g):
    """Exercise normal video, timeout, failure clip, short retry, and the case outro."""
    report = json.loads((g.path.parent / 'campaign.json').read_text(encoding='utf-8'))
    rows = report['windows'][:5]
    g.require(rows[0].get('retry_chapter') == 320 and rows[0]['failure_chapter'] == 192,
              'Store test needs the Electronics Store mission and its first failure video')
    msu = g.path.with_suffix('.msu')
    g.click(48, 126)
    g.wait(cpState=DIFFICULTY)
    g.click(180, 90)
    g.wait(cpState=CASES, cpDifficulty=2)
    g.click(48, 88)
    # Let the first target expire. Play all five successfully after retrying.
    for i in (-1, 0, 1, 2, 3, 4):
        index = max(i, 0)
        row = rows[index]
        movie_window(g, index, row['rect'], row, retry=(i == 0))
        g.require(g.peak > 500, f'Silent playback before window {index}')
        if i < 0:
            g.wait(cpState=FAIL, cpLives=2, cpScore=0, **{'GLOBAL.currentChapter': 192})
            g.wait_art(movie_frame(msu, 192, 7), 'Failure video')
        else:
            g.tap(mouse=(M_LEFT,))
            g.wait(cpHit=1, cpScore=100 * (index + 1), cpLives=2)
    g.wait(limit=800, cpState=CLEAR, cpScore=500, cpCleared=1)
    g.card(10, 'Case cleared')
    g.tap(mouse=(M_LEFT,))
    g.wait(cpState=CASES)


def check_movies(g):
    report = json.loads((g.path.parent / 'campaign.json').read_text(encoding='utf-8'))
    g.require(report['mode'] == 'media' and not report['range_cases'],
              'Movies test needs a complete build with all twelve video cases')
    check_campaign(g, report)


def check_campaign(g, report=None):
    # Derive expectations directly from the supplied reference, independently
    # of the generated binary records and ROM progression code.
    rows = json.loads((ROOT / 'data/crimepatrol/hotspots.json').read_text())
    cases = itertools.groupby(enumerate(rows),
                              key=lambda item: item[1]['failure_clip'].rsplit('/', 1)[0])
    g.click(48, 126)
    g.wait(mouseDetected=1, cpState=DIFFICULTY)
    g.click(180, 90)
    score = 0
    for case, (name, encounters) in enumerate(cases):
        rank, slot = divmod(case, 3)
        g.wait(cpState=CASES, cpPage=rank, cpCleared=(1 << slot) - 1)
        if slot == 0:
            g.card(2 + rank, f'Case selection {rank}')
        else:
            g.idle()
        if slot == 1:
            g.click(48, 88)
            g.require(g.word('cpState') == CASES, 'Allowed replay of a completed card')
        g.click(48 + 80 * slot, 88)
        g.wait(cpState=PLAY, cpCase=case)
        for index, row in encounters:
            score += row['score_delta']
            rect = tuple(row[k] for k in ('left', 'right', 'top', 'bottom'))
            if report:
                hit_movie(g, index, rect, score, report)
            else:
                hit(g, index, rect, score)
        print(f'  {name}   {score}', file=sys.stderr)
        if case < 11:
            g.wait(cpState=CLEAR, cpScore=score, cpLives=3)
            g.card(10, 'Case cleared')
            g.tap(mouse=(M_LEFT,))
    g.wait(cpState=WIN, cpScore=12400, cpLives=3, cpContinues=7)
    g.card(8, 'Patrol complete')
    g.tap(mouse=(M_LEFT,))
    g.wait(cpState=TITLE)


TESTS = {
    'pad': ((PAD, 0), check_pad),
    'mouse': ((PAD, MOUSE), check_mouse),
    'scope': ((PAD, SCOPE), check_scope),
    'justifier': ((PAD, JUSTIFIER), check_justifier),
    'training': ((MOUSE, 0), check_training),
    'campaign': ((MOUSE, 0), check_campaign),
}
MEDIA_TESTS = {'store': ((MOUSE, 0), check_store), 'movies': ((MOUSE, 0), check_movies)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path, help='Snes9x libretro shared library')
    parser.add_argument('--folder', type=Path, default=ROOT / 'distribution',
                        help='Directory containing the built ROM, MSU and PCM tracks')
    parser.add_argument('--rom', type=Path, help='Override the default CrimePatrol.sfc file')
    parser.add_argument('--symbols', type=Path, default=ROOT / 'build/CrimePatrol.sym')
    parser.add_argument('--only', choices=[*TESTS, *MEDIA_TESTS])
    args = parser.parse_args()
    symbols = read_symbols(args.symbols)
    tests = MEDIA_TESTS if args.only in MEDIA_TESTS else TESTS
    rom = args.rom or (args.folder / 'CrimePatrol.sfc')
    for name, (ports, test) in tests.items():
        if args.only and name != args.only:
            continue
        game = Console(args.core, rom, symbols, ports)
        try:
            game.boot()
            test(game)
            print(f'PASS {name} ({game.tick_count} frames)', file=sys.stderr)
        finally:
            game.close()


if __name__ == '__main__':
    main()
