"""Exercise real linked MSU-1 methods on a 65C816 CPU with simulated I/O.

Run after a ROM build with matching WLA .sym and py65 + tmr4/py65816
on PYTHONPATH. Usage: python tools/check_msu_runtime.py [build/CrimePatrol.sfc]
This checks code paths and queued DMA descriptors, not PPU/SD timing.
"""
from pathlib import Path
import struct
import sys

from py65816.devices.mpu65c816 import MPU

import cp_campaign


ROM_PATH = Path(sys.argv[1] if len(sys.argv) > 1 else 'build/CrimePatrol.sfc')
ROM = ROM_PATH.read_bytes()
SYMS = {}
ROM_LABELS = {}
# Local symbols are repeated in other object files. Scope to each MSU class.
scope = ''
for line in ROM_PATH.with_suffix('.sym').read_text().splitlines():
    if line.startswith(';') or not line.strip():
        continue
    addr, name = line.split()[:2]
    if name in ('VideoMaskTable.ntsc', 'VideoMaskTable.pal'):
        ROM_LABELS[name] = int(addr.replace(':', ''), 16)
    if name in ('Msu1.init.MTD', 'Msu1.audio.init.MTD'):
        scope = name.split('.init.')[0]
    if scope and name == scope + '.CLS':
        scope = ''
    if not name.startswith('_') or scope:
        SYMS[(scope if name.startswith('_') else '') + name] = int(addr.split(':')[1], 16)

# Direct page for the object. Offsets include the 28-byte iteratorStruct.
DP = 0x400
COUNT, CHAPTERS, FRAME, CHAPTER = [DP+i for i in (0x26, 0x29, 0x2b, 0x32)]
NEXT_CHAPTER, PLAYING, FB1, FB2, VIDEO_MODE = [DP+i for i in (0x3a, 0x3d, 0x48, 0x52, 0x66)]
CLOCK, SCREEN, QUEUE = [SYMS[k] for k in ('GLOBAL.currentFrame','MainScreen','GLOBAL.dmaQueue.1')]
PENDING = SYMS['GLOBAL.msuDmaPending']
SLOT = SYMS['GLOBAL.currentDmaQueueSlot']
# Synthetic data includes a regular video chapter above ID 255.
CHAPTER_COUNT, TEST_CHAPTER = 265, 263
BASE, FIRST = 0xfffc, 0x12000  # table crosses a bank boundary


def header(frame, entries=640, tiles=512, colors=128):
    return struct.pack('<HI', frame, entries | (tiles << 11) | (colors << 22))


