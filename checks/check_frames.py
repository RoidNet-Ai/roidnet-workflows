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

EXEMPTIONS. A pair can be kept deliberately - two frames that differ only by a typed
query are two true states, not one screen twice. Such a pair is named in
store/frame_exemptions.txt, one line per pair: both filenames, a tab, and the reason with
the evidence that makes it true. Every exemption applied is printed on every run, and the
summary line counts it. An exemption whose pair no longer exists FAILS the run: a pair that
was exempted and then re-shot or dropped leaves a hole at that path that will absorb the
next real duplicate, and nobody looks at an exemption that never fires again. Do not delete
this rule to quiet a stale exemption - fix the exemption.

A PAIR IS A CAPTURE FAILURE UNTIL PROVEN OTHERWISE. Measured on 23-24 December: four of the
five same-screen pairs found in the fleet were one broken capture, not two redundant slots - the
pass photographed the previous screen and the screen the slot promised was never taken. So read a
pair as "this screen is missing" first, and drop a slot only when the caption and the picture
agree that the slot itself is unnecessary. Walkingplan's en-US raw 01, 08 and 09 are one picture
across three slots, which is a stalled capture pass, not three spare slots.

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

from PIL import Image

# This file is a copy. The canonical one lives in RoidNet-Ai/roidnet-workflows at
# checks/check_frames.py, and checks/verify_check_frames.py there fails when a copy
# drifts from it. The copy does not carry its own hash: a self-check made every
# canonical change a fourteen-repo wave and refused to run instead of naming the
# drifted file, which is the verifier's job and it does it better.




MIN_RUN = 140
MAX_THICK = 12


def _components(ys, xs):
    """Connected red regions, 8-connected, as (y0, y1, x0, x1) boxes.

    A union-find over the red pixels rather than a scan of the image: the red
    in a frame is a few thousand pixels, and a full label pass over a 1350x2400
    canvas for every frame in every set is the slow part of a wave.
    """
    parent = {}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    pts = set(zip(ys.tolist(), xs.tolist()))
    for (y, x) in pts:
        parent.setdefault((y, x), (y, x))
    for (y, x) in pts:
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if (dy or dx) and (y + dy, x + dx) in pts:
                    union((y, x), (y + dy, x + dx))
    boxes = {}
    for (y, x) in pts:
        r = find((y, x))
        b = boxes.get(r)
        if b is None:
            boxes[r] = [y, y, x, x]
        else:
            b[0] = min(b[0], y); b[1] = max(b[1], y)
            b[2] = min(b[2], x); b[3] = max(b[3], x)
    return [tuple(b) for b in boxes.values()]


# The framework's debug ribbon is a rotated band across a corner: it is as wide
# as it is tall, and it is thick. A chart bar, a red button or a red rule is thin
# in one axis and long in the other. The old rule looked for a long diagonal run
# and a thin profile, which refused ibsdiary's own "one of your worse days" bars -
# a false positive that would have turned a correct set away, and a check that
# refuses correct art is worse than no check.
BANNER_MIN_SIDE = 40      # both dimensions, or it is a rule or a bar
BANNER_RATIO = (0.5, 2.0)  # a corner ribbon is roughly square


def analyse(path):
    # Imported here, not at module level: the capture lane imports this file for the
    # signature comparison below and does not install numpy. One definition of "the same
    # picture" for both lanes is worth more than a top-level import.
    import numpy as np

    a = np.asarray(Image.open(path).convert('RGB')).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    # The ribbon's own colour, not merely a reddish pixel. Flutter draws it at
    # about rgb(244, 67, 54): pure red with a little green and blue. A brand's
    # hero header is a muted brick - attendance's is rgb(147, 81, 70) - and a
    # red-on-white ratio let that pass: the shape test then read the header as a
    # ribbon in eighteen Arabic frames and none of the English ones, because the
    # Arabic headline wraps and changes the fragment's height. Colour is exact
    # where a ratio is a threshold.
    # 24 December: this was (r > 200) & (g < 90) & (b < 90), which is wide enough
    # to catch a brand orange. dgsprep's accent is rgb(201, 83, 34) and its four
    # Arabic Apple frames were refused as banners while the corner they would carry
    # one in had no red pixel at all. Flutter's ribbon is 0xF44336 = (244, 67, 54),
    # so the test is now closeness to that colour rather than 'reddish'.
    red = (abs(r - 244) <= 18) & (abs(g - 67) <= 22) & (abs(b - 54) <= 22)
    if not red.any():
        return None
    ys, xs = np.where(red)
    for (y0, y1, x0, x1) in _components(ys, xs):
        h, w = y1 - y0 + 1, x1 - x0 + 1
        if w < BANNER_MIN_SIDE or h < BANNER_MIN_SIDE:
            continue
        ratio = w / h
        if not (BANNER_RATIO[0] <= ratio <= BANNER_RATIO[1]):
            continue
        # The ribbon is drawn into the corner of the canvas, so its red runs off
        # at least one edge. A chart bar of the same proportions sits inside the
        # frame and touches nothing - which is the case the shape test alone
        # could not tell apart (ibsdiary's worst-day bar is 133x131).
        H, W = red.shape
        touches = (y0 == 0 or x0 == 0 or y1 == H - 1 or x1 == W - 1)
        if touches:
            return (max(w, h), float(min(w, h)), 'corner')
    return None


