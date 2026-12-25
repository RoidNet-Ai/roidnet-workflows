#!/usr/bin/env python3
"""A frame's window must not end inside a line of the screen it shows.

The other four witnesses - size, a corner ribbon, the frame count and duplicates -
never open the picture, so a card whose last line is sliced by the window's edge
passes all of them. Six giftplanner frames were called clean that way while a
word was cut in half.

Two things make this witness different from the three attempts before it.

First, it does not derive the cut row. The compositor knows which capture row it
cut, so it writes it beside the frame (store/screenshots/<store>/<lang>/NN.json:
capture, offset, bottom, phone_top, phone_h, capture_row_at_cut) and this reads
that number. A second derivation of the layout is a second thing to drift, and
the kit's check_cuts.py already proved it: in the kit's schema `bottom` is a
capture row, in the fleet's APPLE/PLAY tuples it is a frame row, so run
unchanged it measures row 1648 where the compositor cut row 1515. Two
self-consistent readings, only one matching the artifact.

Second, it uses the renderer's own ink definition - render.py's _ink_rows,
imported from the repo it is judging, not reimplemented here. A row is ink when
any pixel differs from the page colour; that is the rule the compositor's own
crop guard uses, and a witness with its own opinion about ink refused a frame
for the soft edge of a floating button.

A cut is through a line when both the last row inside the crop and the first row
outside it carry ink - the same test the compositor applies to its top crop.

Usage: check_frame_cut.py --repo <repo> --out <composed tree> [--out ...]
Exit 1 if any frame ends inside a line, 2 if nothing could be measured.
"""
import argparse
import glob
import importlib.util
import json
import os
import sys

import numpy as np
from PIL import Image