class Bus:
    def __init__(self, n=2):
        self.ram = bytearray(1 << 24)
        self.ram[0xc00000:0xc00000+len(ROM)] = ROM
        self.ram[0x8000:0x10000] = ROM[0x8000:0x10000]
        self.ram[PLAYING] = 1
        self.ram[SYMS['GLOBAL.dmaQueueChannel.flag']] = 1
        self.ram[0xc00000 + SYMS['core.input.refresh']] = 0x60 # no controllers
        self.uploads = []
        self.tracks = []
        struct.pack_into('<HBH', self.ram, COUNT, n, 0, CHAPTER_COUNT)
        struct.pack_into('<HI', self.ram, CHAPTER, TEST_CHAPTER, BASE)
        struct.pack_into('<HHH', self.ram, FB1, 0x2000, 0, 0)
        struct.pack_into('<HHH', self.ram, FB2, 0x6000, 0x800, 0)
        self.data = bytearray(FIRST)
        struct.pack_into('<I', self.data, 32 + 4*TEST_CHAPTER, BASE)
        struct.pack_into('<BHB', self.data, BASE, TEST_CHAPTER & 255, n, 0)
        self.data[:31] = b'S-MSU1' + ROM[0xffc0:0xffd5] + struct.pack('<BBH', 5, 24, CHAPTER_COUNT)
        for i in range(n):
            struct.pack_into('<I', self.data, BASE + 4 + i*4, len(self.data))
            self.data += header(i) + bytes(1280 + 16384 + 256)
        self.pos, self.seeks, self.reads = FIRST, [], 0
        self.delay, self.busy, self.audio, self.polls = 0, 0, 0, 0
        self.cpu = MPU(memory=self)
        self.cpu.mode = 0
        self.cpu.pbr, self.cpu.dbr, self.cpu.dpr = 0xc0, 0x7e, DP

    def __getitem__(self, a):
        if a == 0x2000:
            self.polls += 1
            if self.busy:
                self.busy -= 1
                return 0x80
            return self.audio
        if a == 0x2001:
            assert not self.busy
            self.pos += 1
            self.reads += 1
            return self.data[self.pos - 1]
        return self.ram[a]

    def __setitem__(self, a, v):
        self.ram[a] = v
        if a == 0x420b and v == 1:  # MDMAEN, channel 0
            source, bank, length = struct.unpack_from('<HBH', self.ram, 0x4302)
            if source == 0x2001 and bank == 0:
                dest = self.ram[0x4301]
                assert dest in (0x18, 0x22) and self.ram[0x4300] & 8
                self.uploads.append((dest, length))
                self.pos += length
        if a == 0x2005:
            self.tracks.append(struct.unpack_from('<H', self.ram, 0x2004)[0])
        if a == 0x2003:
            self.pos = struct.unpack_from('<I', self.ram, 0x2000)[0]
            self.seeks.append(self.pos)
            self.busy = self.delay

    def call(self, label, a=0, scope='Msu1', error=None):
        c = self.cpu
        c.pc, c.sp, c.p, c.a = SYMS[scope + label], 0x1eff, 0, a
        if label == 'core.nmi.play':
            c.stPush(c.pbr)
            c.stPushWord(0xffff)
            c.stPush(c.p)
        else:
            c.stPushWord(0xfffe)
        for _ in range(700000):
            if c.pc == 0xffff:
                assert error is None and c.sp == 0x1eff
                return bool(c.p & 1)
            if c.pc == SYMS['core.error.trigger']:
                code = c.WordAt(c.sp+3)
                assert error and code == SYMS[error], (label, code)
                return
            c.step()
        raise AssertionError(f'{label} did not return: {c!r}')

    def tick(self, free=16):
        # Fill the queue with unrelated transfers to exercise each failure.
        for slot in range(16 - free):
            p = QUEUE + (self[SLOT] + 8*slot) % 128
            struct.pack_into('<HHBHB', self.ram, p, 2, 0, 0x40, 0x1234, 0x7e)
        self.call('_play')
        transfers = []
        for slot in range(16):
            p = QUEUE + (self[SLOT] + 8*slot) % 128
            length, target, flags, source, bank = struct.unpack_from('<HHBHB', self.ram, p)
            if flags & 0x80:
                assert source == 0x2001 and bank == 0
                transfers.append((length, target, flags))
        self.process_dma()
        return transfers

    def process_dma(self):
        self.call('core.dma.processQueue', scope='')
        assert not self[PENDING]
        self.call('core.nmi.play', scope='')
        assert self[0x212c] == self[SCREEN]


def check_rom():
    assert ROM[0xffc0:0xffd5] == b'CRIME PATROL         '
    assert ROM[0xffd5] == 0x31 and ROM[0xffd9] == 1
    assert len(ROM) == 1024 << ROM[0xffd7]
    complement, checksum = struct.unpack_from('<HH', ROM, 0xffdc)
    assert (complement ^ checksum) == 0xffff and (sum(ROM) & 0xffff) == checksum
    for system, top in (('ntsc', 26), ('pal', 31)):
        b = Bus()
        b.ram[VIDEO_MODE] = int(system == 'pal')
        mask = ROM_LABELS['VideoMaskTable.' + system]
        assert b.ram[mask:mask+13] == bytes([
            top, 0, 255, 127, 1, 0, 33, 1, 0, 224-top-160, 0, 255, 0,
        ])
        # The PPU fetches row scroll+1 on the first scanline. A frame may
        # update only its own hidden layer until its final transfer completes.
        for layer in ('yScrollBG2', 'yScrollBG1'):
            b.tick()
            assert b.cpu.WordAt(SYMS[layer]) + top + 1 == 256
            b.tick()
    print('PASS ROM title, NTSC FastROM header, checksum and 160-line mask/scroll alignment')


