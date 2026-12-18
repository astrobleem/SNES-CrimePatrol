"""Original 256x160 menu cards and range graphics for the SNES port.

All graphics use the same 15 opaque colors on the BGR555 grid. The shapes
and glyphs below need no installed fonts, source media or donor artwork.
"""
from functools import lru_cache
import json
from pathlib import Path

from PIL import Image, ImageDraw


def _rgb(r, g, b):
    return tuple(round(c * 255 / 31) for c in (r, g, b))


INK, NAVY, STEEL, BLUE, CYAN, ICE, WHITE = (
    _rgb(1, 1, 4), _rgb(2, 4, 9), _rgb(4, 8, 15), _rgb(6, 14, 23),
    _rgb(3, 23, 27), _rgb(18, 30, 31), _rgb(30, 31, 31))
VIOLET, RUST, ORANGE, GOLD, LEMON, WINE, RED, ROSE = (
    _rgb(12, 7, 17), _rgb(21, 7, 6), _rgb(31, 15, 4), _rgb(31, 25, 6),
    _rgb(31, 30, 20), _rgb(16, 1, 7), _rgb(31, 5, 10), _rgb(31, 16, 19))

# Seven rows of five bits per glyph. The same lettering is used for the
# small labels and the slanted, chrome title.
_FONT = {
    'A': (14, 17, 17, 31, 17, 17, 17), 'B': (30, 17, 17, 30, 17, 17, 30),
    'C': (15, 16, 16, 16, 16, 16, 15), 'D': (30, 17, 17, 17, 17, 17, 30),
    'E': (31, 16, 16, 30, 16, 16, 31), 'F': (31, 16, 16, 30, 16, 16, 16),
    'G': (15, 16, 16, 23, 17, 17, 15), 'H': (17, 17, 17, 31, 17, 17, 17),
    'I': (31, 4, 4, 4, 4, 4, 31), 'J': (7, 2, 2, 2, 2, 18, 12),
    'K': (17, 18, 20, 24, 20, 18, 17), 'L': (16, 16, 16, 16, 16, 16, 31),
    'M': (17, 27, 21, 21, 17, 17, 17), 'N': (17, 25, 25, 21, 19, 19, 17),
    'O': (14, 17, 17, 17, 17, 17, 14), 'P': (30, 17, 17, 30, 16, 16, 16),
    'Q': (14, 17, 17, 17, 21, 18, 13), 'R': (30, 17, 17, 30, 20, 18, 17),
    'S': (15, 16, 16, 14, 1, 1, 30), 'T': (31, 4, 4, 4, 4, 4, 4),
    'U': (17, 17, 17, 17, 17, 17, 14), 'V': (17, 17, 17, 17, 17, 10, 4),
    'W': (17, 17, 17, 21, 21, 27, 17), 'X': (17, 17, 10, 4, 10, 17, 17),
    'Y': (17, 17, 10, 4, 4, 4, 4), 'Z': (31, 1, 2, 4, 8, 16, 31),
    '0': (14, 17, 19, 21, 25, 17, 14), '1': (4, 12, 4, 4, 4, 4, 14),
    '2': (30, 1, 1, 14, 16, 16, 31), '3': (30, 1, 1, 14, 1, 1, 30),
    '4': (2, 6, 10, 18, 31, 2, 2), '5': (31, 16, 16, 30, 1, 1, 30),
    '6': (14, 16, 16, 30, 17, 17, 14), '7': (31, 1, 2, 4, 8, 8, 8),
    '8': (14, 17, 17, 14, 17, 17, 14), '9': (14, 17, 17, 15, 1, 1, 14),
    '-': (0, 0, 0, 31, 0, 0, 0), '/': (1, 1, 2, 4, 8, 16, 16),
    '?': (14, 17, 1, 2, 4, 0, 4), '+': (0, 4, 4, 31, 4, 4, 0),
    ' ': (0,) * 7,
}


def _text(d, x, y, text, color, scale=1, center=True):
    if center:
        x -= (len(text) * 6 - 1) * scale // 2
    for char in text:
        for j, row in enumerate(_FONT[char]):
            for i in range(5):
                if row & (16 >> i):
                    a, b = x + i * scale, y + j * scale
                    d.rectangle((a, b, a + scale - 1, b + scale - 1), color)
        x += 6 * scale


