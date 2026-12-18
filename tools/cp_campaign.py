"""Compile the fixed-size timed encounter table shared by WLA and the media builder."""
from fractions import Fraction
import itertools
import json
from math import ceil
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
HOTSPOTS = ROOT / 'data/crimepatrol/hotspots.json'
TRAINING = [(41,59,35,65), (12,27,17,43), (71,86,18,44),
            (26,43,59,86), (62,79,54,81), (43,57,38,62)]
ROW = struct.Struct('<HHBBBBHHHH')
MARKER = b'CPDATA01'
AUTO_MARKER = b'CPAUTO01'
# Legacy MSUs omit the source clock. Check each case against the exact
# chapter and retry lengths for the rates used in disc captures and rips.
LEGACY_RATES = (Fraction(30000, 1001), 30, Fraction(24000, 1001), 24, 25,
                Fraction(60000, 1001), 60, 50, 15, Fraction(15000, 1001),
                Fraction('29.97'), Fraction('23.976'), Fraction('59.94'))
OFFSET = 0xe0000
BOUNDS = (0, 5, 12, 17, 25, 33, 36, 43, 54, 60, 65, 102, 124, 130)


def read_cases():
    source = json.loads(HOTSPOTS.read_text(encoding='utf-8'))
    cases = {k: list(g) for k, g in itertools.groupby(
        source, lambda r: r['failure_clip'].rsplit('/', 1)[0])}
    if tuple(itertools.accumulate(map(len, cases.values()))) != BOUNDS[1:-1]:
        raise ValueError('Unexpected case order or number of encounters')
    return cases


def window(entry, fps):
    """Map inclusive source frame numbers to a half-open range in output frames."""
    scale = Fraction(24000, 1001) / Fraction(fps).limit_denominator(100000)
    first = ceil(entry['frame_start'] * scale)
    stop = ceil((entry['frame_end'] + 1) * scale)
    if not 0 <= first < stop <= 65535:
        raise ValueError(f'Invalid window for {entry["failure_clip"]}: {first}..{stop}')
    return first, stop


def rect(entry):
    coords = tuple(entry[k] for k in ('left', 'right', 'top', 'bottom'))
    l, r, t, b = coords
    if not (0 <= l <= r <= 100 and 0 <= t <= b <= 100):
        raise ValueError(f'Invalid rectangle {coords}')
    return coords


def records():
    result = []
    for entries in read_cases().values():
        for row in entries:
            if row['branch_code']:
                raise ValueError('Unknown branch code in encounter table')
            result.append([12, 59, *rect(row), row['score_delta'], 0, 32+len(result), 11])
    for coords in TRAINING:
        result.append([12, 59, *coords, 100, 0, 32+len(result), 13])
    return result


def pack(rows, movies=None):
    if len(rows) != BOUNDS[-1]:
        raise ValueError('Incomplete encounter table')
    if movies is None:
        movies = [False] * 12
    if len(movies) != 12:
        raise ValueError('Expected one movie flag per mission')
    # cp.begin indexes the 14 boundaries followed by 12 source flags and
    # one permanently disabled movie flag for the six training rounds.
    return (b''.join(ROW.pack(*r) for r in rows) + struct.pack('<14H', *BOUNDS)
            + struct.pack('<13H', *movies, False))


def patch_rom(rom, rows, movies=None):
    buf = bytearray(rom)
    if len(buf) != 0x100000 or buf[OFFSET:OFFSET+len(MARKER)] != MARKER:
        raise ValueError('Use the Crime Patrol campaign ROM built with this converter')
    data = pack(rows, movies)
    start = OFFSET + len(MARKER)
    buf[start:start+len(data)] = data
    struct.pack_into('<HH', buf, 0xffdc, 0xffff, 0)
    checksum = sum(buf) & 0xffff
    struct.pack_into('<HH', buf, 0xffdc, checksum ^ 0xffff, checksum)
    return buf


def legacy_profiles():
    """Return the canonical failure IDs and per-clock half-open windows."""
    cases = read_cases()
    deaths = {}
    ids = []
    for rows in cases.values():
        for row in rows:
            ids.append(deaths.setdefault(row['failure_clip'], 192 + len(ids)))
    result = bytearray(struct.pack('<H124H', len(LEGACY_RATES), *ids))
    for fps in LEGACY_RATES:
        for rows in cases.values():
            previous = 0
            for row in rows:
                first, stop = window(row, fps)
                result.extend(struct.pack('<HH', first - previous, stop - previous))
                previous = stop
    return result


if __name__ == '__main__':
    data = legacy_profiles() if '--legacy' in sys.argv else pack(records()) + AUTO_MARKER
    Path(sys.argv[1]).write_bytes(data)
