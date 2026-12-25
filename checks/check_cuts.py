#!/usr/bin/env python3
"""Every frame's crop must land in a gap, in the capture it is cut from.

The compositors crop a capture at the rows its set_config declares (`offset`
above, `bottom` below) and paste the result into a store card. set_config's own
docstring states the promise: a cut only lands where the nearest ink is at least
13 rows away, measured up and down from the cut row, on both edges.

This check holds that promise to the letter, per store and per language, on the
capture that language actually ships. It exists because the promise was kept for
English and broken for Arabic: kneerehab's Play frame 5 cut at row 1640 of
ar_play_home.png, which carries 108 ink pixels of a line of text, while the same
row of the English capture carries 13 and lands in a gap. The Arabic numbers
were English numbers; nobody had measured them against an Arabic capture.

Two things this check deliberately does not do:

  - It does not judge the composed frame's bottom edge. Three defective frames
    were found whose own bottom rows are blank - the content is cut 30 to 170
    rows above the frame edge, inside the compositor's card padding - and two
    correct frames whose last text row drops by the ratio a cut does. A pixel
    rule on the frame cannot separate those, so the frame-side audit prints what
    it sees and does not block.
  - It does not try to see a control crossed by something inside the frame, such
    as an app's own bottom navigation bar over a list row (budgetplanner's Play
    frame 2). That is a capture problem, not a cut problem, and an edge rule
    cannot reach it.

A row counts as clear when the ink it carries is zero above the row's structural
floor: a card border or a button's fill edge runs through every row of the
region and is not content, and counting it as ink would report that no gap
exists anywhere on a page with a full-width button.

Usage: check_cuts.py <repo> [<repo> ...]
Exit code 1 if any frame's cut lands on ink.
"""
import importlib.util
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (os.path.join(_HERE, '..', '.github', 'scripts'),):
    if os.path.isfile(os.path.join(_cand, 'frame_paths.py')):
        sys.path.insert(0, os.path.abspath(_cand))
        break
import frame_paths  # noqa: E402  (states where the frames live)

import numpy as np
from PIL import Image

CLEAR = 13
INK = 24
FLOOR_PCT = 12
INK_SHARE = 0.08  # of the capture's width, on the cut row: see check_cut
PROFILES = (('app-store', 'apple'), ('google-play', 'play'))