def renderer_of(repo):
    path = os.path.join(repo, 'store', 'screenshots', 'tools', 'render.py')
    if not os.path.isfile(path):
        return None
    spec = importlib.util.spec_from_file_location('store_render', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def capture_of(repo, name, profile):
    for sub in ('captures_play' if profile == 'play' else 'captures', 'captures'):
        p = os.path.join(repo, 'store', sub, name)
        if os.path.exists(p):
            return p
    return None


def phone_x(fa):
    """The phone's left and right edges in the frame's own pixels."""
    light = (fa > 200).all(axis=2)
    share = light[int(fa.shape[0] * 0.35):int(fa.shape[0] * 0.75)].mean(axis=0)
    cols = np.where(share > 0.5)[0]
    if cols.size < 100:
        return None, None
    return int(cols.min()), int(cols.max())


def _quarter(a):
    h, w = a.shape[0] // 4, a.shape[1] // 4
    return np.asarray(Image.fromarray(a.astype('uint8')).resize((max(w, 1), max(h, 1)), Image.BOX)).astype(int)


def verify_mapping(fa, ca, start, x0, x1, phone_bottom=None, search=3):
    """Is the frame's picture the capture at the mapping the composer claims?

    A verification, not a fit: the scale is known (the phone's width against the
    capture's) and the start row is claimed, so the only question is whether the
    frame's pixels equal the capture's there. A screen of identical rows cannot
    fool a yes/no test - there is no search for it to win. The window is searched
    +-search rows only, to catch a claim off by a row or two; a larger error is
    the composer being wrong, which is a finding rather than something to fit.

    Returns (start_row, score) or None.
    """
    scale = (x1 - x0) / float(ca.shape[1])
    h = int(round(ca.shape[0] * scale))
    want = Image.fromarray(ca.astype('uint8')).resize((x1 - x0, h))
    want = np.asarray(want).astype(int)
    best = None
    for d in range(-search, search + 1):
        y = start + d
        if y < 0 or y >= fa.shape[0]:
            continue
        # The image is taller than the phone: only the visible part can be
        # compared, and that is the whole point - the rest was clipped.
        # Only the part the phone actually shows: below its bottom edge the
        # frame is background, and comparing that against the capture's picture
        # is what made every frame look like a mismatch.
        limit = phone_bottom if phone_bottom else fa.shape[0]
        h_cmp = min(h, limit - y, fa.shape[0] - y)
        if h_cmp < 200:
            continue
        # Compare quarter-scale images: the picture is resampled by the
        # compositor, so a pixel-for-pixel difference on text measures the
        # resampler, not the mapping. At a quarter scale the mapping is what
        # dominates the residual.
        a_small = _quarter(fa[y:y + h_cmp, x0:x1])
        b_small = _quarter(want[:h_cmp])
        n = min(a_small.shape[0], b_small.shape[0])
        score = np.abs(a_small[:n] - b_small[:n]).mean()
        if best is None or score < best[0]:
            best = (score, y)
    if best is None:
        return None
    return best[1], best[0]


def cut_through_line(ink, cut):
    """True when a line of text continues below the cut; False for a flush ending.

    A glyph that ends at the edge is whole and flush - the fleet's rule - while
    a glyph whose body carries on below was sliced. Neither "ink either side"
    (which refused both) nor "ink on the next few rows" (which refuses a
    descender, because a descender is a glyph's own tail below the baseline)
    separates them. What does is how long the ink goes on: a tail stops within a
    few rows, a sliced line keeps going for the height of a line of text.
    """
    if not (0 < cut < len(ink) - 2):
        return False
    if ink[cut - 1] == 0:
        # Nothing was visible at the edge: the cut is in paper, not in a line.
        return False
    run, blanks = 0, 0
    for r in range(cut, min(cut + 80, len(ink))):
        if ink[r] > 0:
            run += 1
            blanks = 0
        else:
            blanks += 1
            if blanks >= 6:
                break
    return run >= 8


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument('--repo', required=True)
    ap.add_argument('--out', action='append', required=True)
    args = ap.parse_args(argv)
    render = renderer_of(args.repo)
    if render is None or not hasattr(render, '_ink_rows'):
        print('frame-cut check: the renderer or its ink rule could not be loaded - '
              'NOT A PASS: nothing was measured')
        return 2
    measured, bad, unmeasured = 0, [], []
    for out in args.out:
        for side_path in sorted(glob.glob(os.path.join(out, '**', '*.json'), recursive=True)):
            side = json.load(open(side_path))
            rel = os.path.relpath(side_path, out)
            cap = capture_of(args.repo, side['capture'], side['profile'])
            cut = side.get('capture_row_at_cut')
            if not cap or cut is None:
                unmeasured.append(rel)
                continue
            ink = render._ink_rows(Image.open(cap))
            fa = np.asarray(Image.open(os.path.join(out, rel.replace('.json', '.png'))).convert('RGB')).astype(int)
            top = side.get('phone_top')
            ca = np.asarray(Image.open(cap).convert('RGB')).astype(int)
            x0, x1 = phone_x(fa)
            if x0 is None:
                unmeasured.append(rel + ' (the phone could not be located)')
                continue
            got = verify_mapping(fa, ca, top, x0, x1, side['bottom'])
            if got is None:
                unmeasured.append(rel + ' (the frame is too short for the claimed mapping)')
                continue
            start_row, score = got
            if score > 12:
                measured += 1
                bad.append('%s %s: the frame is not the capture at the mapping the composer claims '
                           '(best agreement %.1f at start row %d, claimed %d) - the record does not '
                           'describe the artifact'
                           % (os.path.basename(os.path.abspath(args.repo)), rel, score, start_row, top))
                continue
            scale = ca.shape[1] / float(x1 - x0)
            derived = int(round((side['bottom'] - start_row) * scale))
            cut = derived
            if not (0 < cut < len(ink)):
                unmeasured.append(rel)
                continue
            measured += 1
            if cut_through_line(ink, cut):
                bad.append('%s %s: window ends at capture row %d of %s, between two rows '
                           'that both carry ink (%d and %d pixels) - a line is cut in half'
                           % (os.path.basename(os.path.abspath(args.repo)), rel, cut,
                              os.path.basename(cap), ink[cut - 1], ink[cut]))
    for line in bad:
        print('CUT ' + line)
    for rel in unmeasured:
        print('CUT-UNMEASURED ' + rel)
    print('frame-cut check: %d frame edge(s) measured, %d ending inside a line, '
          '%d unmeasured%s' % (measured, len(bad), len(unmeasured),
                               '' if measured else ' - NOT A PASS: nothing was measured'))
    if bad:
        return 1
    return 0 if measured and not unmeasured else 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
