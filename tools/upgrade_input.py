#!/usr/bin/env python3
"""Upgrade a Crime Patrol campaign ROM while keeping its existing movie timings.

Run python tools/upgrade_input.py "path/to/CrimePatrol.sfc". This standalone
helper only needs Python 3.8+ and the new stock CrimePatrol.sfc. It backs up
the old ROM alongside the original before replacing it. No media is changed.
"""

import argparse
import os
from pathlib import Path
import struct
import tempfile

# Keep the CPDATA01 layout in sync with cp_campaign.pack. No imports from the
# converter so that the helper can also run from the small controller update.
MARKER = b'CPDATA01'
OFFSET = 0xe0000
START = OFFSET + len(MARKER)
ROW = struct.Struct('<HHBBBBHHHH')
BOUNDS = (0, 5, 12, 17, 25, 33, 36, 43, 54, 60, 65, 102, 124, 130)
INDEX = START + BOUNDS[-1] * ROW.size
END = INDEX + 2 * (len(BOUNDS) + 13)
HEADER = b'CRIME PATROL'.ljust(21) + b'\x31\x02\x0a\x01'
HERE = Path(__file__).resolve().parent
DEFAULT = (HERE.parent / 'prebuilt' if HERE.name == 'tools' else HERE) / 'CrimePatrol.sfc'


def validate(rom):
    if (len(rom) != 0x100000 or rom[0xffc0:0xffd9] != HEADER
            or rom[0xffd9] not in (1, 2)):
        raise ValueError('Expected a 1 MiB unheadered Crime Patrol campaign ROM')
    if rom[OFFSET:START] != MARKER or rom.count(MARKER) != 1:
        raise ValueError('Missing or ambiguous CPDATA01 campaign marker')
    checksum = sum(rom) & 0xffff
    if struct.unpack_from('<HH', rom, 0xffdc) != (checksum ^ 0xffff, checksum):
        raise ValueError('ROM checksum mismatch')
    bounds = struct.unpack_from('<14H', rom, INDEX)
    flags = struct.unpack_from('<13H', rom, INDEX + 28)
    if bounds != BOUNDS or any(v > 1 for v in flags) or flags[-1]:
        raise ValueError('Invalid case boundaries or movie flags')
    failures = {11}
    for case, movie in enumerate(flags):
        for i in range(bounds[case], bounds[case + 1]):
            row = ROW.unpack_from(rom, START + i * ROW.size)
            first, last, left, right, top, bottom, score, retry, chapter, failure = row
            if not (first <= last < 65535 and left <= right <= 100 and top <= bottom <= 100
                    and score > 0 and chapter == 32 + i):
                raise ValueError(f'Invalid encounter {i}')
            if movie:
                # Failure clips may be reused by subsequent encounters.
                if failure == 192 + i:
                    failures.add(failure)
                if retry != (320 + i if first > 48 else 0) or failure not in failures:
                    raise ValueError(f'Invalid movie chapter for encounter {i}')
            elif (first, last, retry, failure) != (12, 59, 0, 13 if case == 12 else 11):
                raise ValueError(f'Invalid range chapter for encounter {i}')
    return flags


def transplant(original, template):
    validate(original)
    if any(validate(template)):
        raise ValueError('Use the new stock ROM as the template, not a converted movie ROM')
    result = bytearray(template)
    result[START:END] = original[START:END]
    result[0xffd9] = original[0xffd9]  # Keep PAL test copies in PAL mode.
    # A valid checksum and complement always contribute 510 to the sum.
    checksum = sum(result) & 0xffff
    struct.pack_into('<HH', result, 0xffdc, checksum ^ 0xffff, checksum)
    validate(result)
    return bytes(result)


def write_checked(file, data):
    file.write(data)
    file.flush()
    os.fsync(file.fileno())
    file.seek(0)
    if file.read() != data:
        raise OSError(f'Verification failed for {file.name}')


def upgrade(target, template=DEFAULT):
    """Install the new code. Return the backup path, or None if already current."""
    target = Path(target)
    template = Path(template)
    if target.is_dir():
        target /= 'CrimePatrol.sfc'
    if target.samefile(template) or target.is_symlink():
        raise ValueError('Choose the installed game ROM as the destination')
    for path in (target, template):
        if path.stat().st_size != 0x100000:
            raise ValueError(f'Expected a 1 MiB ROM at {path}')
    original = target.read_bytes()
    updated = transplant(original, template.read_bytes())
    if updated == original:
        return None
    with tempfile.TemporaryDirectory(dir=target.parent, prefix='cp-update-') as temp:
        staged = Path(temp) / 'new.sfc'
        with staged.open('x+b') as file:
            write_checked(file, updated)
        backup = target.with_name(target.name + '.bak')
        number = 1
        while backup.exists():
            backup = target.with_name(f'{target.name}.bak{number}')
            number += 1
        with backup.open('x+b') as file:
            write_checked(file, original)
        if target.read_bytes() != original:
            raise OSError('The installed ROM changed during the update')
        staged.replace(target)
    return backup


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', type=Path, help='Installed CrimePatrol.sfc or its folder')
    parser.add_argument('--template', type=Path, default=DEFAULT,
                        help='New stock CrimePatrol.sfc from this update')
    args = parser.parse_args()
    try:
        backup = upgrade(args.target, args.template)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    if backup is None:
        print('Crime Patrol is already up to date.')
    else:
        print(f'Updated Crime Patrol. Original saved to {backup}')


if __name__ == '__main__':
    main()