def _wordmark(d, x, y, word, shades):
    # Bold slanted strokes, inset glint, deep offset shadow.
    for dx, dy, margin, shadow in [(1, 4, 2, INK), (1, 2, 1, STEEL),
                                    (0, 0, 1, INK), (0, 0, 0, None)]:
        for n, char in enumerate(word):
            for row, bits in enumerate(_FONT[char]):
                for col in range(5):
                    if not bits & (16 >> col):
                        continue
                    left = x + n * 24 + col * 4 + 6 - row + dx
                    top = y + row * 3 + dy
                    d.rectangle((left - margin, top - margin, left + 5 + margin,
                                 top + 2 + margin), shadow or shades[row])


def _spark(d, x, y, color):
    d.line((x - 3, y, x + 3, y), color)
    d.line((x, y - 3, x, y + 3), color)
    d.rectangle((x - 1, y - 1, x + 1, y + 1), WHITE)


def _city(d):
    # A striped sun, distant towers and a waterfront road in perspective.
    for top, color in [(0, NAVY), (16, STEEL), (32, VIOLET), (47, WINE),
                       (55, RED), (63, ORANGE), (71, GOLD), (80, INK)]:
        d.rectangle((0, top, 255, 159), color)
    for x, y in [(5, 11), (67, 4), (99, 8), (137, 13), (154, 4),
                 (168, 22), (182, 6), (229, 13), (251, 24), (232, 7)]:
        d.point((x, y), ICE)
    d.ellipse((168, 8, 228, 68), LEMON)
    for y in range(27, 65, 4):
        d.rectangle((166, y, 230, y + (y - 26) // 15),
                    STEEL if y < 32 else VIOLET if y < 47 else WINE)
    for n, x in enumerate(range(0, 256, 9)):
        h = 53 - ((n * 7) % 13)
        d.rectangle((x, h, x + 8, 79), VIOLET)
    for n, x in enumerate(range(-5, 256, 14)):
        h = 66 - (n * 23 % 31)
        d.rectangle((x, h, x + 11, 79), NAVY)
        d.rectangle((x + 9, h, x + 11, 79), INK)
        d.rectangle((x + 2, h - 3, x + 6, h), NAVY)
        if n % 3 == 0:
            d.line((x + 4, h - 9, x + 4, h - 3), INK)
            d.point((x + 4, h - 9), RED)
        for yy in range(h + 2, 75, 4):
            for k in (1, 4, 7):
                d.line((x + k, yy, x + k + 1, yy),
                       (GOLD, STEEL, CYAN, BLUE, STEEL)[(x + yy * k) % 5])
    d.rectangle((0, 77, 255, 79), BLUE)
    for x in range(0, 256, 16):
        d.line((x, 75, x + 8, 75), CYAN)
    for x in range(-180, 470, 61):
        d.line((128 + (x - 128) // 6, 80, x, 115), STEEL)
    for y in (84, 92, 105):
        d.line((0, y, 255, y), STEEL)
    d.polygon([(0, 96), (61, 88), (78, 88), (0, 101)], GOLD)


def _cruiser(d):
    # Original front three-quarter silhouette with a split red/blue light bar.
    for x, y, edge in [(115, 84, CYAN), (98, 88, BLUE), (124, 96, RED)]:
        d.line((x, y, 197, y), edge)
    d.ellipse((116, 94, 249, 105), INK)
    d.polygon([(116, 78), (124, 73), (144, 70), (161, 57), (201, 57),
               (217, 70), (243, 78), (247, 91), (239, 98), (149, 99),
               (118, 92)], INK)
    d.polygon([(121, 78), (147, 72), (166, 73), (156, 89),
               (120, 86)], BLUE)
    d.polygon([(145, 72), (162, 58), (201, 58), (216, 71)], ICE)
    d.polygon([(150, 70), (163, 60), (171, 60), (163, 70)], INK)
    d.polygon([(166, 70), (175, 60), (200, 60), (211, 70)], NAVY)
    d.polygon([(169, 69), (176, 61), (196, 61), (182, 64)], BLUE)
    d.polygon([(191, 69), (198, 63), (203, 63), (207, 69)], STEEL)
    d.polygon([(120, 79), (146, 73), (164, 74), (158, 90), (122, 86)], WHITE)
    d.polygon([(120, 85), (159, 87), (157, 92), (120, 88)], CYAN)
    d.polygon([(162, 72), (215, 72), (240, 79), (169, 81)], STEEL)
    d.line((167, 73, 176, 79, 213, 79), WHITE)
    d.line((202, 73, 229, 78), BLUE)
    d.polygon([(141, 77), (149, 76), (148, 82), (144, 85), (140, 81)], RUST)
    d.polygon([(142, 78), (148, 77), (147, 81), (144, 83), (142, 81)], GOLD)
    for x, y, r in ((130, 89, 9), (166, 92, 12), (233, 93, 10)):
        d.ellipse((x - r, y - r, x + r, y + r), INK)
        d.ellipse((x - r + 4, y - r + 3, x + r - 5, y + r - 3), STEEL)
        d.ellipse((x - 2, y - 4, x + 1, y + 3), BLUE)
    d.rectangle((176, 81, 243, 94), INK)
    for x in (178, 187, 226, 235):
        d.rectangle((x, 82, x + 7, 88), GOLD)
        d.rectangle((x + 1, 82, x + 6, 86), WHITE)
    for y in (82, 85, 88):
        d.line((197, y, 224, y), BLUE)
    d.line((177, 91, 244, 91), ICE)
    d.line((177, 92, 242, 92), STEEL)
    d.rectangle((204, 92, 217, 96), WHITE)
    d.line((207, 94, 214, 94), INK)
    d.rectangle((162, 52, 193, 57), INK)
    for x, color, glint in ((163, RED, ROSE), (179, CYAN, ICE)):
        d.rectangle((x, 52, x + 13, 55), color)
        d.rectangle((x + 2, 52, x + 11, 53), glint)
        _spark(d, x + 6, 53, glint)
    _spark(d, 238, 84, LEMON)


def _plate(d, box, warm=False):
    x, y, r, b = box
    edge, high, inner = (ORANGE, LEMON, GOLD) if warm else (BLUE, WHITE, ICE)
    d.rounded_rectangle((x, y + 3, r, b + 3), 4, INK)
    d.rounded_rectangle(box, 4, edge)
    d.line((x + 4, y, r - 4, y), high)
    d.rounded_rectangle((x + 2, y + 2, r - 2, b - 3), 2, inner)
    d.line((x + 3, y + 2, r - 3, y + 2), high)
    d.line((x + 3, b - 3, r - 3, b - 3), edge)


def _rings(d, x, y, r, color, field):
    for k in range(r, 0, -2):
        d.ellipse((x - k, y - k, x + k, y + k), color)
        color, field = field, color


def _title(d):
    _city(d)
    _cruiser(d)
    _wordmark(d, 19, 14, 'CRIME', (WHITE, ICE, ICE, WHITE, BLUE, CYAN, ICE))
    _wordmark(d, 7, 42, 'PATROL', (LEMON, GOLD, GOLD, LEMON, RED, ORANGE, GOLD))
    _spark(d, 34, 14, CYAN)
    _spark(d, 136, 62, GOLD)
    for idx, label in enumerate(('PLAY', 'TRAINING', 'CONTROLS')):
        x = 48 + idx * 80
        _plate(d, (x - 36, 108, x + 36, 146), idx == 0)
        if idx == 0:
            d.polygon([(x - 4, 114), (x + 6, 120), (x - 4, 126)], INK)
        elif idx == 1:
            _rings(d, x, 120, 7, INK, ICE)
            d.rectangle((x - 1, 119, x + 1, 121), RED)
        else:
            d.rectangle((x - 7, 118, x + 7, 122), INK)
            d.rectangle((x - 2, 113, x + 2, 127), INK)
            d.rectangle((x - 1, 119, x + 1, 121), BLUE)
        _text(d, x, 132, label, INK)


_RANKS = ('ROOKIE', 'UNDERCOVER', 'SWAT', 'DELTA')
_ACCENTS = (CYAN, GOLD, ROSE, LEMON, ICE)
_CASES = (
    ('ELECTRONICS', 'STORE'), ('GANG',), ('WAREHOUSE',),
    ('AIRPLANE', 'DRUGS'), ('STOLEN', 'CARS'), ('STRIP BAR',),
    ('BANK', 'ROBBERY'), ('DRUG LAB', '02'), ('DRUG LAB', '01'),
    ('AIRPORT',), ('NUCLEAR', 'PLANT'), ('HANGAR',),
)


@lru_cache(maxsize=1)
def _case_numbers():
    path = Path(__file__).resolve().parents[1] / 'data' / 'crimepatrol' / 'hotspots.json'
    groups = {}
    result = []
    for entry in json.loads(path.read_text(encoding='utf-8')):
        name = entry['failure_clip'].rsplit('/', 1)[0]
        case, step = groups.setdefault(name, (len(groups), 0))
        result.append((case, step + 1))
        groups[name] = case, step + 1
    if len(groups) != len(_CASES):
        raise ValueError('Check the case order against the campaign metadata')
    return result


def _grid(d, field=NAVY, edge=STEEL):
    d.rectangle((0, 0, 255, 159), field)
    for x in range(0, 256, 16):
        d.line((x, 0, x, 159), edge)
    for y in range(0, 160, 16):
        d.line((0, y, 255, y), edge)
    for x in range(0, 256, 32):
        for y in range(0, 160, 32):
            d.line((x - 1, y, x + 1, y), BLUE)
            d.line((x, y - 1, x, y + 1), BLUE)


def _corners(d, box, color):
    l, t, r, b = box
    for x, sx in ((l, 1), (r, -1)):
        for y, sy in ((t, 1), (b, -1)):
            d.line((x + 5 * sx, y, x, y, x, y + 5 * sy), color, width=2)


def _bounds(rect):
    # Invert the inclusive rounded coordinates from core.input. In particular
    # the last column and row of a target are still valid positions.
    def bounds(left, right, size):
        first = max(0, (left * size - size // 2 + 99) // 100)
        last = min(size, ((right + 1) * size - size // 2 - 1) // 100)
        return first, last
    left, right, top, bottom = rect
    if not (0 <= left <= right <= 100 and 0 <= top <= bottom <= 100):
        raise ValueError(f'Invalid range rectangle {rect}')
    x0, x1 = bounds(left, right, 255)
    y0, y1 = bounds(top, bottom, 159)
    return x0, y0, x1, y1


def target(index, rect, phase):
    """Draw an original range drill for a normalized (left,right,top,bottom) zone.

    Phase 0 is a preview. 1 and 2 are alternating frames of an active zone.
    The bright rectangle occupies precisely those pixels accepted on Arcade.
    """
    if phase not in (0, 1, 2):
        raise ValueError(f'Unknown range phase {phase}')
    cases = _case_numbers()
    if 0 <= index < len(cases):
        case, step = cases[index]
        rank = case // 3
        label = f'CASE {case + 1:02} / {step:02}'
    elif len(cases) <= index < len(cases) + 6:
        rank = 4
        label = f'TRAINING {index - len(cases) + 1:02}'
    else:
        raise ValueError(f'Unknown range zone {index}')

    im = Image.new('RGB', (256, 160), INK)
    d = ImageDraw.Draw(im)
    accent = _ACCENTS[rank]
    _grid(d, (NAVY, NAVY, NAVY, INK, STEEL)[rank],
          (STEEL, VIOLET, STEEL, STEEL, BLUE)[rank])
    _corners(d, (4, 4, 251, 155), accent)
    for x in range(16, 248, 8):
        h = 4 if x % 32 == 0 else 2
        d.line((x, 0, x, h), accent if h == 4 else BLUE)
        d.line((x, 159, x, 159 - h), accent if h == 4 else BLUE)
    for x in (0, 255):
        for y in range(16, 150, 8):
            w = 4 if y % 32 == 0 else 2
            d.line((x, y, abs(x - w), y), accent if w == 4 else BLUE)
    l, t, r, b = _bounds(rect)
    cx, cy = (l + r) // 2, (t + b) // 2
    # A guide remains visible before the bright, live zone appears.
    d.line((0, cy, 255, cy), BLUE)
    d.line((cx, 0, cx, 159), BLUE)
    d.rectangle((l - 2, t - 2, r + 2, b + 2), INK)
    if not phase:
        d.rectangle((l, t, r, b), STEEL, outline=BLUE)
        for row in range(t, b + 1, 4):
            d.line((l + 1, row, r - 1, row), BLUE)
        _corners(d, (l, t, r, b), GOLD)
    else:
        d.rectangle((l, t, r, b), LEMON, outline=WHITE)
        inner = min(r - l, b - t) // 2
        if inner >= 4:
            d.rectangle((l + 2, t + 2, r - 2, b - 2), GOLD, outline=ORANGE)
            radius = min(inner - 1, 24)
            d.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), RED)
            radius = max(1, radius * 2 // 3)
            d.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), WHITE)
            radius = max(1, radius // 2)
            d.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), RED)
        offset = 4 if phase == 1 else 6
        _corners(d, (l - offset, t - offset, r + offset, b + offset), CYAN)

    # Put the prompt on the side opposite the target, including tall zones.
    x, y = (209 if cx < 128 else 46), (129 if cy < 80 else 30)
    d.rectangle((x - 38, y - 14, x + 38, y + 14), INK, outline=accent)
    d.rectangle((x - 36, y, x + 36, y + 12), accent if phase else GOLD)
    _text(d, x, y - 10, label, WHITE)
    _text(d, x, y + 3, 'ACTIVE' if phase else 'READY', INK)
    return im


def _header(d, title, subtitle, accent=CYAN):
    _grid(d)
    d.rectangle((0, 0, 255, 35), INK)
    for n in range(4):
        x = 8 + n * 6
        edge = accent if n % 2 == 0 else STEEL
        d.polygon([(x, 18), (x + 4, 7), (x + 7, 7), (x + 3, 18)], edge)
        d.polygon([(255 - x, 18), (251 - x, 7), (248 - x, 7), (252 - x, 18)], edge)
    _text(d, 128, 6, title, WHITE, 2)
    _text(d, 128, 24, subtitle, accent)
    d.line((0, 35, 255, 35), BLUE)


def _footer(d, text):
    d.rectangle((0, 136, 255, 159), INK)
    d.line((0, 136, 255, 136), STEEL)
    _text(d, 128, 144, text, ICE)


def _choice(d, retry):
    _header(d, 'CONTINUE?' if retry else 'DIFFICULTY',
            'RESUME THIS CASE' if retry else 'CHOOSE A MODE', GOLD)
    for n, x in enumerate((68, 188)):
        _plate(d, (x - 56, 64, x + 55, 128), n == 0)
        if retry:
            label, note = (('YES', 'USE A CONTINUE'), ('NO', 'END PATROL'))[n]
            if n == 0:
                d.line((x - 8, 80, x - 3, 85, x + 8, 73), INK, width=4)
            else:
                d.line((x - 6, 73, x + 6, 85), INK, width=4)
                d.line((x - 6, 85, x + 6, 73), INK, width=4)
        else:
            label, note = (('ASSIST', 'WIDER ZONES'), ('ARCADE', 'EXACT ZONES'))[n]
            radius = 8 if n == 0 else 5
            _rings(d, x, 79, radius, INK, GOLD if n == 0 else ICE)
            _corners(d, (x - radius - 6, 70, x + radius + 6, 88), INK)
        _text(d, x, 94, label, INK, 2)
        _text(d, x, 113, note, NAVY)
    _footer(d, 'SELECT YES OR NO' if retry else 'B  /  BACK')


def _controls(d):
    _header(d, 'CONTROLS', 'START PAUSES    LIGHT GUN IN PORT 2')
    for y, label, line in (
        (41, 'PAD', 'D-PAD AIM  Y FINE A HIT B RELOAD'),
        (52, 'MOUSE', 'LEFT HIT RIGHT RELOAD BOTH PAUSE'),
        (101, 'GUNS', 'TRIGGER FIRE   OFFSCREEN RELOAD'),
        (112, 'SCOPE', 'CURSOR TRACK   PAUSE / RESUME'),
        (123, 'JUSTIFIER', 'AUTO TRACK   START PAUSES')):
        _text(d, 12, y, label, GOLD, center=False)
        _text(d, 75 if label == 'JUSTIFIER' else 51, y, line, WHITE, center=False)
    d.rectangle((0, 63, 255, 97), INK)
    d.line((0, 63, 255, 63), CYAN)
    d.line((0, 97, 255, 97), CYAN)
    _text(d, 57, 71, 'CALIBRATE GUN', ICE)
    _text(d, 57, 83, 'HOLD PAD SELECT', WHITE)
    _rings(d, 128, 80, 12, WHITE, GOLD)
    d.ellipse((124, 76, 132, 84), RED)
    _text(d, 199, 71, 'AIM AT CENTER', ICE)
    _text(d, 199, 83, 'PRESS TRIGGER', WHITE)
    _footer(d, 'CLICK TO RETURN')


def _case_icon(d, x, case):
    """A different location marker on each of the twelve folders."""
    if case == 0:
        d.rectangle((x - 14, 52, x + 14, 70), NAVY)
        d.rectangle((x - 12, 54, x + 12, 67), BLUE)
        d.line((x - 9, 61, x - 4, 61, x - 1, 57, x + 2, 65, x + 5, 61,
                x + 9, 61), WHITE)
        d.rectangle((x - 2, 70, x + 2, 73), NAVY)
        d.line((x - 8, 73, x + 8, 73), NAVY)
    elif case == 1:
        for dx, top, color in [(-14, 58, STEEL), (4, 55, STEEL), (-6, 50, NAVY)]:
            d.rectangle((x + dx, top, x + dx + 10, 73), color)
            for y in range(top + 3, 71, 4):
                d.rectangle((x + dx + 2, y, x + dx + 3, y + 1), GOLD)
                d.rectangle((x + dx + 6, y, x + dx + 7, y + 1), WHITE)
    elif case in (2, 11):
        if case == 2:
            d.rectangle((x - 13, 60, x + 13, 73), NAVY)
            d.polygon([(x - 16, 60), (x, 50), (x + 16, 60)], NAVY)
            d.rectangle((x - 8, 60, x + 8, 73), STEEL)
            for y in range(61, 74, 3):
                d.line((x - 7, y, x + 7, y), ICE)
        else:
            d.pieslice((x - 15, 50, x + 15, 79), 180, 360, NAVY)
            d.rectangle((x - 15, 64, x + 15, 73), NAVY)
            d.rectangle((x - 10, 61, x + 10, 73), BLUE)
            d.line((x - 8, 69, x + 8, 69), WHITE, width=2)
            d.line((x, 64, x, 72), WHITE, width=2)
    elif case in (3, 9):
        d.polygon([(x, 49), (x + 2, 52), (x + 2, 57), (x + 15, 64),
                   (x + 15, 66), (x + 2, 63), (x + 1, 70), (x + 6, 72),
                   (x + 6, 74), (x, 73), (x - 6, 74), (x - 6, 72),
                   (x - 1, 70), (x - 2, 63), (x - 15, 66), (x - 15, 64),
                   (x - 2, 57), (x - 2, 52)], NAVY)
        if case == 9:
            for dx in (-20, 20):
                d.line((x + dx, 55, x + dx, 73), STEEL, width=2)
                d.rectangle((x + dx - 2, 53, x + dx + 2, 55), RED)
    elif case == 4:
        d.polygon([(x - 15, 69), (x - 15, 61), (x - 11, 60), (x - 7, 52),
                   (x + 7, 52), (x + 11, 60), (x + 15, 61), (x + 15, 69)], NAVY)
        d.polygon([(x - 8, 59), (x - 5, 54), (x + 5, 54), (x + 8, 59)], BLUE)
        for dx in (-10, 10):
            d.rectangle((x + dx - 3, 68, x + dx + 3, 72), INK)
            d.rectangle((x + dx - 2, 63, x + dx + 2, 65), GOLD)
    elif case == 5:
        d.polygon([(x - 14, 51), (x + 14, 51), (x, 65)], NAVY)
        d.polygon([(x - 8, 55), (x + 8, 55), (x, 62)], ROSE)
        d.line((x, 63, x, 72), NAVY, width=2)
        d.line((x - 7, 73, x + 7, 73), NAVY, width=2)
        d.ellipse((x + 5, 49, x + 10, 54), RED)
    elif case == 6:
        d.polygon([(x - 15, 58), (x, 50), (x + 15, 58)], NAVY)
        d.line((x - 14, 73, x + 14, 73), NAVY, width=3)
        for dx in range(-12, 13, 6):
            d.rectangle((x + dx - 1, 60, x + dx + 1, 71), STEEL)
        d.ellipse((x - 2, 53, x + 2, 57), GOLD)
    elif case in (7, 8):
        d.polygon([(x - 5, 51), (x + 5, 51), (x + 5, 60), (x + 13, 72),
                   (x + 12, 74), (x - 12, 74), (x - 13, 72), (x - 5, 60)], NAVY)
        d.rectangle((x - 7, 50, x + 7, 52), NAVY)
        d.polygon([(x - 5, 64), (x + 5, 64), (x + 9, 71), (x - 9, 71)],
                  RED if case == 7 else GOLD)
        for dx, y in ((-1, 57), (2, 61), (-3, 67)):
            d.ellipse((x + dx - 1, y - 1, x + dx + 1, y + 1), WHITE)
    else:
        d.ellipse((x - 12, 50, x + 12, 74), GOLD, outline=INK)
        for a in range(0, 360, 120):
            d.pieslice((x - 10, 52, x + 10, 72), a + 30, a + 90, INK)
        d.ellipse((x - 3, 59, x + 3, 65), GOLD)
        d.ellipse((x - 2, 60, x + 2, 64), INK)


def _missions(d, page):
    _header(d, _RANKS[page], f'DIVISION 0{page + 1}  /  CHOOSE A CASE', _ACCENTS[page])
    for slot, x in enumerate((48, 128, 208)):
        case = page * 3 + slot
        _plate(d, (x - 36, 44, x + 36, 128))
        _case_icon(d, x, case)
        for row, line in enumerate(_CASES[case]):
            _text(d, x, 81 + 10 * row, line, INK)
        # The OBJ layer draws completed-case checkmarks in these boxes.
        d.rectangle((x - 9, 104, x + 9, 122), NAVY, outline=BLUE)
    _footer(d, 'B  /  RETURN TO TITLE')


_RESULTS = {
    7: ('GAME OVER', 'CLICK FOR TITLE', False),
    8: ('PATROL COMPLETE', 'CLICK FOR TITLE', True),
    10: ('CASE CLEARED', 'CLICK TO PROCEED', True),
    11: ('MISSED', 'TRY AGAIN', False),
    12: ('TRAINING CLEAR', 'CLICK FOR TITLE', True),
    13: ('MISSED', 'TRY AGAIN', False),
}


def _result(d, chapter):
    title, note, passed = _RESULTS[chapter]
    _city(d)
    d.rectangle((0, 76, 255, 86), INK)
    d.line((0, 76, 255, 76), GOLD if passed else RED)
    # Shield and star over the waterfront.
    for r, color in ((32, INK), (29, GOLD if passed else RED), (26, NAVY)):
        d.polygon([(128 - r, 46 - r + 4), (128, 46 - r),
                   (128 + r, 46 - r + 4), (128 + r - 2, 52),
                   (128 + r // 2, 65), (128, 46 + r),
                   (128 - r // 2, 65), (128 - r + 2, 52)], color)
    if passed:
        d.polygon([(128, 26), (133, 39), (147, 39), (136, 48), (140, 61),
                   (128, 53), (116, 61), (120, 48), (109, 39), (123, 39)], GOLD)
        d.polygon([(128, 26), (128, 46), (109, 39), (123, 39)], LEMON)
        _spark(d, 108, 24, GOLD)
        _spark(d, 154, 54, GOLD)
    else:
        d.line((116, 32, 140, 56), RED, width=6)
        d.line((116, 56, 140, 32), RED, width=6)
    d.rectangle((0, 86, 255, 159), INK)
    _text(d, 128, 90, title, WHITE, 2)
    _plate(d, (49, 117, 206, 146), passed)
    _text(d, 128, 127, note, INK)


def screen(chapter_id):
    """Return an RGB card in the menu slot defined by the runtime."""
    im = Image.new('RGB', (256, 160), INK)
    d = ImageDraw.Draw(im)
    if chapter_id == 0:
        _title(d)
    elif chapter_id in (1, 6):
        _choice(d, chapter_id == 6)
    elif 2 <= chapter_id <= 5:
        _missions(d, chapter_id - 2)
    elif chapter_id == 9:
        _controls(d)
    elif chapter_id in _RESULTS:
        _result(d, chapter_id)
    elif chapter_id not in (14, 15):
        raise ValueError(f'Unknown menu card {chapter_id}')
    return im
