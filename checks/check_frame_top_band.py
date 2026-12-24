#!/usr/bin/env python3
"""Is there a black band inside the top of a composed store frame?

The defect this looks for, found on budgetplanner 2026-12-24: a capture taken in
immersive mode keeps the status bar's space as a pure black band - 102 rows of
1920 at 7 inches, 137 of 2560 at 10, colour (0,0,0) - because the status bar's
icons are hidden but the app's window still stops below that space. A composer
that trusts a sidecar reading "immersive=1 bars=0x0" crops nothing and the band
ships inside the phone, where it is invisible to an eye checking the bezel: the
band and the bezel are both dark.

So the test is a number, not a look. For one frame of every committed store set,
find a run of pure-black rows across most of the frame's width near the top of
the picture, and report where it starts and how tall it is. Zero is the answer
for a set composed from a capture whose top is app content.

    check_frame_top_band.py REPO [REPO ...]

Exit 1 if any set carries a band, 0 if none do, 2 if no set was readable.
"""

import glob
import os
import sys

from PIL import Image

BLACK = 8          # a channel at or below this is black, not dark
MIN_ROWS = 24      # shorter than this is a border, not a status bar's space
WIDTH_SHARE = 0.6  # the band spans most of the frame, not a card or a corner
TOP_SHARE = 0.30   # the top of the picture: above this it is the frame's edge


def sets_in(repo):
    """One frame per committed set, as (label, path)."""
    found = []
    patterns = [
        ('play', 'fastlane/metadata/android/*/images/*Screenshots'),
        ('apple', 'app-store/*'),
        ('apple', 'google-play/*'),
    ]
    for store, pat in patterns:
        for d in sorted(glob.glob(os.path.join(repo, pat))):
            pngs = sorted(glob.glob(os.path.join(d, '*.png')))
            if pngs:
                found.append(('%s %s' % (store, os.path.relpath(d, repo)), pngs[0]))
    return found


def black_band(path):
    """(start_row, rows) of the first pure-black band near the top, or (None, 0)."""
    im = Image.open(path).convert('RGB')
    w, h = im.size
    px = im.load()
    step = max(1, w // 200)
    limit = int(h * TOP_SHARE)
    run_start = None
    best = (None, 0)
    for y in range(limit):
        dark = 0
        total = 0
        for x in range(0, w, step):
            total += 1
            r, g, b = px[x, y]
            if r <= BLACK and g <= BLACK and b <= BLACK:
                dark += 1
        if total and dark >= total * WIDTH_SHARE:
            if run_start is None:
                run_start = y
        else:
            if run_start is not None:
                rows = y - run_start
                if rows > best[1]:
                    best = (run_start, rows)
                run_start = None
    if run_start is not None:
        rows = limit - run_start
        if rows > best[1]:
            best = (run_start, rows)
    return best


def main(argv):
    repos = [a for a in argv if not a.startswith('-')]
    if not repos:
        print(__doc__.strip().splitlines()[-1])
        return 2
    bad, readable = [], 0
    for repo in repos:
        sets = sets_in(repo)
        for label, path in sets:
            readable += 1
            start, rows = black_band(path)
            if start is not None and rows >= MIN_ROWS:
                bad.append((repo, label, os.path.basename(path), start, rows))
    for repo, label, name, start, rows in bad:
        print('BAND %s: %s %s carries %d black rows from row %d'
              % (os.path.basename(os.path.abspath(repo)), label, name, rows, start))
    if not readable:
        print('frame-top check: no store set readable in these repos')
        return 2
    print('frame-top check: %d set(s) checked across %d repos, %d carrying a black '
          'band at the top' % (readable, len(repos), len(bad)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
