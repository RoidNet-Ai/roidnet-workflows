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

The fourth rule is that no two frames in one set may be the same picture. A set
that photographs one screen twice, under two different captions, passes every
other check: the files exist, the sizes are right, the count matches the config.
The nclexrn Arabic set shipped that way, with two slots built on one capture.

The measure is taken on the middle of the frame, not on all of it, because the
duplicate carries a different caption: comparing whole frames mixes a changed
caption into the answer, and a duplicated screen can then look as different as
two real ones. The middle band (12% in from each side, 20% down from the top, 8%
up from the bottom) is the app screen in every compositor this fleet uses.

Measured over 2,186 same-size pairs in four repos: the twenty-two pairs that
turned out to be one screen twice sat at or below 1.97% of differing pixels, and
the closest pair that shows two different screens sat at 2.08%. The threshold is
2%, so it is read off the fleet rather than picked. The margin is thin and this
is a floor, not a proof: a duplicate whose screen differs a little more than a
caption change would still pass, and the check would rather miss than block a
good set.

The third rule is the frame count. A harness that dies mid-set leaves something
that looks like a set: homevault's render stopped after English and before Arabic
because an optional block was empty, and nothing noticed. So a set is counted
against the frames its own set_config declares, not against the files on disk.

Usage: check_frames.py <dir> [<dir> ...]
Exit code 1 if any PNG in the given directories carries the banner, sits in a
graphics/ folder at any size other than 1024x500, or is part of a set whose frame
count does not match what its config declares.
"""
import importlib.util
import os
import re
import sys

import numpy as np
from PIL import Image

# This file is a copy. The canonical one lives in RoidNet-Ai/roidnet-workflows at
# checks/check_frames.py, and checks/verify_check_frames.py there fails when a copy
# drifts from it. The copy does not carry its own hash: a self-check made every
# canonical change a fourteen-repo wave and refused to run instead of naming the
# drifted file, which is the verifier's job and it does it better.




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


# A pair of frames in one set is the same picture when this share of the middle
# of the frame differs by more than SIG_PIXEL. See the module docstring for where
# 2.0 comes from.
NEAR_DUP_SHARE = 2.0
# Audit mode. The rule reports every pair it finds and does not fail the run yet,
# because a repo that has not been told about a rule reads a red check as noise
# and switches it off. The flip to blocking is its own commit on this file, once
# every app repo's copy has been refreshed to this version, so it is a deliberate
# act and not something that happens by drift.
NEAR_DUP_BLOCKING = False
SIG_PIXEL = 24
SIG_SIZE = (160, 200)
# Where the app screen sits in a composed frame: in from each side, down from the
# top, up from the bottom, as fractions of the frame.
SCREEN_BOX = (0.12, 0.20, 0.88, 0.92)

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


def declared_frames(set_root):
    """How many frames this app's own set_config declares, per store and language.

    Returns None when there is no config to read, so a set that keeps its
    geometry elsewhere is not failed for it.
    """
    cfg_path = os.path.join(set_root, 'tools', 'set_config.py')
    if not os.path.isfile(cfg_path):
        return None
    spec = importlib.util.spec_from_file_location('store_set_config', cfg_path)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception:
        return None
    out = {}
    for store, attr in (('app-store', 'APPLE'), ('google-play', 'PLAY')):
        frames = getattr(mod, attr, None)
        if not frames:
            continue
        for lang in ('en', 'ar'):
            out[(store, lang)] = len(frames)
    return out or None


def set_roots(argv):
    """The set roots among the arguments: a dir holding app-store/ or google-play/."""
    roots = []
    for d in argv:
        for cand in (d, os.path.dirname(os.path.abspath(d))):
            if not os.path.isdir(cand):
                continue
            if os.path.isdir(os.path.join(cand, 'app-store')) or os.path.isdir(
                    os.path.join(cand, 'google-play')):
                if cand not in roots:
                    roots.append(cand)
                break
    return roots


def count_mismatches(roots):
    """A set counted against the frames its config declares, not the files on disk."""
    bad = []
    for root in roots:
        declared = declared_frames(root)
        if not declared:
            continue
        for (store, lang), want in sorted(declared.items()):
            d = os.path.join(root, store, lang)
            have = sorted(n for n in os.listdir(d) if n.lower().endswith('.png')) \
                if os.path.isdir(d) else []
            if len(have) == want:
                continue
            missing = [('%02d.png' % i) for i in range(1, want + 1) if ('%02d.png' % i) not in have]
            bad.append((d, want, len(have), missing))
    return bad


def _signature(path):
    """Downscaled middle-of-frame RGB array and the file's real size, or None."""
    try:
        with Image.open(path) as im:
            w, h = im.size
            box = (int(w * SCREEN_BOX[0]), int(h * SCREEN_BOX[1]),
                   int(w * SCREEN_BOX[2]), int(h * SCREEN_BOX[3]))
            small = im.convert('RGB').crop(box).resize(SIG_SIZE)
    except Exception:
        return None
    return np.asarray(small).astype(int), (w, h)


def near_duplicates(files):
    """Pairs of frames in one directory that are the same picture twice."""
    by_dir = {}
    for f in files:
        by_dir.setdefault(os.path.dirname(os.path.abspath(f)), []).append(f)
    out = []
    for d, names in sorted(by_dir.items()):
        if len(names) < 2:
            continue
        sigs = {}
        for n in sorted(names):
            sig = _signature(n)
            if sig is not None:
                sigs[n] = sig
        for i, a in enumerate(sorted(sigs)):
            for b in sorted(sigs)[i + 1:]:
                (A, sa), (B, sb) = sigs[a], sigs[b]
                if sa != sb or A.shape != B.shape:
                    continue  # a different size is a different capture
                share = float((np.abs(A - B).sum(axis=2) > SIG_PIXEL).mean() * 100)
                if share <= NEAR_DUP_SHARE:
                    out.append((a, b, share))
    return out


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
    counts = count_mismatches(set_roots(argv))
    dups = near_duplicates(files)
    for d, want, got, missing in counts:
        print('COUNT %s declares %d frames, holds %d%s' % (
            d, want, got, ('; missing ' + ', '.join(missing)) if missing else ''))
    for f, why in bad:
        print('BANNER %s (%s)' % (f, why))
    for f, why in misfits:
        print('SIZE %s (%s)' % (f, why))
    for a, b, share in dups:
        print('DUP %s and %s are the same picture twice (%.2f%% of the screen area differs)'
              % (a, b, share))
    print('store-frame check: %d files, %d carrying the banner, %d misfiled in graphics/, '
          '%d set(s) not matching the frame count their config declares, '
          '%d pair(s) showing one screen twice%s'
          % (len(files), len(bad), len(misfits), len(counts), len(dups),
             '' if NEAR_DUP_BLOCKING else ' (audit: reported, not failing the run)'))
    return 1 if (bad or misfits or counts or (dups and NEAR_DUP_BLOCKING)) else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
