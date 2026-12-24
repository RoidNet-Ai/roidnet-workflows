#!/usr/bin/env python3
"""Is a line of text cut through by the app bar's bottom edge?

The defect, budgetplanner 2026-12-24: the capture harness scrolled the page
before the shot. This app's app bar has NO bottom padding - at the page's
natural top the first ink is the row immediately under the bar - so any scroll
at all puts a line under the bar and cuts it mid-glyph unless the scroll
happens to land in a gap. Six of 32 frames shipped that way (seven-inch budget,
invoices and bills in both languages, and ten-inch bills). The run was green
and the cut was found by eye at 3x zoom afterwards.

So the test is a number, not a look. The bar's bottom row is measured two ways,
because neither works on every page:

  band        the frame's own pixels: the app bar is a full-width band of one
              colour under the status bar, so its bottom is the first row whose
              most common colour differs from it. Trusted only inside the top
              12% of the frame, where a real bar sits; a page whose bar is the
              same colour as its background falls through to the next witness.
  scrollable  a node in the dump with scrollable="true" that starts below the
              top of the screen: its top edge is the bar's bottom.
  title       last resort: the bottom of the topmost text node (the page title)
              plus the bar's own padding. Weak, and reported as weak.

A text node that starts above that row and ends below it is a line the bar cut.

    check_bar_slice.py --dump ui.xml [--frame f.png] [--name slug] [--json]

Exit 0 no text node crosses the bar, 1 one does (refuse the frame), 2 the bar's
bottom could not be measured (the frame is unverified, which is not clean).

Keep this file identical to tool/bar_slice_check.py in the app repos: the lane
calls it per frame, and two copies that drift measure two different things.
"""

import argparse
import json
import re
import struct
import sys
import xml.etree.ElementTree as ET
import zlib
from collections import Counter

BOUNDS = re.compile(r'\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]')
BAND_MAX_SHARE = 0.12   # a bar lives in the top of the frame, not at 20%
DARK = 8                # the status bar's space is pure black, not dark
COLOUR_DELTA = 12       # a row differs from the bar when a channel moves this far
TITLE_PAD = 0.008       # the bar's padding under its own title, as a share of height
APPBAR_DP = 56          # this app bar's height in dp, measured: 101 rows at 288 dpi
DEFAULT_DPI = 288       # the capture lane's density
CLEAR_ROWS = 12         # how far under the bar the first dark row is reported
INK_ROWS = 3            # dark ink this close to the bar is a line it is cutting
DARK_LUMA = 140         # text is dark; this app's card fills are 200 and up


def parse(path):
    """(nodes, height) or (None, None) when the dump is not readable."""
    try:
        root = ET.parse(path).getroot()
    except Exception:
        return None, None
    h = None
    for n in root.iter('node'):
        m = BOUNDS.match(n.get('bounds') or '')
        if m:
            h = max(h or 0, int(m.group(4)))
    nodes = []
    for n in root.iter('node'):
        m = BOUNDS.match(n.get('bounds') or '')
        if not m:
            continue
        x1, y1, x2, y2 = (int(v) for v in m.groups())
        text = (n.get('text') or '').strip() or (n.get('content-desc') or '').strip()
        nodes.append({
            'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2,
            'text': text,
            'scrollable': (n.get('scrollable') or '').lower() == 'true',
            'cls': n.get('class') or '',
        })
    return nodes, h


def png_top(path, rows):
    """(width, height, rows decoded) for an 8-bit RGB/RGBA non-interlaced PNG.

    No PIL. The capture runner has none, and the first version of this check
    asked PIL for the frame's pixels: in CI the import failed, the band witness
    did nothing, and 19 of 34 frames came back "the app bar's bottom edge could
    not be measured" while the run looked like it had checked them. A witness
    that silently does nothing where it runs is not a witness. This is the
    decoder shape tool/bar_probe.py already uses on the same runner, limited to
    the rows the bar can be in.
    """
    data = open(path, 'rb').read()
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('not a png')
    pos, idat = 8, b''
    w = h = depth = ctype = None
    while pos < len(data):
        (length,) = struct.unpack('>I', data[pos:pos + 4])
        tag = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if tag == b'IHDR':
            w, h, depth, ctype, _, _, interlace = struct.unpack('>IIBBBBB', body)
            if depth != 8 or ctype not in (2, 6) or interlace != 0:
                raise ValueError('unsupported png: depth %s type %s interlace %s'
                                 % (depth, ctype, interlace))
        elif tag == b'IDAT':
            idat += body
        elif tag == b'IEND':
            break
    channels = 3 if ctype == 2 else 4
    stride = w * channels
    rows = min(rows, h)
    raw = zlib.decompress(idat)
    out = []
    prev = bytearray(stride)
    pos = 0
    for y in range(rows):
        f = raw[pos]
        pos += 1
        line = bytearray(raw[pos:pos + stride])
        pos += stride
        if f == 1:
            for i in range(channels, stride):
                line[i] = (line[i] + line[i - channels]) & 0xFF
        elif f == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif f == 3:
            for i in range(stride):
                left = line[i - channels] if i >= channels else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif f == 4:
            for i in range(stride):
                a = line[i - channels] if i >= channels else 0
                b = prev[i]
                c = prev[i - channels] if i >= channels else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 0xFF
        elif f != 0:
            raise ValueError('bad filter %d' % f)
        out.append(line)
        prev = line
    return w, h, out, channels