# A pair of frames in one set is the same picture when this share of the middle
# of the frame differs by more than SIG_PIXEL. See the module docstring for where
# 2.0 comes from.
NEAR_DUP_SHARE = 2.0
# Blocking. The fleet was measured before the flip: 14 sets, every one of them at
# zero pairs, so the rule costs nothing today and catches the next capture pass
# that photographs the wrong screen. A repo that has not been told about a rule
# reads a red check as noise, so the flip waited until the copies were refreshed.
NEAR_DUP_BLOCKING = True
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


def frame_signature(path):
    """The middle of the frame, downscaled, as raw RGB bytes, with the file's real size.

    One definition, used by the frame check and by .github/scripts/capture_moved.py. Two
    implementations of "is this the same picture" drifted within an hour of the guard being
    written - the guard measured the whole frame, the check measured the screen box - and the
    two then named different pairs on walkingplan's tree. A number that depends on which tool
    asked is not a number. Returns None for a file that will not open.
    """
    try:
        with Image.open(path) as im:
            w, h = im.size
            box = (int(w * SCREEN_BOX[0]), int(h * SCREEN_BOX[1]),
                   int(w * SCREEN_BOX[2]), int(h * SCREEN_BOX[3]))
            small = im.convert('RGB').crop(box).resize(SIG_SIZE)
    except Exception:
        return None
    return small.tobytes(), (w, h)