def campaign_fixture(rates, custom=False):
    """Model the converter's chapter cuts without generating video or PCM."""
    rows = cp_campaign.records()
    counts = {i: 25 if i in (11, 13) else 1 for i in range(14)}
    counts.update({row[8]: 60 for row in rows})
    failures = {}
    assert len(rates) == 12
    for case, entries in enumerate(cp_campaign.read_cases().values()):
        if not rates[case]:
            continue
        start = 0
        for i, entry in enumerate(entries, cp_campaign.BOUNDS[case]):
            first, stop = cp_campaign.window(entry, rates[case])
            # The last chapter has a tail well beyond the final hit window.
            tail = 140 + case if i + 1 == cp_campaign.BOUNDS[case + 1] else 0
            end = stop + tail
            row = rows[i]
            row[:2] = first - start, stop - start - 1
            counts[row[8]] = end - start
            if row[0] > 48:
                row[7] = 320 + i
                counts[row[7]] = end - first + 48
            start = stop
            # Include the canonical shared failure clips, the two missing
            # Nuclear Plant clips and a deliberately partial Store package.
            if i not in (1, 2, 3, 4, 73, 76) or (custom and i == 1):
                name = 'override' if custom and i < 2 else entry['failure_clip']
                row[9] = failures.setdefault(name, 192 + i)
                counts.setdefault(row[9], 47 + i)
    return counts, cp_campaign.pack(rows, list(map(bool, rates)))


def campaign_bus(counts, metadata=b''):
    """Only expose the directory and chapter 0's one frame pointer on the bus."""
    b = Bus(0)
    slots = max(counts) + 1
    dummy = 32 + 4 * slots
    b.data[29:] = struct.pack('<HB', slots, 0x43 if metadata else 0)
    offset = dummy + 4 + len(metadata)
    for slot in range(slots):
        b.data.extend(struct.pack('<I', offset if slot in counts else dummy))
        if slot in counts:
            offset += 4 + 4 * counts[slot]
    b.data.extend(struct.pack('<I', 0xff) + metadata + struct.pack('<II', 0x100, offset))
    # A warm boot can leave old retry entries beyond this file's last slot.
    dest = SYMS['cpCampaign']
    b.ram[dest:dest+2134] = b'\xa5' * 2134
    dest = SYMS['cpDir']
    b.ram[dest:dest+444*4] = b'\xa5' * (444*4)
    assert b.call('_isMsu1FilePresent') and b.pos == 31
    return b