def row_colours(path, h):
    """The most common colour of each row, for the rows the bar can be in."""
    try:
        w, _h, lines, channels = png_top(path, int(h * BAND_MAX_SHARE) + 8)
    except Exception:
        return None
    step = max(1, w // 120)
    xs = list(range(int(w * 0.05), int(w * 0.95), step))
    out = []
    for line in lines:
        c = Counter((line[x * channels], line[x * channels + 1],
                     line[x * channels + 2]) for x in xs)
        out.append(c.most_common(1)[0][0])
    return out


def page_background(colours, below):
    """What most of the frame is just under a candidate bar edge."""
    lo = min(len(colours) - 1, below + 5)
    hi = min(len(colours), below + 60)
    if hi <= lo:
        return None
    return Counter(colours[lo:hi]).most_common(1)[0][0]


def band_bottom(colours, h):
    """Row where the app bar's band ends, from the frame's own pixels.

    A colour change is only the bar's bottom if what starts there is the page's
    own background. The lesson page's progress track is the first full-width
    colour under its title, and taking it for the bar's bottom put the boundary
    at row 224 instead of 203 and read the track's dark green fill as a line of
    text cut by the bar (lesson3, run 51489025617).
    """
    if not colours:
        return None
    y = 0
    # skip the status bar's black space: it is hidden, not part of the app
    while y < len(colours) and all(v <= DARK for v in colours[y]):
        y += 1
    if y >= len(colours):
        return None
    bar = colours[y]
    limit = int(h * BAND_MAX_SHARE)
    while y < min(len(colours), limit):
        c = colours[y]
        if max(abs(c[i] - bar[i]) for i in range(3)) > COLOUR_DELTA:
            bg = page_background(colours, y)
            if bg and max(abs(c[i] - bg[i]) for i in range(3)) <= COLOUR_DELTA:
                return y if y > 2 else None
            return None
        y += 1
    return None


def status_band(colours):
    """Rows of pure black at the top of the frame, the hidden status bar's space."""
    y = 0
    while y < len(colours) and all(v <= DARK for v in colours[y]):
        y += 1
    return y


def dark_ink_below(path, bar_row, rows=CLEAR_ROWS, luma=DARK_LUMA):
    """(count, first_row) of dark text ink in the rows just under the bar.

    The dump cannot answer this on its own. Flutter clips the semantics bounds
    of a line to its viewport, so a line half-hidden under the app bar is
    reported as starting exactly at the bar's bottom edge - a clean-looking
    node. That is why the first version of this check passed the seven-inch
    budget frame of run 51489025617 while the picture shows the bottom half of
    a line of text under "Budget Planner". A page at its natural top has 36 to
    40 rows of clear space there (measured on today, invoices and bills at both
    widths), so ink inside 12 rows is a line the bar is cutting or about to.
    """
    try:
        w, _h, lines, ch = png_top(path, bar_row + rows + 2)
    except Exception:
        return None, None
    total = 0
    first = None
    xs = range(int(w * 0.03), int(w * 0.97), 2)
    for y in range(bar_row + 1, min(len(lines), bar_row + 1 + rows)):
        line = lines[y]
        for x in xs:
            i = x * ch
            if (line[i] * 299 + line[i + 1] * 587 + line[i + 2] * 114) // 1000 < luma:
                total += 1
                if first is None:
                    first = y
    return total, first


def bar_bottom(nodes, h, colours, dpi=DEFAULT_DPI):
    """(row, witness) or (None, why-not)."""
    # Geometry first when the frame carries the status bar's black space: the
    # bar is 56dp tall and that space is pure black, so the bottom is a number
    # the frame already has - 102 + 101 = 203 at 7 inches, 137 + 101 = 238 at
    # 10, which is what the band witness and the dump independently measured on
    # every frame where they could. The colour-change witness comes second
    # because a full-width colour under the title is not always the page: the
    # lesson page's progress track reads as one (lesson3, run 51489025617).
    if colours:
        band = status_band(colours)
        if band >= 20:
            return band + int(round(APPBAR_DP * dpi / 160.0)), 'geometry'
    row = band_bottom(colours, h)
    if row:
        return row, 'band'
    starts = [n['y1'] for n in nodes
              if n['scrollable'] and 0 < n['y1'] < int(h * 0.30)]
    if starts:
        return min(starts), 'scrollable'
    # The title is the TOPMOST text node, not the lowest one in the top strip:
    # on a scrolled page the line the bar cut also starts in that strip, and
    # taking the max of the strip put the boundary below the cut line, which
    # read a sliced frame as clean. Measured on a synthetic dump of exactly that
    # shape, 2026-12-24.
    titles = [n for n in nodes if n['text'] and n['y1'] < int(h * 0.06)]
    if titles:
        t = min(titles, key=lambda n: (n['y1'], n['y2']))
        if t['y2'] <= int(h * 0.09):
            return t['y2'] + int(h * TITLE_PAD), 'title'
    return None, 'no band, no scrollable node, no title text'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dump', default=None)
    ap.add_argument('--frame')
    ap.add_argument('--name', default='')
    ap.add_argument('--dpi', type=int, default=DEFAULT_DPI)
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()

    nodes, h = parse(a.dump) if a.dump else (None, None)
    if not h and a.frame:
        # The picture carries the height even when the dump is wordless, and the
        # pixel witness needs nothing else. Nodes are empty, so the dump verdict
        # has nothing to say and the ink verdict decides alone.
        try:
            _w, h, _lines, _ch = png_top(a.frame, 1)
            nodes = nodes or []
        except Exception:
            h = None
    if not h:
        print('UNMEASURED %s: neither the dump at %s nor the frame gave a height'
              % (a.name, a.dump))
        return 2
    nodes = nodes or []
    colours = row_colours(a.frame, h) if a.frame else None
    row, witness = bar_bottom(nodes, h, colours, a.dpi)

    if not row:
        print('UNMEASURED %s: the app bar\'s bottom edge could not be measured (%s)'
              % (a.name, witness))
        return 2

    crossed = [n for n in nodes
               if n['text'] and n['y1'] < row - 2 and n['y2'] > row + 2]
    ink, ink_row = dark_ink_below(a.frame, row) if a.frame else (None, None)
    # Only the first rows under the bar count. A card may legitimately start
    # there with its own text inside it; a line of page text cannot start one
    # row under the bar, and the rows that prove it are the first few.
    ink_near, _near_row = dark_ink_below(a.frame, row, rows=INK_ROWS) if a.frame else (None, None)
    # A modal scrim darkens the whole page (the expense sheet over the dimmed
    # Today page), and then "dark pixels under the bar" is the scrim, not ink.
    bg_luma = None
    if colours and row + 2 < len(colours):
        c = colours[row + 2]
        bg_luma = (c[0] * 299 + c[1] * 587 + c[2] * 114) // 1000
    if ink_near and bg_luma is not None and bg_luma < 200:
        ink_near = 0

    if a.json:
        print(json.dumps({
            'name': a.name, 'bar_row': row, 'witness': witness,
            'height': h, 'text_nodes': sum(1 for n in nodes if n['text']),
            'crossing': [{'text': n['text'][:120], 'bounds': [n['x1'], n['y1'], n['x2'], n['y2']]}
                         for n in crossed],
        }))
    else:
        print('%s: app bar bottom at row %d (witness %s), %d text nodes, %d cross it, '
              '%s dark pixels in the first %d rows under the bar'
              % (a.name or a.dump, row, witness,
                 sum(1 for n in nodes if n['text']), len(crossed),
                 'no' if ink_near is None else ink_near, INK_ROWS))
        for n in crossed:
            print('  CROSS "%s" bounds [%d,%d][%d,%d]'
                  % (n['text'][:100], n['x1'], n['y1'], n['x2'], n['y2']))
        if ink:
            print('  INK the first dark row under the bar is %d, %d rows below it'
                  % (ink_row, ink_row - row))
    return 1 if (crossed or ink_near) else 0


if __name__ == '__main__':
    sys.exit(main())
