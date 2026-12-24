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


def band_bottom(colours, h):
    """Row where the app bar's band ends, from the frame's own pixels."""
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
            return y if y > 2 else None
        y += 1
    return None


def bar_bottom(nodes, h, colours):
    """(row, witness) or (None, why-not)."""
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
    ap.add_argument('--dump', required=True)
    ap.add_argument('--frame')
    ap.add_argument('--name', default='')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()

    nodes, h = parse(a.dump)
    if not nodes or not h:
        print('UNMEASURED %s: the dump at %s is missing or has no bounds' % (a.name, a.dump))
        return 2
    colours = row_colours(a.frame, h) if a.frame else None
    row, witness = bar_bottom(nodes, h, colours)

    if not row:
        print('UNMEASURED %s: the app bar\'s bottom edge could not be measured (%s)'
              % (a.name, witness))
        return 2

    crossed = [n for n in nodes
               if n['text'] and n['y1'] < row - 2 and n['y2'] > row + 2]

    if a.json:
        print(json.dumps({
            'name': a.name, 'bar_row': row, 'witness': witness,
            'height': h, 'text_nodes': sum(1 for n in nodes if n['text']),
            'crossing': [{'text': n['text'][:120], 'bounds': [n['x1'], n['y1'], n['x2'], n['y2']]}
                         for n in crossed],
        }))
    else:
        print('%s: app bar bottom at row %d (witness %s), %d text nodes, %d cross it'
              % (a.name or a.dump, row, witness,
                 sum(1 for n in nodes if n['text']), len(crossed)))
        for n in crossed:
            print('  CROSS "%s" bounds [%d,%d][%d,%d]'
                  % (n['text'][:100], n['x1'], n['y1'], n['x2'], n['y2']))
    return 1 if crossed else 0


if __name__ == '__main__':
    sys.exit(main())
