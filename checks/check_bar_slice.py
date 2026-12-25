#!/usr/bin/env python3
"""Is a line of text cut through by the app bar's bottom edge?

The defect, budgetplanner 2026-12-24: the capture harness scrolled the page
before the shot, and the app bar sits over the page content. Measured on that
app's captures: the status bar's hidden space is 102 pure-black rows at 7 inches
and 137 at 10, the app bar under it is 56dp and ends at row 203 or 238, and a
page at its natural top has 36 to 40 rows of clear space below the bar. So any
scroll bigger than those few dozen rows puts a line under the bar and cuts it
mid-glyph unless the scroll happens to land in a gap. Six of 32 frames shipped
that way on a green run (seven-inch budget, invoices and bills in both
languages) and the cut was found by eye at 3x zoom afterwards.

The dump cannot see this defect. Flutter clips the semantics bounds of a line to
its viewport, so a line half-hidden under the app bar is reported as a node that
starts exactly at the bar's bottom edge - a clean-looking node. The picture is
the witness: dark ink in the first rows under the bar is a line the bar is
cutting, and no page at its natural top has any.

The bar's bottom row is measured in this order, and the witness is printed:

  geometry    the status bar's black space plus the app bar's 56dp: a number
              the frame already carries, and the same row the other two
              witnesses found on every frame where they could speak.
  band        a full-width colour change that lands on the page's own
              background. Second, because a full-width colour under the title is
              not always the page: the lesson page's progress track is one.
  scrollable  a dump node with scrollable="true" that starts below the top of
              the screen: its top edge is the bar's bottom.
  title       last resort: the bottom of the topmost text node plus the bar's
              own padding. Weak, and reported as weak.

    check_bar_slice.py --dump ui.xml [--frame f.png] [--name slug] [--json]
    check_bar_slice.py --selftest

Every false positive this check has produced was a rule written for a line of
text, applied to something that is not a line: a modal's scrim, whose bounds
cover the screen, and a lesson page's progress track, a full-width colour, both
cross the bar by construction. So before either rule judges a node, ask whether
it is a line at all - a node taller than a few rows is a container, and a
container crossing the bar is how a page is built, not a defect.

Exit 0 clean, 1 a line is cut by the bar (refuse the frame), 2 the bar's bottom
could not be measured (the frame is unverified, which is not clean).

--selftest proves every witness can run here before a run depends on it: the
first version of this check asked PIL for pixels, the capture runner has none,
the import failed inside a try, and the witness silently never fired on any
frame. A witness that cannot run must say so at the start, not be quiet.

Keep this file identical to tool/bar_slice_check.py in the app repos: the lane
calls it per frame, and two copies that drift measure two different things.
"""

import argparse
import json
import os
import re
import struct
import sys
import tempfile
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
LIGHT_PAGE = 200        # below this the page is dimmed and the ink rule is off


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
    """(width, height, rows decoded, channels) for an 8-bit RGB/RGBA PNG.

    No PIL. The capture runner has none, and the first version of this check
    asked PIL for the frame's pixels: in CI the import failed, the band witness
    did nothing, and 19 of 34 frames came back "the app bar's bottom edge could
    not be measured" while the run looked like it had checked them. This is the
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
    for _y in range(rows):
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


def status_band(colours):
    """Rows of pure black at the top of the frame, the hidden status bar's space."""
    y = 0
    while y < len(colours) and all(v <= DARK for v in colours[y]):
        y += 1
    return y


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


def dark_ink_below(path, bar_row, rows=CLEAR_ROWS, luma=DARK_LUMA):
    """(count, first_row) of dark text ink in the rows just under the bar."""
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


def is_text_line(n, h):
    """Is this node a line of text, rather than a container that has a label?

    A modal barrier carries content-desc "Scrim" and covers the screen: bounds
    [0,102][1080,1292] on the expense sheet's frame, which straddles the app bar
    trivially and had the check refusing a frame with nothing cut in it (run
    51497425488, all four jobs). A line of text is a few dozen rows tall.
    """
    return 4 <= (n['y2'] - n['y1']) <= int(h * 0.06)


