# -*- coding: utf-8 -*-
"""How much of a frame's height its art uses, measured against the frame's own paper.

The first version of this took the commonest colour at the frame's edges as THE
background and counted any pixel more than 24 away from it as art. That holds on
a flat canvas and fails on a gradient: rentledger's canvas runs from
(14,89,73) at the top to (8,47,39) at the bottom, so everything below the middle
differed from the one sampled colour by more than the tolerance and all four
English Play frames measured 100.0 - the number a frame gets when its art runs
off the bottom edge. A metric that cannot tell a gradient from a cut is worse
than no metric, because 100 is exactly the reading that means "this frame is
broken".

So the background is measured per row, from that row's own edge pixels: the
frame's left and right margins are canvas by construction, and whatever they are
at row y is what paper is at row y. A row counts as art when enough of its
middle differs from its own edges.

    from fill import fill_pct
    fill_pct("/tmp/set/google-play/en/01.png")
"""
from collections import Counter

TOL = 24        # per-channel difference that still counts as the same paper
MARGIN = 0.06   # share of the frame's width treated as canvas at each side


def _row_paper(px, w, y, margin_px):
    """The paper colour on row y, from the frame's own left and right margins."""
    c = Counter()
    for x in range(0, margin_px):
        c[px[x, y]] += 1
        c[px[w - 1 - x, y]] += 1
    if not c:
        return None
    return c.most_common(1)[0][0]


def fill_pct(path):
    """Share of the frame's height its art reaches, 0-100."""
    from PIL import Image
    with Image.open(path) as im:
        im = im.convert("RGB")
        w, h = im.size
        px = im.load()
        margin = max(2, int(w * MARGIN))
        step = max(1, (w - 2 * margin) // 240)
        xs = list(range(margin, w - margin, step))
        need = max(2, int(len(xs) * 0.02))
        last = 0
        for y in range(h):
            paper = _row_paper(px, w, y, margin)
            if paper is None:
                continue
            ink = 0
            for x in xs:
                c = px[x, y]
                if (abs(c[0] - paper[0]) > TOL or abs(c[1] - paper[1]) > TOL
                        or abs(c[2] - paper[2]) > TOL):
                    ink += 1
                    if ink > need:
                        break
            if ink > need:
                last = y
        return 100.0 * (last + 1) / h
