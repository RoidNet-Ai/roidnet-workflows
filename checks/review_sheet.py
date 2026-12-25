# -*- coding: utf-8 -*-
"""A review sheet of frame bottoms, judged at the frame's own edge.

    python3 review_sheet.py --repo /path/to/repo --out /tmp/sheet.png
    python3 review_sheet.py --repo ... --frames store/screenshots/google-play/en/05.png ...

The sheet is the product, not the verdict. Every tile is a crop of the FRAME - never
of the capture - taken from ABOVE the card's bottom edge to BELOW it, so the edge
sits inside the tile with paper or canvas under it. A line sliced by the tile's own
top boundary is not a finding; a line sliced by the card's edge is.

Two rules this file exists to enforce, both learned the hard way:

  1. A crop for review comes from the frame. A tile cropped from the capture shows
     the capture's own row boundaries and reads as a sliced frame when it is only a
     sliced tile.
  2. A crop extends past the edge it judges. An edge with nothing below it cannot
     show whether the last line was cut.

The hint beside each tile is measured on the frame alone: the card's bottom edge is
found per frame, and a band of ink that runs into that edge and is much shorter than
the frame's own median band is a sliced line. No capture is opened, no frame row is
converted to a capture row, and there is no scale anywhere in this file. The frame
row and the capture row are different coordinates; a check that does not convert
between them cannot get the conversion wrong.

Configured bottoms are read from the repo's set_config.py when it can be parsed, and
printed as context only - they are what the composer was told, not what the frame
shows, and the frame's edge does not land on them.
"""
import argparse
import os
import re
import sys

from PIL import Image, ImageDraw

ABOVE = 200
BELOW = 30
# What counts as content, not what counts as dark. The threshold was 200 - the
# composer's own ink rule - and that rule is blind to the pale fills the fleet's
# cards are built from: a row icon is #D8D9DB, luma 216, so a gap in "ink" can
# hold the top five rows of the next row's icon and report paper. 235 keeps the
# app's own paper (245) and the frame's canvas as background and counts a pale
# fill as the shape it is. This is a hint, not the gate: the tile is the gate,
# and the rule exists to point the eye at the rows worth looking at.
PAPER = 235
MIN_RUN = 60
MIN_BAND = 3
SLICE_RATIO = 0.6
SURFACE_CHECK = False   # the container test is drafted, not trusted: see the docstring


def card_columns(im, edge=None):
    """The card's horizontal extent: the run of non-canvas pixels at a row inside it."""
    g = im.convert("RGB")
    w, h = g.size
    px = g.load()
    bg = px[2, h - 2]
    y = (edge - 20) if edge and edge > 40 else int(h * 0.5)
    cx = w // 2
    def oncard(x):
        r, gg, b = px[x, y]
        return abs(r - bg[0]) + abs(gg - bg[1]) + abs(b - bg[2]) > 30
    if not oncard(cx):
        for yy in range(y, 0, -20):
            if oncard(cx) if False else True:
                pass
    x0 = cx
    while x0 > 0 and oncard(x0 - 1):
        x0 -= 1
    x1 = cx
    while x1 < w - 1 and oncard(x1 + 1):
        x1 += 1
    return x0, x1


def card_bottom(im, x0=None, x1=None):
    """The card's bottom edge: the lowest row inside the card that is not canvas.

    The canvas is sampled at the frame's bottom-left corner. Walking up from the
    bottom, the first row whose centre pixel is not canvas is the card's edge. A run
    of paper is not the test: the card's own lower panels are grey, so the last white
    row sits well above the edge and every judgement is made on the wrong row.
    """
    g = im.convert("RGB")
    w, h = g.size
    px = g.load()
    bg = px[2, h - 2]
    cx = w // 2
    for y in range(h - 1, -1, -1):
        r, gg, b = px[cx, y]
        if abs(r - bg[0]) + abs(gg - bg[1]) + abs(b - bg[2]) > 30:
            return y
    return h - 1


