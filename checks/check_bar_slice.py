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
import sys
import xml.etree.ElementTree as ET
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


def row_colours(path):
    """[(row, (r,g,b))] for every row, or None when PIL is not installed."""
    try:
        from PIL import Image
    except Exception:
        return None
    im = Image.open(path).convert('RGB')
    w, h = im.size
    px = im.load()
    step = max(1, w // 160)
    out = []
    for y in range(h):
        c = Counter(px[x, y] for x in range(0, w, step))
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
    colours = row_colours(a.frame) if a.frame else None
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