def check_campaign():
    def embed(table):
        checksum = sum(struct.unpack('<1067H', table)) & 0xffff
        return bytearray(b'CPM1' + table + struct.pack('<H', checksum))

    def load(b, expected, label):
        ok = b.call('_loadCampaign')
        assert b.seeks == [0] and not b.tracks and not b.uploads, label
        if expected is None:
            assert not ok, label
            return
        assert ok, label
        dest = SYMS['cpCampaign']
        actual = b.ram[dest:dest+len(expected)]
        if actual != expected:
            diff = next(i for i, (a, e) in enumerate(zip(actual, expected)) if a != e)
            raise AssertionError((label, 'campaign byte', diff, actual[diff], expected[diff]))

    rates = [30000/1001, 24, 24000/1001, 25, 30, 29.97, 50, 60000/1001, 60,
             15, 15000/1001, 23.976]
    for profile in ([0]*12, [rates[0]] + [0]*11, rates[:9] + [0, 25, 0],
                    *([rate]*12 for rate in rates)):
        counts, expected = campaign_fixture(profile)
        load(campaign_bus(counts), expected, profile)
    b = campaign_bus(counts)
    b.data[36:40] = b.data[40:44]  # Two adjacent non-null pointers coincide.
    load(b, None, 'duplicate chapter pointer')
    del counts[32]
    load(campaign_bus(counts), None, 'missing first encounter')
    print('PASS legacy range, Store, mixed and full campaigns, source rates, retries and shared failures')

    # For two cases, literal 59.94 and 60000/1001 give identical cuts
    # despite one different lead-in each. Prefer the disc clock on legacy
    # media. New metadata unambiguously preserves those two frames.
    profile = [60000/1001 if i in (3, 9) else 0 for i in range(12)]
    counts, disc = campaign_fixture(profile)
    alternate, decimal = campaign_fixture([59.94 if rate else 0 for rate in profile])
    assert counts == alternate and disc != decimal
    load(campaign_bus(counts), disc, 'ambiguous legacy rate')
    load(campaign_bus(counts, embed(decimal)), decimal, 'exact decimal rate')

    # A custom timebase and manually aliased failure cannot be inferred
    # from legacy offsets. Honor an older converter's matched ROM for this
    # case, and recover the exact table with the stock ROM on new media.
    counts, expected = campaign_fixture([31]*12, custom=True)
    load(campaign_bus(counts), None, 'unrecognized legacy clock')
    b = campaign_bus(counts)
    start = 0xc00000 + cp_campaign.OFFSET + len(cp_campaign.MARKER)
    b.ram[start:start+len(expected)] = expected
    load(b, expected, 'legacy ROM with exact settings')
    metadata = embed(expected)
    load(campaign_bus(counts, metadata), expected, 'embedded campaign')
    b = campaign_bus(counts, metadata)
    b.data[32] ^= 4
    load(b, None, 'misplaced chapter zero after metadata')
    metadata[-1] ^= 1
    load(campaign_bus(counts, metadata), None, 'incorrect campaign checksum')
    bad = bytearray(expected)
    struct.pack_into('<H', bad, 2082, 65535)  # Invalid case end with a correct checksum.
    load(campaign_bus(counts, embed(bad)), None, 'invalid encounter index')
    print('PASS embedded custom campaign and checksum rejection, no additional data seeks')


def check_video():
    first = [(1280, 0x800, 0xd0), (8192, 0x6000, 0xd0)]
    second = [(8192, 0x8000, 0xd0), (256, 0, 0xd2)]
    b = Bus()
    assert b.tick() == first and b.tick() == second and b[SCREEN] == 2
    assert b.tick() == [(1280, 0, 0xd0), (8192, 0x2000, 0xd0)]
    assert b.tick() == [(8192, 0x4000, 0xd0), (256, 0, 0xd2)] and b[SCREEN] == 1
    for _ in range(21):
        assert not b.tick()
    assert b.call('_isDone')
    assert b[CLOCK] == 2 and b[FRAME] == 2 and b.reads == 12 and not b.seeks
    # Reject each of the four queue entries in turn, including the final
    # frame's palette. The hidden layer must be reloaded before presentation.
    for failure in range(4):
        b = Bus(n=1)
        assert b.tick(failure if failure < 2 else 16) == first[:failure]
        if failure >= 2:
            assert b.tick(failure-2) == second[:failure-2]
        assert b[SCREEN] == 0 and b[CLOCK] == 0 and not b.call('_isDone')
        assert b.tick() == first and b.tick() == second and b[SCREEN] == 2
        assert b.call('_isDone') and b.seeks == [BASE+4, FIRST] and b.pos == len(b.data)
    b = Bus()
    assert b.tick() == first
    b.call('_pause')
    assert not b.tick() and not b.call('_isDone')
    b.call('_resume')
    assert b.tick() == first and b.tick() == second and b.seeks == [BASE+4, FIRST]
    print('PASS final frame hold, four DMA rejections, pause/resume')