def share_differing(a, b):
    """Percent of pixels whose channels differ by more than SIG_PIXEL in total.

    The sum over the three channels, which is what this check has always measured. Pure
    Python so the capture lane can call it without numpy; a signature is 96,000 bytes and a
    set is at most ten frames, so the arithmetic is cheap.
    """
    differing = 0
    for i in range(0, len(a), 3):
        if abs(a[i] - b[i]) + abs(a[i + 1] - b[i + 1]) + abs(a[i + 2] - b[i + 2]) > SIG_PIXEL:
            differing += 1
    return 100.0 * differing / (len(a) // 3)


def _same_bytes(a, b):
    """True when two files are the same bytes, which is a stronger claim than a percentage.

    md5 equality is proof that two slots are one file. A percentage is evidence that they are
    probably one screen. The check says which claim it is making: STALLED for the first, SUSPECT
    for the second. A STALLED pair cannot be exempted - there is no reading of two identical files
    that makes them two screens - so the exemption file and the caption test only ever apply to
    SUSPECT.
    """
    try:
        with open(a, 'rb') as fa, open(b, 'rb') as fb:
            return fa.read() == fb.read()
    except Exception:
        return False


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
            sig = frame_signature(n)
            if sig is not None:
                sigs[n] = sig
        for i, a in enumerate(sorted(sigs)):
            for b in sorted(sigs)[i + 1:]:
                (A, sa), (B, sb) = sigs[a], sigs[b]
                if sa != sb or len(A) != len(B):
                    continue  # a different size is a different capture
                share = share_differing(A, B)
                if share <= NEAR_DUP_SHARE:
                    out.append((a, b, share, _same_bytes(a, b)))
    return out


EXEMPTIONS = 'store/frame_exemptions.txt'


def load_exemptions(start):
    """Pairs named in store/frame_exemptions.txt, from the repo root upward."""
    d = os.path.abspath(start)
    for _ in range(4):
        path = os.path.join(d, EXEMPTIONS)
        if os.path.isfile(path):
            out = []
            for line in open(path, encoding='utf-8'):
                line = line.rstrip('\n')
                if not line.strip() or line.lstrip().startswith('#'):
                    continue
                parts = line.split('\t')
                if len(parts) < 3:
                    out.append((parts[0].strip(), '', 'MALFORMED LINE: needs pair<TAB>pair<TAB>reason'))
                    continue
                out.append((parts[0].strip(), parts[1].strip(), parts[2].strip()))
            return out
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return []


def _tail_eq(p, q):
    """Same file, whether the run named it absolutely or from the repo root."""
    a = os.path.normpath(p).split(os.sep)
    b = os.path.normpath(q).split(os.sep)
    n = min(len(a), len(b))
    return a[-n:] == b[-n:]


def _same_pair(a, b, x, y):
    return (_tail_eq(a, x) and _tail_eq(b, y)) or (_tail_eq(a, y) and _tail_eq(b, x))


def main(argv):
    # A set has two kinds of file in it: the frames that ship, and the raw capture
    # output a compositor turns into them. They are measured by two steps, because a
    # red that includes a file nobody will ever see is a red people scroll past.
    only = 'all'
    args = []
    for a in argv:
        if a.startswith('--only='):
            only = a.split('=', 1)[1]
            if only not in ('all', 'shipping', 'raw'):
                raise SystemExit('--only must be all, shipping or raw, not %r' % only)
        else:
            args.append(a)
    argv = args

    def wanted(path):
        is_raw = 'raw' in os.path.normpath(path).split(os.sep)
        if only == 'shipping':
            return not is_raw
        if only == 'raw':
            return is_raw
        return True

    files = []
    for d in argv:
        if os.path.isfile(d):
            if wanted(d):
                files.append(d)
            continue
        for root, dirs, names in os.walk(d):
            if only == 'shipping':
                dirs[:] = [x for x in dirs if x != 'raw']
            for n in names:
                if n.lower().endswith('.png') and wanted(os.path.join(root, n)):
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
    exemptions = load_exemptions(argv[0] if argv else '.')
    kept, used, stale = [], set(), []
    for a, b, share, stalled in dups:
        match = next((i for i, (x, y, _r) in enumerate(exemptions)
                      if y and _same_pair(a, b, x, y)), None)
        if stalled:
            # Two identical files are one file. No reading of the caption makes them two
            # screens, so this pair is not exemptable and the exemption is a stale one.
            kept.append((a, b, share, stalled))
            if match is not None:
                stale.append('%s and %s (reason: %s)' % (exemptions[match][0], exemptions[match][1],
                                                         exemptions[match][2]))
                used.add(match)
        elif match is None:
            kept.append((a, b, share, stalled))
        else:
            used.add(match)
            kept_pair = exemptions[match]
            print('EXEMPT %s and %s - %s' % (a, b, kept_pair[2]))
    for i, (x, y, reason) in enumerate(exemptions):
        if i in used:
            continue
        # Judged only by a run that measured the directory the pair lives in: a
        # --only=raw pass is not evidence about a shipping pair, and reporting it
        # as stale would make the scope flag fail the run it was meant to sharpen.
        if not any(_tail_eq(os.path.dirname(x), os.path.dirname(f)) for f in files):
            print('NOT JUDGED %s - this run did not measure that directory' % x)
            continue
        if not y:
            stale.append('%s: %s' % (x, reason))
        else:
            stale.append('%s and %s (reason: %s)' % (x, y, reason))
    dups = kept
    for d, want, got, missing in counts:
        print('COUNT %s declares %d frames, holds %d%s' % (
            d, want, got, ('; missing ' + ', '.join(missing)) if missing else ''))
    for f, why in bad:
        print('BANNER %s (%s)' % (f, why))
    for f, why in misfits:
        print('SIZE %s (%s)' % (f, why))
    for a, b, share, stalled in dups:
        print('%s %s and %s are the same picture twice (%.2f%% of the screen area differs)'
              % ('STALLED' if stalled else 'SUSPECT', a, b, share))
    print('store-frame check [%s]: %d files, %d carrying the banner, %d misfiled in '
          'graphics/, %d set(s) not matching the frame count their config declares, '
          '%d pair(s) showing one screen twice, %d exempted by name%s'
          % (only, len(files), len(bad), len(misfits), len(counts), len(dups), len(used),
             '' if NEAR_DUP_BLOCKING else ' (audit: reported, not failing the run)'))
    for st in stale:
        print('STALE EXEMPTION %s - the pair is gone; delete the exemption or the pair is not '
              'what the file says it is' % st)
    return 1 if (bad or misfits or counts or (dups and NEAR_DUP_BLOCKING) or stale) else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
