#!/usr/bin/env python3
"""Refuse a rendered set that carries the framework's debug banner, and refuse a
feature-graphic folder that holds anything but the 1024x500 feature graphic.

Flutter draws a red-bordered white ribbon across a top corner of a debug build,
with the word DEBUG on it, unless MaterialApp sets debugShowCheckedModeBanner:
false. A capture harness that builds its own MaterialApp has to set that flag,
and this check exists because a flag can be dropped again by the next person.

The test is geometric, not a colour count: the ribbon's border is a thin (~1-8px)
line of saturated red running at 45 degrees for at least 140px. A chart bar is a
wide column and a card border is horizontal or vertical, so neither trips it.

The second rule is the store-tree schema's graphics rule, checked here because
every repo already runs this file over its graphics folder: store/screenshots/
graphics/<locale>/ is the feature-graphic slot, and the slot does not read the
file's name. A 1290x2796 phone frame parked there uploads as the feature graphic.
The size comes from the PNG header, not from the file's name.

Usage: check_frames.py <dir> [<dir> ...]
Exit code 1 if any PNG in the given directories carries the banner, or sits in a
graphics/ folder at any size other than 1024x500.
"""
import hashlib
import os
import re
import sys

import numpy as np
from PIL import Image

# This file is a copy. The canonical one lives in RoidNet-Ai/roidnet-workflows at
# checks/check_frames.py, and every copy must be byte-identical to it: a drifted
# check is worse than no check, because it passes. CANON_SHA256 is the hash of
# this file with this line blanked, so editing a copy makes it refuse to run
# instead of quietly checking something else.
CANON_SHA256 = "b54ef87443e12dcaf2b8610a4044e08d09f9cdffdd4d235b428b314fdad8e543"


def _self_check():
    with open(os.path.abspath(__file__), encoding="utf-8") as f:
        body = f.read()
    blanked = re.sub(r'^CANON_SHA256 = ".*"$', 'CANON_SHA256 = ""', body, count=1, flags=re.M)
    digest = hashlib.sha256(blanked.encode("utf-8")).hexdigest()
    if digest != CANON_SHA256:
        sys.stderr.write(
            "check_frames.py has drifted from the canonical copy in roidnet-workflows "
            "(checks/check_frames.py).\nlocal %s\nexpected %s\nRe-copy the canonical "
            "file; do not edit a copy.\n" % (digest, CANON_SHA256))
        raise SystemExit(2)



MIN_RUN = 140
MAX_THICK = 12


def analyse(path):
    a = np.asarray(Image.open(path).convert('RGB')).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    red = (r > 140) & ((r - g) > 55) & ((r - b) > 55)
    if not red.any():
        return None
    ys, xs = np.where(red)
    best = None
    for name, key in (('down', xs - ys), ('up', xs + ys)):
        vals, counts = np.unique(key, return_counts=True)
        if not len(counts):
            continue
        i = int(np.argmax(counts))
        run = int(counts[i])
        if run < MIN_RUN:
            continue
        sel = key == vals[i]
        px, py = xs[sel], ys[sel]
        idx = np.linspace(0, len(px) - 1, min(40, len(px))).astype(int)
        thick = []
        for j in idx:
            x0, y0 = int(px[j]), int(py[j])
            t = 0
            for step in (1, -1):
                k = 1
                while True:
                    x, y = (x0 + k, y0 - k) if name == 'down' else (x0 + k, y0 + k)
                    if 0 <= y < red.shape[0] and 0 <= x < red.shape[1] and red[y, x]:
                        t += 1
                        k += 1
                    else:
                        break
            thick.append(t + 1)
        cand = (run, float(np.median(thick)), name)
        if best is None or cand[0] > best[0]:
            best = cand
    if best and best[0] >= MIN_RUN and best[1] <= MAX_THICK:
        return best
    return None


FEATURE = (1024, 500)


def graphics_misfit(path):
    """Why this file cannot live in a graphics/<locale>/ folder, or None."""
    parts = os.path.abspath(path).split(os.sep)
    if 'graphics' not in parts[:-1]:
        return None
    try:
        with Image.open(path) as im:
            w, h = im.size
    except Exception as exc:
        return 'unreadable: %s' % exc
    if (w, h) != FEATURE:
        return '%dx%d in a feature-graphic folder (only %dx%d belongs there)' % (
            w, h, FEATURE[0], FEATURE[1])
    return None


def main(argv):
    files = []
    for d in argv:
        if os.path.isfile(d):
            files.append(d)
        for root, _dirs, names in os.walk(d):
            for n in names:
                if n.lower().endswith('.png'):
                    files.append(os.path.join(root, n))
    bad = []
    misfits = []
    for f in files:
        fit = graphics_misfit(f)
        if fit:
            misfits.append((f, fit))
        try:
            res = analyse(f)
        except Exception as exc:  # unreadable file is a failure, not a pass
            bad.append((f, 'unreadable: %s' % exc))
            continue
        if res:
            bad.append((f, 'run=%d thickness=%.1f' % (res[0], res[1])))
    for f, why in bad:
        print('BANNER %s (%s)' % (f, why))
    for f, why in misfits:
        print('SIZE %s (%s)' % (f, why))
    print('store-frame check: %d files, %d carrying the banner, %d misfiled in graphics/'
          % (len(files), len(bad), len(misfits)))
    return 1 if (bad or misfits) else 0


if __name__ == '__main__':
    _self_check()
    sys.exit(main(sys.argv[1:]))