def check_cadence():
    # Use enough frames to distinguish fractional correction from 2:3.
    for pal, step in ((False, 33202), (True, 5617)):
        n = 192
        b = Bus(n)
        b.ram[VIDEO_MODE] = int(pal)
        flips = []
        for tick in range(1, 1 + n*2 + (n*step >> 16)):
            old = b[SCREEN]
            b.tick()
            if b[SCREEN] != old:
                flips.append(tick)
        assert flips == [2 + i*2 + (i*step >> 16) for i in range(n)]
        assert b.call('_isDone') and b.reads == 6*n and not b.seeks
    print('PASS NTSC and PAL 24000/1001 cadence, no steady-state seeks')


def check_legacy():
    b = Bus(n=1)
    b.data[FIRST:] = header(0, tiles=384, colors=32) + bytes(1280 + 384*32 + 64)
    assert b.tick() == [(1280, 0x800, 0xd0), (6144, 0x6000, 0xd0)]
    assert b.cpu.WordAt(SYMS['yScrollBG2']) + 26 + 1 == 256
    assert b.cpu.WordAt(SYMS['yScrollBG1']) == 0
    assert b.tick() == [(6144, 0x7800, 0xd0), (64, 0, 0xd2)]
    assert b.pos == len(b.data) and b[SCREEN] == 2 and b.call('_isDone')
    print('PASS legacy 384-tile two-palette frame')


def check_dma_timing():
    for half in (1, 2):
        b = Bus()
        b.ram[SCREEN] = 0x11  # BG1 + sprites
        if half == 2:
            b.tick()
        b.call('_play')
        assert b[PENDING] and b[SCREEN] == 0x11
        # Missing an IRQ must not queue both halves or read another header.
        queue = bytes(b.ram[QUEUE:QUEUE+128])
        b.call('_play')
        assert b.reads == 6 and b.ram[QUEUE:QUEUE+128] == queue
        b.process_dma()
        if half == 1:
            assert b[SCREEN] == 0x11
            b.tick()
        assert b[SCREEN] == 0x12
        assert b.uploads == [(0x18, 1280), (0x18, 8192), (0x18, 8192), (0x22, 256)]

        for reset in ('core.dma.flushQueue', 'core.dma.resetHardware'):
            b = Bus()
            b.ram[SCREEN] = 0x11
            if half == 2:
                b.tick()
            b.call('_play')
            b.call(reset, scope='')
            assert not b[PENDING]
            b.call('_playVideo', TEST_CHAPTER)
            b.process_dma()
            assert b[SCREEN] == 0x11 and not any(port == 0x22 for port, _ in b.uploads)

    # An ordinary palette write must not toggle video layers.
    b = Bus()
    struct.pack_into('<HHBHB', b.ram, QUEUE, 32, 0, 0xc2, 0x1234, 0x7e)
    b.process_dma()
    assert b[SCREEN] == 0
    b.call('_playVideo', TEST_CHAPTER)
    b.call('_pause')
    for _ in range(3):
        assert not b.tick()
    assert not b[PLAYING] and not b.seeks
    b.call('_resume')
    assert b.tick()
    b.ram[CLOCK+1] = 3
    b.call('_stop')
    assert b.cpu.WordAt(CLOCK) == 0
    print('PASS deferred IRQ, NMI presentation, DMA cancellation, scheduled pause and full clock reset')


def check_loop():
    # isDone must stay clear until the last palette reaches the PPU. Loop
    # using the same object with no extra frame data or intervening blank.
    b = Bus(n=1)
    for i in range(5):
        b.call('_playVideo', TEST_CHAPTER)
        assert not b.call('_isDone')
        assert b.tick()
        b.call('_play')
        assert b[PENDING] and not b.call('_isDone')
        b.process_dma()
        assert b.pos == len(b.data) and b[SCREEN] == (1 if i & 1 else 2)
        if i & 1:
            assert not b.call('_isDone') and not b.tick()
        assert b.call('_isDone')
        b.call('_pause')
        assert not b.call('_isDone')
        b.call('_resume')
        assert b.call('_isDone')
    assert b.seeks == [32 + 4*TEST_CHAPTER, BASE, FIRST] * 5
    print('PASS one-frame clip replay without reading beyond EOF')