def bar_bottom(nodes, h, colours, dpi=DEFAULT_DPI):
    """(row, witness) or (None, why-not)."""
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
    # read a sliced frame as clean.
    titles = [n for n in nodes if n['text'] and is_text_line(n, h)
              and n['y1'] < int(h * 0.06)]
    if titles:
        t = min(titles, key=lambda n: (n['y1'], n['y2']))
        if t['y2'] <= int(h * 0.09):
            return t['y2'] + int(h * TITLE_PAD), 'title'
    return None, 'no geometry, no band, no scrollable node, no title text'


def measure(frame=None, dump=None, dpi=DEFAULT_DPI):
    """Everything the verdict needs, as a dict. Never raises."""
    nodes, h = parse(dump) if dump else (None, None)
    # The dump's window ends at the navigation bar's top edge, and an immersive
    # app paints underneath it: max(y2) over the dump's nodes is short by the
    # inset - 86 rows at 288 dpi, 96 at 320, measured on another lane's 29
    # frames on 2026-12-25. Every threshold in bar_bottom is a share of h, so a
    # short h shrinks all of them: is_text_line accepts 138 rows instead of 144
    # and calls a tall line a container, which is a clean verdict about a line
    # nobody looked at. The frame is the whole screen, so it is the denominator
    # whenever a frame is passed; the dump is used for node coordinates only.
    if frame:
        try:
            _w, fh, _lines, _ch = png_top(frame, 1)
            h = fh
            nodes = nodes or []
        except Exception:
            pass
    if not h:
        return {'code': 2, 'why': 'neither the dump nor the frame gave a height'}
    nodes = nodes or []
    colours = row_colours(frame, h) if frame else None
    row, witness = bar_bottom(nodes, h, colours, dpi)
    if not row:
        return {'code': 2, 'why': witness, 'height': h}
    crossed = [n for n in nodes
               if n['text'] and is_text_line(n, h)
               and n['y1'] < row - 2 and n['y2'] > row + 2]
    ink, ink_row = dark_ink_below(frame, row) if frame else (None, None)
    ink_near, _near = dark_ink_below(frame, row, rows=INK_ROWS) if frame else (None, None)
    bg_luma = None
    if colours and row + 2 < len(colours):
        c = colours[row + 2]
        bg_luma = (c[0] * 299 + c[1] * 587 + c[2] * 114) // 1000
    # A modal scrim darkens the whole page (the expense sheet over the dimmed
    # Today page), and then "dark pixels under the bar" is the scrim, not ink.
    if ink_near and bg_luma is not None and bg_luma < LIGHT_PAGE:
        ink_near = 0
    return {'code': 1 if (crossed or ink_near) else 0, 'row': row, 'witness': witness,
            'height': h, 'text_nodes': sum(1 for n in nodes if n['text']),
            'crossed': crossed, 'ink': ink, 'ink_row': ink_row,
            'ink_near': ink_near, 'bg_luma': bg_luma}


def report(name, r, as_json=False):
    if as_json:
        print(json.dumps({
            'name': name, 'bar_row': r.get('row'), 'witness': r.get('witness'),
            'height': r.get('height'), 'text_nodes': r.get('text_nodes'),
            'ink_near': r.get('ink_near'), 'ink_first_row': r.get('ink_row'),
            'crossing': [{'text': n['text'][:120],
                          'bounds': [n['x1'], n['y1'], n['x2'], n['y2']]}
                         for n in r.get('crossed', [])],
            'why': r.get('why'),
        }))
        return
    if r['code'] == 2:
        print('UNMEASURED %s: the app bar\'s bottom edge could not be measured (%s)'
              % (name, r.get('why')))
        return
    print('%s: app bar bottom at row %d (witness %s), %d text nodes, %d cross it, '
          '%s dark pixels in the first %d rows under the bar'
          % (name, r['row'], r['witness'], r['text_nodes'], len(r['crossed']),
             'no' if r['ink_near'] is None else r['ink_near'], INK_ROWS))
    for n in r['crossed']:
        print('  CROSS "%s" bounds [%d,%d][%d,%d]'
              % (n['text'][:100], n['x1'], n['y1'], n['x2'], n['y2']))
    if r['ink']:
        print('  INK the first dark row under the bar is %d, %d rows below it'
              % (r['ink_row'], r['ink_row'] - r['row']))