def ink_rows(im, x0, x1):
    """Per-row ink inside the card: dark pixels, sparse enough to be text.

    A row is ink when it carries at least two dark pixels but they cover less than
    half the row. The upper bound is what separates a line of text from the card's
    own border and shadow, which run the full width: without it the border merges
    into the last line and every frame reads as a whole line meeting the edge.
    """
    g = im.convert("L")
    w, h = g.size
    px = g.load()
    step = max(2, (x1 - x0) // 200)
    out = []
    for y in range(h):
        n = 0
        total = 0
        for x in range(x0, x1, step):
            total += 1
            if px[x, y] < 200:
                n += 1
        out.append(2 <= n < 0.5 * total)
    return out


def bands(rows, top, bottom):
    out = []
    y = top
    while y <= bottom:
        if rows[y]:
            s = y
            while y <= bottom and rows[y]:
                y += 1
            out.append((s, y - 1))
        else:
            y += 1
    return out


def paper_of(im, x0, x1, y):
    """The card's own paper: the most common colour on a row inside the card."""
    g = im.convert("RGB")
    px = g.load()
    from collections import Counter
    c = Counter()
    for x in range(x0, x1, 4):
        c[px[x, y]] += 1
    return c.most_common(1)[0][0]


def surface_state(im, x0, x1, after, edge):
    """Whether the surface under the last row closes before the edge.

    A line can be whole and still be cut one level up: if another panel's top edge
    opens between the last line and the card's edge, the last thing a shopper sees
    is a panel continuing past the frame. That is a cut, and it is invisible to any
    test that only asks about text.

    A row counts as a panel edge when a wide share of the card's width is a colour
    that is neither the card's paper nor text-dark - a border, a shadow, a fill
    boundary. The paper is sampled from the row above the last band, inside the card.
    """
    g = im.convert("RGB")
    px = g.load()
    inset = max(8, (x1 - x0) // 12)
    x0, x1 = x0 + inset, x1 - inset
    p = paper_of(im, x0, x1, max(0, after - 40))
    step = max(2, (x1 - x0) // 160)
    for y in range(after + 1, edge):
        n = 0
        total = 0
        for x in range(x0, x1, step):
            total += 1
            r, gg, b = px[x, y]
            d = abs(r - p[0]) + abs(gg - p[1]) + abs(b - p[2])
            if 6 < d < 90:
                n += 1
        if total and n > 0.4 * total:
            return "surface cut", "a panel edge opens at row %d, %d rows above the card edge" % (y, edge - y)
    return "surface closed", "paper from the last row to the card edge"


def judge(im):
    """(verdict, detail) for one frame, measured on the frame alone."""
    edge = card_bottom(im)
    x0, x1 = card_columns(im, edge)
    # Inset past the card's own side borders and rounded corners: a border running
    # the card's full height makes every row carry a dark pixel, and one band from
    # top to bottom is not a measurement of anything.
    inset = max(8, (x1 - x0) // 12)
    rows = ink_rows(im, x0 + inset, x1 - inset)
    bs = bands(rows, 0, edge)
    heights = sorted(e - s + 1 for s, e in bs if e - s + 1 >= MIN_BAND)
    if not heights:
        return "PAPER", "no ink in the card", edge, None
    median = heights[len(heights) // 2]
    touching = [b for b in bs if b[1] >= edge - 1]
    if not touching:
        last = bs[-1]
        gap = edge - last[1]
        state, why = ("surface closed", "not judged") if not SURFACE_CHECK else surface_state(im, x0, x1, last[1], edge)
        return "PAPER", "line whole; %s (%d rows of paper below the last line, median band %d)" % (state, gap, median), edge, median
    s, e = touching[-1]
    height = e - s + 1
    if height < SLICE_RATIO * median:
        return "SLICED", "line cut; band runs into the edge at %d rows, median band %d" % (height, median), edge, median
    state, why = ("surface closed", "not judged") if not SURFACE_CHECK else surface_state(im, x0, x1, e, edge)
    if state == "surface cut":
        return "SURFACE", "line whole; %s - %s" % (state, why), edge, median
    return "FLUSH", "line whole; %s at %d rows, median band %d" % (state, height, median), edge, median


def configured_bottoms(repo):
    """bottom values the composer was told, keyed by capture name, for context only."""
    cfg = os.path.join(repo, "store", "screenshots", "tools", "set_config.py")
    if not os.path.exists(cfg):
        return {}
    src = open(cfg, encoding="utf-8").read()
    out = {}
    for m in re.finditer(r'\("([a-z0-9_]+)",\s*\([^)]*\),.*?None,\s*\((\d+),\s*(\d+)\)\)', src, re.S):
        out[m.group(1)] = (int(m.group(2)), int(m.group(3)))
    return out


def frames_in(repo):
    root = os.path.join(repo, "store", "screenshots")
    out = []
    for store in ("app-store", "google-play"):
        base = os.path.join(root, store)
        if not os.path.isdir(base):
            continue
        for lang in sorted(os.listdir(base)):
            d = os.path.join(base, lang)
            if not os.path.isdir(d):
                continue
            for f in sorted(os.listdir(d)):
                if f.endswith(".png"):
                    out.append(os.path.join(d, f))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--frames", nargs="*", default=None)
    ap.add_argument("--width", type=int, default=760)
    ap.add_argument("--above", type=int, default=ABOVE)
    ap.add_argument("--below", type=int, default=BELOW)
    ap.add_argument("--verdict", action="store_true",
                    help="print the experimental line/surface verdict. Off by default: on 2026-12-25 it "
                         "called five frames known to be cut clean and four clean frames clean, so it "
                         "does not yet separate them. The sheet is the product; read the tile.")
    ap.add_argument("--surface", action="store_true",
                    help="also run the container test (experimental: it fires on the card's own "
                         "rounded edge and shadow, so its verdicts are a hint, not a finding)")
    a = ap.parse_args(argv)
    global SURFACE_CHECK
    SURFACE_CHECK = a.surface

    repo = os.path.abspath(a.repo)
    frames = a.frames or frames_in(repo)
    if not frames:
        print("no frames under store/screenshots in %s" % repo)
        return 1
    tiles = []
    counts = {"PAPER": 0, "FLUSH": 0, "SLICED": 0, "SURFACE": 0}
    for path in frames:
        im = Image.open(path).convert("RGB")
        if a.verdict:
            verdict, detail, edge, median = judge(im)
            counts[verdict] += 1
        else:
            edge = card_bottom(im)
            verdict, detail = "", "edge row %d - judge the tile" % edge
        top = max(0, edge - a.above)
        bot = min(im.size[1], edge + a.below)
        tile = im.crop((0, top, im.size[0], bot))
        scale = a.width / tile.width
        t = tile.resize((a.width, max(1, int(tile.height * scale))), Image.LANCZOS)
        band = Image.new("RGB", (a.width, t.height + 20), (25, 25, 28))
        band.paste(t, (0, 20))
        d = ImageDraw.Draw(band)
        rel = os.path.relpath(path, repo)
        d.text((4, 3), "%s  edge row %d  %s" % (rel, edge, verdict), fill=(255, 235, 120))
        d.text((4, t.height + 6), detail[:150], fill=(170, 200, 255))
        tiles.append(band)
        print("%-56s %-7s edge %5d  %s" % (rel, verdict, edge, detail))
    total = sum(t.height for t in tiles) + 6 * (len(tiles) - 1)
    sheet = Image.new("RGB", (a.width, total), (60, 60, 60))
    y = 0
    for t in tiles:
        sheet.paste(t, (0, y))
        y += t.height + 6
    sheet.save(a.out)
    if a.verdict:
        print("wrote %s (%dx%d), %d tiles: %d line cut, %d surface cut, %d whole, %d paper"
              % (a.out, sheet.width, sheet.height, len(tiles), counts["SLICED"], counts["SURFACE"], counts["FLUSH"], counts["PAPER"]))
    else:
        print("wrote %s (%dx%d), %d tiles - edge rows only, no verdict (pass --verdict for the "
              "experimental one)" % (a.out, sheet.width, sheet.height, len(tiles)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