def check_chapter():
    b = Bus()
    b.call('_playVideo', CHAPTER_COUNT, error='E_Msu1InvalidChapterRequested')
    assert not b.seeks
    b.call('_playVideo', TEST_CHAPTER)
    b.call('_startNextVideo')
    seeks = [32 + 4*TEST_CHAPTER, BASE, FIRST]
    assert b.seeks == seeks and b.pos == FIRST
    assert b[CLOCK] == 0 and len(b.tick()) == 2 and not b[0x2007]
    assert b.tick() and b[SCREEN] == 2 and not b[0x2007]
    assert b.tick() and b.seeks == seeks
    assert b[0x2004] == (TEST_CHAPTER & 255) and b[0x2005] == 1
    assert b[0x2007] == 1 and b[0x2006] == 255
    for offset in (0, 1):  # mismatched chapter or zero count
        b = Bus()
        struct.pack_into('<H', b.ram, NEXT_CHAPTER, TEST_CHAPTER)
        b.data[BASE+offset] = 0
        b.call('_startNextVideo', error='E_Msu1InvalidChapter')
        assert b.seeks == seeks[:2]*2
    print('PASS chapter seek, bad counts and audio/data independence')


def check_chapter_ids():
    # The on-disk ID byte can collide. Select by the full chapter index,
    # including the two high bits carried into the 32-bit table offset.
    chapters = (0, 256, 65534)
    slots = max(chapters) + 1
    b = Bus(n=1)
    frame = b.data[FIRST:]
    b.data[29:] = struct.pack('<Hx', slots) + bytes(slots * 4)
    offsets = {}
    for chapter in chapters:
        base = len(b.data)
        offsets[chapter] = base
        struct.pack_into('<I', b.data, 32 + 4*chapter, base)
        b.data += struct.pack('<II', (chapter & 255) | (1 << 8), base + 8)
        b.data += frame
    assert b.call('_isMsu1FilePresent')
    assert b.cpu.WordAt(CHAPTERS) == slots
    for chapter, base in offsets.items():
        b.call('_playVideo', chapter)
        assert b.tick() and b.tick()
        assert b.seeks[-3:] == [32 + 4*chapter, base, base + 8]
        assert b.cpu.WordAt(CHAPTER) == chapter
        assert not b.tick() and b.call('_isDone')
    assert b.tracks == list(chapters)
    print('PASS 16-bit chapter and PCM selection for IDs 0, 256 and 65534')