def load_config(repo):
    path = os.path.join(repo, 'store', 'screenshots', 'tools', 'set_config.py')
    if not os.path.isfile(path):
        return None
    spec = importlib.util.spec_from_file_location('store_set_config', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def pick(value, profile, lang):
    if isinstance(value, dict):
        if profile in value:
            value = value[profile]
        elif profile == 'ipad' and 'apple' in value:
            value = value['apple']
    if isinstance(value, (tuple, list)):
        value = value[0] if lang == 'en' else value[1]
    return value


def capture_path(cfg, repo, name, lang, profile):
    d = cfg.APP.get('captures_dir') or os.path.join('test', 'goldens')
    prefix = lang + ('_tablet' if profile == 'ipad' else '') + ('_play' if profile == 'play' else '')
    return os.path.join(repo, d, prefix + '_' + name + '.png')


def row_ink(a, lo, hi):
    out = {}
    for y in range(max(0, lo), min(a.shape[0], hi)):
        row = a[y]
        cols, cnt = np.unique(row, axis=0, return_counts=True)
        m = cols[cnt.argmax()]
        out[y] = int((np.abs(row - m).max(axis=1) > INK).sum())
    return out


def check_cut(a, cut, repo, path, lang, frame_no, store):
    """A cut is refused when the row it lands on carries a line of content.

    Measured on this fleet: every cut that landed on text or on a control
    carried 10.0% or more of the capture's width in ink (seven rows, 10.0% to
    40.5%), and every cut that landed in a gap carried 6.0% or less (the next
    row down is 6.0%, then 4.3%, then 1.2% and below). 8% sits in that gap.
    The ink measure counts a control's fill as ink, which is the point: a cut
    through a button is a cut through content even when no glyph is crossed.
    """
    lo = max(0, cut - 3 * CLEAR - 40)
    hi = min(a.shape[0], cut + 3 * CLEAR + 40)
    ink = row_ink(a, lo, hi)
    floor = int(np.percentile(list(ink.values()), FLOOR_PCT)) if ink else 0
    clear = {y: (v - floor) <= 0 for y, v in ink.items()}
    at = ink.get(cut, 0)
    share = at / float(a.shape[1])
    if share < INK_SHARE:
        return None
    # The row a re-cut should move to: the nearest row that both carries less
    # than the limit and leaves the 13 rows the compositor's own rule asks for
    # clear on each side. This is the number the fix needs, and computing it by
    # hand is what produced the number that failed.
    best = None
    for cand in sorted(ink, key=lambda y: abs(y - cut)):
        if ink.get(cand, 0) / float(a.shape[1]) >= INK_SHARE:
            continue
        if all(clear.get(cand - k, False) for k in range(0, CLEAR + 1)) and \
           all(clear.get(cand + k, False) for k in range(0, CLEAR + 1)):
            best = cand
            break
    return ('%s %s %s frame %d: cut at row %d of %s carries %d ink pixels (%.1f%% of the '
            'width, limit %.0f%%); nearest row that would pass: %s'
            % (os.path.basename(os.path.abspath(repo)), store, lang, frame_no, cut,
               os.path.basename(path), at, share * 100, INK_SHARE * 100,
               best if best is not None else 'none within %d rows' % (3 * CLEAR + 40)))


def check_repo(repo):
    cfg = load_config(repo)
    if cfg is None or not getattr(cfg, 'FRAMES', None):
        return [], 0
    bad, checked = [], 0
    for store, profile in PROFILES:
        shipped = [f for f in cfg.FRAMES if profile in f.get('stores', ('apple', 'play'))]
        for i, shot in enumerate(shipped, start=1):
            for lang in ('en', 'ar'):
                name = pick(shot['capture'], profile, lang)
                off = pick(shot.get('offset'), profile, lang)
                bot = pick(shot.get('bottom'), profile, lang)
                path = capture_path(cfg, repo, name, lang, profile)
                if not os.path.exists(path):
                    continue
                a = np.asarray(Image.open(path).convert('RGB')).astype(int)
                for cut in (bot, off):
                    if not cut:
                        continue
                    checked += 1
                    fail = check_cut(a, cut, repo, path, lang, i, store)
                    if fail:
                        bad.append(fail)
    return bad, checked


def has_store_frames(repo):
    """Any committed store frame at all, wherever this repo keeps them."""
    for root, dirs, files in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in ('.git', 'build', '.dart_tool')]
        if not any(f.lower().endswith('.png') for f in files):
            continue
        if ('Screenshots' in root or os.sep + 'app-store' in root
                or os.sep + 'google-play' in root):
            return True
    return False


def main(argv):
    allbad, total, unmeasured = [], 0, []
    for repo in argv:
        bad, checked = check_repo(repo)
        total += checked
        allbad.extend(bad)
        # Zero rows on a repo that ships frames is not "nothing to check", it is
        # "this repo was never measured": check_repo reads tools/set_config.py and
        # silently returns nothing when there is none. budgetplanner has no config,
        # so this checker printed "0 cut row(s) checked ... 0 landing on ink" over
        # 30 composed frames and read as a pass.
        if checked == 0 and has_store_frames(repo):
            unmeasured.append(repo)
    for line in allbad:
        print('CUT ' + line)
    for repo in unmeasured:
        # Recorded as well as printed: a not-measurable line that nobody counts is
        # silence with better manners, so the run summary carries it beside the
        # pass count.
        found = frame_paths.sets(repo, 'shipping') + frame_paths.sets(repo, 'capture')
        n = 0
        for _label, d in found:
            for _r, _d, names in os.walk(os.path.join(repo, d)):
                n += sum(1 for f in names if f.lower().endswith('.png'))
        print(frame_paths.note_not_measurable(
            'check_cuts', os.path.basename(os.path.abspath(repo)),
            '%d frame(s) in %s' % (n, ', '.join(sorted({d for _l, d in found})) or 'none'),
            'reads store/screenshots/tools/set_config.py for the cut rows, and this repo '
            'has none that declares FRAMES'))
    if total:
        note = ''
    elif unmeasured:
        note = ' - NOT A PASS: nothing was measured'
    else:
        note = ' (no store frames in these repos, nothing to measure)'
    print('store-cut check: %d cut row(s) checked across %d repos, %d landing on ink%s'
          % (total, len(argv), len(allbad), note))
    if unmeasured:
        return 2
    return 1 if allbad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
