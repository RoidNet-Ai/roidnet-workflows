# -*- coding: utf-8 -*-
"""A review sheet of frame bottoms, measured from each frame's own last ink row.

The sheet exists so a person can judge what a frame's bottom edge does: whether
the last thing in it is whole, or sliced, or paper. It has to be built from a
measurement of the frame, not from a fixed number of rows, because a fixed
window is a constant standing in for a measurement: on 2026-12-24 a sheet cut
the last 150 rows of every frame and in the Arabic frame the label sat 17 rows
above that window, so the sheet showed an empty card and the reader concluded
the label had been cropped away. It had not - the sheet had.

So: find the frame's own card, find the last row in it that carries anything
other than the card's own paper, and start the window that many rows above it.
Every tile therefore contains the last thing the frame shows, whatever it is.

    python3 bottom_sheet.py --out /tmp/sheet.png --margin 140 frame1.png frame2.png ...

Tiles are labelled with the file's own name. Never number them.
"""
import argparse
import sys

from PIL import Image, ImageDraw

PAPER_TOLERANCE = 12   # luma difference still counted as the card's own paper
CONTENT_MIN = 3        # pixels of non-paper in a row before it counts as content


def card_columns(im):
    """The card's horizontal extent, as the widest run of light pixels.

    A frame is a light card on a dark canvas, so the light run that starts
    nearest the centre is the card. Returned as (left, right) in pixels.
    """
    g = im.convert("L")
    w, h = g.size
    row = h // 2
    px = g.load()
    best = None
    start = None
    for x in range(w):
        light = px[x, row] > 128
        if light and start is None:
            start = x
        elif not light and start is not None:
            if best is None or (x - start) > (best[1] - best[0]):
                best = (start, x - 1)
            start = None
    if start is not None and (best is None or (w - start) > (best[1] - best[0])):
        best = (start, w - 1)
    if best is None:
        return 0, w - 1
    return best


def card_bottom(g, left, right):
    """The last row at which the card still spans most of its own width.

    Below this the frame is canvas, and canvas is not content: counting it as
    content puts every tile's window at the frame's last row and the sheet stops
    measuring anything.
    """
    w, h = g.size
    px = g.load()
    span = max(1, (right - left) // 4)
    for y in range(h - 1, -1, -1):
        light = sum(1 for x in range(left, right, 4) if px[x, y] > 128)
        if light * 4 >= span:
            return y
    return h - 1


def last_content_row(im):
    """The frame's last row that carries anything but the card's own paper."""
    g = im.convert("L")
    w, h = g.size
    left, right = card_columns(im)
    bottom = card_bottom(g, left, right)
    pad = max(4, (right - left) // 40)
    left, right = left + pad, right - pad
    if right <= left:
        left, right = 0, w - 1
    px = g.load()
    step = max(1, (right - left) // 240)
    xs = list(range(left, right, step))

    # The card's paper is whatever most of the card is. Sample the card body
    # across its height and take the modal luma.
    from collections import Counter
    counts = Counter()
    for y in range(0, h, max(1, h // 200)):
        for x in xs[::4]:
            counts[px[x, y] // 4] += 1
    paper = (counts.most_common(1)[0][0] * 4) if counts else 240

    last = None
    for y in range(bottom, -1, -1):
        n = 0
        for x in xs:
            if abs(px[x, y] - paper) > PAPER_TOLERANCE:
                n += 1
                if n >= CONTENT_MIN:
                    break
        if n >= CONTENT_MIN:
            last = y
            break
    return last, paper, bottom


def build(out, frames, margin, tile_w, cols):
    tiles = []
    for path in frames:
        im = Image.open(path)
        last, paper, bottom = last_content_row(im)
        h = im.size[1]
        top = 0 if last is None else max(0, last - margin)
        crop = im.crop((0, top, im.size[0], h))
        tile_h = int(crop.size[1] * tile_w / crop.size[0])
        tiles.append((path, crop.resize((tile_w, tile_h)), last, paper))

    rows = (len(tiles) + cols - 1) // cols
    tile_h = max(t[1].size[1] for t in tiles)
    gap = 12
    sheet = Image.new("RGB", (cols * (tile_w + gap) + gap,
                              rows * (tile_h + 26) + gap), (255, 255, 255))
    d = ImageDraw.Draw(sheet)
    for i, (path, tile, last, paper) in enumerate(tiles):
        col, row = i % cols, i // cols
        x = gap + col * (tile_w + gap)
        y = gap + row * (tile_h + 26)
        parts = path.rstrip("/").split("/")
        label = "%s/%s  last content row %s (card bottom %s)" % (
            parts[-2], parts[-1], "none" if last is None else last, bottom)
        d.text((x, y), label, fill=(0, 0, 0))
        sheet.paste(tile, (x, y + 16))
    sheet.save(out)
    for path, tile, last, paper in tiles:
        print("%-28s last content row %-6s  tile top %d"
              % ("/".join(path.split("/")[-2:]), "none" if last is None else last,
                 max(0, (last or 0) - margin)))
    print("sheet: %s (%dx%d)" % (out, sheet.size[0], sheet.size[1]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--margin", type=int, default=140,
                    help="rows of the frame above its last content row to show")
    ap.add_argument("--tile-width", type=int, default=520)
    ap.add_argument("--cols", type=int, default=2)
    ap.add_argument("frames", nargs="+")
    a = ap.parse_args()
    build(a.out, a.frames, a.margin, a.tile_width, a.cols)


if __name__ == "__main__":
    sys.exit(main())