def check_branch():
    # Change from a long video to a shorter response at every boundary:
    # first half queued/drained, first palette queued/drained, PCM playing.
    for cut in range(6):
        b = Bus(n=5)
        b.ram[SCREEN] = 0x10  # OBJ overlay
        b.call('_playVideo', TEST_CHAPTER)
        reply, base, first = 3, len(b.data), len(b.data) + 8
        struct.pack_into('<I', b.data, 32 + 4 * reply, base)
        b.data += struct.pack('<II', reply | (1 << 8), first)
        b.data += header(0, tiles=71, colors=48) + bytes(1280 + 71*32 + 96)
        for _ in range(cut // 2):
            b.tick()
        if cut & 1:
            b.call('_play')
        b.call('_playVideo', reply)
        assert not b[0x2006] and not b[0x2007] and b[CLOCK] == 0
        if b[PENDING]:
            n = len(b.seeks)
            b.call('_play')
            assert len(b.seeks) == n
            b.process_dma()
        layer = b[SCREEN]
        assert layer & 0x10
        assert [t[0] for t in b.tick()] == [1280, 1136]
        assert b[SCREEN] == layer and not b[0x2007]
        assert b.seeks[-3:] == [32 + 4 * reply, base, first]
        assert b.cpu.WordAt(CHAPTER) == reply
        assert [t[0] for t in b.tick()] == [1136, 96]
        assert b[SCREEN] != layer and b[SCREEN] & 0x10
        assert b.pos == len(b.data) and b[CLOCK] == 1
        assert not b.tick() and b.call('_isDone')
        assert b[0x2007] == 1 and b[0x2006] == 255
        assert b[0x2004] == reply and b[0x2005] == 0
        # A pending first frame can be abandoned entirely. Cut 5 has
        # already started PCM, so both selections are expected only there.
        assert b.tracks == ([TEST_CHAPTER, reply] if cut == 5 else [reply])
    # A natural transition from one short clip to another must not cut
    # the outgoing track before its first or last visible frame.
    b = Bus(n=1)
    reply, base = 3, len(b.data)
    struct.pack_into('<I', b.data, 32 + 4 * reply, base)
    b.data += struct.pack('<II', reply | (1 << 8), base + 8)
    b.data += header(0) + bytes(1280 + 16384 + 256)
    assert b.tick() and b.tick() and b.call('_isDone')
    b.call('_playVideo', reply)
    assert b.tick() and b.tracks == [TEST_CHAPTER]
    assert b.tick() and b[0x2006] == 255
    assert not b.tick() and b.tracks == [TEST_CHAPTER, reply]
    print('PASS live branch at all DMA boundaries, HUD retained, natural PCM transitions')


def check_long_clip():
    # Use sparse pointers to cross the 16-bit frame-ID boundary without
    # allocating a gigabyte. Recovery must seek frame 65536, never frame 0.
    for n in (65536, 65537):
        b = Bus()
        b.data[BASE+1:BASE+4] = n.to_bytes(3, 'little')
        frame = BASE + 4 + n*4
        b.data[FIRST:] = bytes(frame - FIRST)
        b.data += header(65535) + bytes(1280+16384+256)
        if n == 65537:
            struct.pack_into('<I', b.data, frame-4, len(b.data))
            b.data += header(0) + bytes(1280+16384+256)
        b.call('_playVideo', TEST_CHAPTER)
        b.call('_startNextVideo')
        b.pos = frame
        b.ram[FRAME:FRAME+3] = (65535).to_bytes(3, 'little')
        assert b.tick() and b.tick()
        assert b.ram[CLOCK:CLOCK+3] == (65536).to_bytes(3, 'little')
        if n == 65537:
            assert not b.call('_isDone') and b.tick()
            b.call('_pause')
            b.call('_resume')
            assert b.tick() and b.tick() and not b.tick()
            assert b.seeks[-2:] == [frame-4, frame+6+1280+16384+256]
        assert b.call('_isDone') and b.pos == len(b.data)
        b.call('_playVideo', TEST_CHAPTER)
        assert not any(b.ram[CLOCK:CLOCK+3]) and not any(b.ram[FRAME:FRAME+3])
    print('PASS 24-bit frame counts, ID wrap, seek recovery and replay')


def check_seek_handoff():
    class SeekBus(Bus):
        def __init__(self):
            super().__init__()
            self.writes = []

        def __setitem__(self, a, v):
            if 0x2000 <= a <= 0x2003:
                self.writes.append((a, self.busy, self.polls))
            super().__setitem__(a, v)

    # Poison the flag and exercise the actual clear routine with the
    # boot-time bounds. The object is replaced on restart, not global RAM.
    b = SeekBus()
    flag = 0x7e0000 + SYMS['GLOBAL.msuDataSeekStarted']
    b.ram[flag] = 0x55
    b.cpu.x = SYMS['VARS']
    b.cpu.y = SYMS['VARS_end'] - SYMS['VARS']
    b.call('ClearWRAM', scope='')
    assert not b[flag]

    # A cold FXPAK may only clear busy when the first address is written.
    b.busy = 70000
    assert b.call('_isMsu1FilePresent') and b.seeks == [0] and b[flag] == 1
    assert len(b.writes) == 4 and b.writes[0][2] == 0x1fff

    # A real campaign cut while DATA_BUSY outlasts the cold grace period.
    b.call('_playVideo', TEST_CHAPTER)
    b.busy = 10000
    b.call('_startNextVideo')
    assert b.seeks == [0, 32 + 4*TEST_CHAPTER, BASE, FIRST]
    assert len(b.writes) == 16 and all(not busy for _, busy, _ in b.writes[4:])

    # No speculative rewind at stop. Revalidate from the header on restart.
    b.call('_stop')
    assert len(b.writes) == 16 and b[flag] == 1
    b.busy = 10000
    assert b.call('_isMsu1FilePresent') and b.seeks[-1] == 0
    assert len(b.writes) == 20 and all(not busy for _, busy, _ in b.writes[16:])

    # A stuck hot seek must report the timeout without even a partial
    # rewrite of the data address or a read from the unready data port.
    b.call('_playVideo', TEST_CHAPTER)
    b.busy = 70000
    polls, reads = b.polls, b.reads
    b.call('_startNextVideo', error='E_Msu1SeekTimeout')
    assert b.polls - polls == 0xfffe and b.reads == reads and len(b.writes) == 20
    print('PASS cold busy, hot chapter cut, stop/restart and stuck-busy address protection')


def check_faults():
    b = Bus()
    b.delay = 10000  # longer than the old $2000 poll budget
    assert b.call('_isMsu1FilePresent') and b.seeks == [0]
    assert b.cpu.WordAt(CHAPTERS) == CHAPTER_COUNT
    b.data[28] = 30  # legacy converters accepted arbitrary FPS labels
    assert b.call('_isMsu1FilePresent')
    for field in (0, 6, 27):  # signature, title, bytes per tile
        b = Bus()
        b.data[field] ^= 1
        assert not b.call('_isMsu1FilePresent') and b.seeks == [0]
    b = Bus()
    b.pos = 0
    assert len(b.tick()) == 2 and b.seeks == [BASE+4, FIRST]
    for bad in (header(1), header(0, tiles=513), header(0, entries=639),
                header(0, colors=144), header(0, colors=0), header(0, tiles=0)):
        b = Bus()
        b.data[FIRST:FIRST+6] = bad
        b.call('_uploadFirstChunk', error='E_Msu1FrameBad')
        assert b.seeks == [BASE+4, FIRST]*8 and not b[QUEUE+4]
    b = Bus()
    b.delay = 70000
    b.call('_isMsu1FilePresent', error='E_Msu1SeekTimeout')
    print('PASS slow/stalled seeks, contiguous file header, transient and persistent frame faults')


def check_audio():
    b = Bus()
    assert b.tick() and b.tick() and b.tick()
    assert b[0x2007] == 1 and b[0x2006] == 255
    b.call('_pause')
    b.call('_resume')
    assert b.tick() and not b[0x2007] and not b[0x2006]
    assert b.tick() and b[0x2007] == 1 and b[0x2006] == 255
    # A delayed PLAY indication must not mute the freshly started track.
    b = Bus()
    b.call('_playAudio', 0)
    for _ in range(3):
        b.call('_checkTrackEnd')
        assert b[0x2006] == 255
    b.audio = 16
    b.call('_checkTrackEnd')
    assert b[0x2006] == 255
    b.audio = 0
    b.call('_checkTrackEnd')
    assert not b[0x2006]
    # A menu can hold its final still while the audio finishes.
    b = Bus(n=1)
    assert b.tick() and b.tick() and b.call('_isDone')
    b.audio = 16
    for _ in range(6):
        assert not b.tick() and b[0x2006] == 255
    b.audio = 0
    assert not b.tick() and b[0x2006] == 0
    for scope in ('Msu1', 'Msu1.audio'):
        for status in (0, 8, 64):
            b = Bus()
            b.audio = status
            b.call('_playAudio', 900, scope)
            assert b.tracks == [900]
            assert b[0x2006] == (0 if status else 255)
            if status == 64:
                assert b.polls == 65535
            b.call('_resume', scope=scope)
            assert b[0x2006] == (0 if status else 255)
    print('PASS audio start, missing track and permanent AUDIO_BUSY in both classes')


if __name__ == '__main__':
    check_rom()
    check_campaign()
    check_video()
    check_legacy()
    check_dma_timing()
    check_cadence()
    check_loop()
    check_long_clip()
    check_chapter()
    check_chapter_ids()
    check_branch()
    check_seek_handoff()
    check_faults()
    check_audio()