def _write_png(path, w, h, rowcol):
    """A synthetic RGB frame, one colour per row, for the self-test."""
    raw = b''.join(b'\x00' + bytes(bytearray(rowcol[y] * w)) for y in range(h))
    def chunk(tag, body):
        return (struct.pack('>I', len(body)) + tag + body
                + struct.pack('>I', zlib.crc32(tag + body) & 0xFFFFFFFF))
    png = (b'\x89PNG\r\n\x1a\n'
           + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(raw))
           + chunk(b'IEND', b''))
    open(path, 'wb').write(png)


def selftest():
    """Prove every witness can run here, before a run depends on it."""
    fails = []
    tmp = tempfile.mkdtemp()
    bar = [218, 229, 222]
    page = [245, 251, 245]
    text = [20, 60, 40]
    h = 1920

    def frame(name, ink_row=None):
        rows = []
        for y in range(h):
            if y < 102:
                rows.append([0, 0, 0])
            elif y < 203:
                rows.append(bar)
            elif ink_row is not None and y == ink_row:
                rows.append(text)
            else:
                rows.append(page)
        p = os.path.join(tmp, name)
        _write_png(p, 400, h, rows)
        return p

    # 1. the PNG decoder, and the geometry witness built on it
    try:
        w, hh, lines, ch = png_top(frame('probe.png'), 2)
        if (w, hh, ch) != (400, h, 3) or list(lines[1][:3]) != [0, 0, 0]:
            fails.append('png decoder returned %s %s %s %s'
                         % (w, hh, ch, list(lines[1][:3])))
    except Exception as e:
        fails.append('png decoder cannot run: %r' % (e,))

    # 2. the verdict fires on a line under the bar and stays quiet without one
    try:
        cut = measure(frame=frame('cut.png', ink_row=204))
        clean = measure(frame=frame('clean.png'))
        if cut['code'] != 1:
            fails.append('a line one row under the bar read as code %s (%s), not 1'
                         % (cut['code'], cut.get('why') or cut.get('witness')))
        if clean['code'] != 0:
            fails.append('a clean frame read as code %s, not 0' % clean['code'])
        if cut.get('row') != 203 or clean.get('row') != 203:
            fails.append('geometry put the bar at %s and %s, not 203'
                         % (cut.get('row'), clean.get('row')))
    except Exception as e:
        fails.append('the verdict cannot run: %r' % (e,))

    # 3. the dump parser, and the scrollable witness
    try:
        p = os.path.join(tmp, 'ui.xml')
        open(p, 'w').write(
            '<?xml version="1.0"?><hierarchy><node bounds="[0,0][400,1920]">'
            '<node class="android.widget.TextView" text="Title" bounds="[10,20][200,90]"/>'
            '<node scrollable="true" bounds="[0,203][400,1920]">'
            '<node class="android.widget.TextView" text="Body" bounds="[10,240][200,300]"/>'
            '</node></node></hierarchy>')
        nodes, hh = parse(p)
        if not nodes or hh != 1920:
            fails.append('dump parser returned %s nodes and height %s' % (nodes and len(nodes), hh))
        else:
            row, witness = bar_bottom(nodes, hh, None)
            if row != 203 or witness != 'scrollable':
                fails.append('the scrollable witness said %s at %s, not 203' % (witness, row))
    except Exception as e:
        fails.append('the dump parser cannot run: %r' % (e,))

    for f in fails:
        print('SELFTEST FAIL: %s' % f)
    if fails:
        print('bar_slice_check: %d of its own witnesses do not work on this machine, '
              'so no frame it judges can be called clean' % len(fails))
        return 3
    print('bar_slice_check selftest: png decoder, geometry, ink verdict and dump parser all run')
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dump', default=None)
    ap.add_argument('--frame')
    ap.add_argument('--name', default='')
    ap.add_argument('--dpi', type=int, default=DEFAULT_DPI)
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    r = measure(frame=a.frame, dump=a.dump, dpi=a.dpi)
    report(a.name or (a.frame or a.dump or '?'), r, a.json)
    return r['code']


if __name__ == '__main__':
    sys.exit(main())
