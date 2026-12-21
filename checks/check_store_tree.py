#!/usr/bin/env python3
"""Check a repo's store tree against the folder schema, by pixel dimensions.

The tree has no schema today, and every way it goes wrong still uploads:

  store/screenshots/graphics/en/search.png at 1290x2796   -> a phone frame
                                                            becomes the feature
                                                            graphic
  store/screenshots/app-store/en/feature.png at 1024x500  -> a feature graphic
                                                            becomes a screenshot
  store/screenshots/google-play/ar with one frame         -> Play refuses the
                                                            listing (min 2)
  a second fastlane tree inside store/                    -> someone edits the
                                                            copy that is not live

So the rule is per folder, and it is checked against the pixels rather than the
folder's name:

  store/screenshots/google-play/<locale>/    1080x1920 only, 2 to 8 frames
  fastlane/metadata/android/<locale>/images/phoneScreenshots/
                                             same rule
  store/screenshots/app-store/<locale>/      1290x2796 or 1320x2868, 3 to 10
  fastlane/screenshots/<locale>/             same rule
  store/screenshots/graphics/<locale>/       exactly the 1024x500 feature
                                             graphic
  store/captures/, test/screenshots/, test/goldens/
                                             any size, never uploaded
  store/fastlane/...                         a second copy of the live tree

A repo that carries store art at all must carry both a Play folder and an App
Store folder with at least one frame in each: an app whose only set lives in
test/screenshots is an app with no Play set, and that is a finding rather than
a pass.

Usage:
    python3 check_store_tree.py <repo-dir> [<repo-dir> ...]
    python3 check_store_tree.py --self-test

Exit status: 0 when nothing is reported, 1 when anything is, 2 on a self-test
failure. Read-only: it opens files, reads 24 bytes of each image and nothing
else.
"""
import os
import re
import struct
import sys
import tempfile

APPLE_67 = {(1290, 2796), (1320, 2868)}
APPLE_61 = {(1170, 2532), (1179, 2556)}
APPLE_IPAD = {(2048, 2732), (2064, 2752), (2732, 2048), (2752, 2064)}
FEATURE = (1024, 500)
PLAY = (1080, 1920)
PLAY_MIN, PLAY_MAX = 2, 8
APPLE_MIN, APPLE_MAX = 3, 10
IMAGE = ('.png', '.jpg', '.jpeg')
# A store folder holds numbered frames and nothing else. Size alone cannot tell a
# search-ads asset from a screenshot - both are 1290x2796 - so the name is the
# only thing that separates them, and three apps hid a search.png in app-store/
# behind exactly that gap.
FRAME_NAME = re.compile(r'^\d{2,3}\.(png|jpe?g)$', re.I)
SKIP = ('/icon', 'mipmap', 'assets.xcassets', '/appicon')
PRUNE = {'.git', 'build', '.dart_tool', 'node_modules', '.gradle', 'Pods', '.symlinks'}


def size_of(path):
    """(width, height) from the header, or None when it is not a readable image."""
    try:
        with open(path, 'rb') as fh:
            head = fh.read(2)
            if head == b'\xff\xd8':
                # JPEG: walk the segments to the frame header that carries the size.
                fh.seek(2)
                while True:
                    marker = fh.read(2)
                    if len(marker) < 2 or marker[0] != 0xFF:
                        return None
                    if marker[1] in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                        fh.read(3)
                        h, w = struct.unpack('>HH', fh.read(4))
                        return (w, h)
                    fh.seek(struct.unpack('>H', fh.read(2))[0] - 2, 1)
            fh.seek(0)
            head = fh.read(24)
    except (OSError, struct.error):
        return None
    if head[:8] != b'\x89PNG\r\n\x1a\n':
        return None
    return struct.unpack('>II', head[16:24])


def images(root):
    out = {}
    for dirpath, dirnames, files in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in PRUNE]
        for name in sorted(files):
            if not name.lower().endswith(IMAGE):
                continue
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root).replace(os.sep, '/')
            if any(s in '/' + rel.lower() for s in SKIP):
                continue
            out[rel] = size_of(path)
    return out


def kind_of(folder):
    low = '/' + folder.lower() + '/'
    if '/raw/' in low or '/captures/' in low:
        return 'raw'
    if '/old/' in low or '_old/' in low or '/archive/' in low:
        return 'archive'
    if '/graphics/' in low:
        return 'graphics'
    if '/search-ads/' in low:
        return 'search'
    if '/google-play/' in low or ('/metadata/android/' in low and '/phonescreenshots' in low):
        return 'play'
    if '/app-store/' in low or '/frames/apple/' in low or ('/fastlane/screenshots/' in low and '/designed' not in low):
        return 'apple'
    return 'other'


def play_root(folder):
    """The tree a Play folder belongs to, so two trees can be told apart."""
    low = folder.lower()
    for marker in ('/metadata/android/', '/screenshots/google-play/'):
        i = low.find(marker)
        if i >= 0:
            return folder[:i + len(marker) - 1]
    return folder


def check(root):
    """Return (problems, notes). problems are defects, notes are facts worth reporting."""
    problems, notes = [], []
    found = images(root)
    if not found:
        notes.append('no store tree: no image files in the repo at all')
        return problems, notes

    folders = {}
    for rel, wh in found.items():
        folders.setdefault(rel.rsplit('/', 1)[0], []).append((rel, wh))

    has_play = has_apple = False
    play_roots = set()
    for folder, items in sorted(folders.items()):
        kind = kind_of(folder)
        if kind == 'raw':
            notes.append(f'{folder}: {len(items)} raw capture(s), never uploaded')
            continue
        if kind == 'archive':
            notes.append(f'{folder}: archived copy of a store tree, never uploaded')
            continue
        if kind == 'play':
            has_play = True
            play_roots.add(play_root(folder))
            for rel, wh in items:
                why = []
                if not FRAME_NAME.match(rel.rsplit('/', 1)[-1]):
                    why.append('not a numbered frame; a Play folder holds 01.png, 02.png and nothing else')
                if wh is None:
                    why.append('not a readable PNG')
                elif wh in APPLE_67 or wh in APPLE_61:
                    why.append(f'{wh[0]}x{wh[1]} is an Apple canvas in a Play folder')
                elif wh != PLAY:
                    why.append(f'{wh[0]}x{wh[1]} is not {PLAY[0]}x{PLAY[1]}')
                if why:
                    problems.append(f'{rel}: ' + '; '.join(why))
            if len(items) < PLAY_MIN:
                problems.append(f'{folder}: {len(items)} frame(s); Play needs at least {PLAY_MIN}')
            if len(items) > PLAY_MAX:
                problems.append(f'{folder}: {len(items)} frames; Play takes at most {PLAY_MAX}')
        elif kind == 'apple':
            has_apple = True
            ipad = 'ipad' in folder.lower()
            allowed = APPLE_IPAD if ipad else APPLE_67
            for rel, wh in items:
                why = []
                if not FRAME_NAME.match(rel.rsplit('/', 1)[-1]):
                    why.append('not a numbered frame; an App Store folder holds 01.png, 02.png and nothing else')
                if wh not in allowed:
                    shown = f'{wh[0]}x{wh[1]}' if wh else 'unreadable'
                    want = 'an iPad canvas' if ipad else 'a 6.7" canvas'
                    why.append(f'{shown} is not {want} {sorted(allowed)}')
                if why:
                    problems.append(f'{rel}: ' + '; '.join(why))
            if len(items) < APPLE_MIN:
                problems.append(f'{folder}: {len(items)} frame(s); the App Store set needs at least {APPLE_MIN}')
            if len(items) > APPLE_MAX:
                problems.append(f'{folder}: {len(items)} frames; the App Store takes at most {APPLE_MAX}')
        elif kind == 'graphics':
            for rel, wh in items:
                why = []
                if rel.rsplit('/', 1)[-1] != 'feature.png':
                    why.append('a graphics folder holds feature.png and nothing else')
                if wh != FEATURE:
                    shown = f'{wh[0]}x{wh[1]}' if wh else 'unreadable'
                    why.append(f'{shown} in a graphics folder; expected {FEATURE[0]}x{FEATURE[1]}')
                if why:
                    problems.append(f'{rel}: ' + '; '.join(why))
        elif kind == 'search':
            for rel, wh in items:
                why = []
                if rel.rsplit('/', 1)[-1] != 'search.png':
                    why.append('a search-ads folder holds search.png and nothing else')
                if wh not in APPLE_67 and wh not in APPLE_61:
                    shown = f'{wh[0]}x{wh[1]}' if wh else 'unreadable'
                    why.append(f'{shown} is not a phone canvas for a search ad')
                if why:
                    problems.append(f'{rel}: ' + '; '.join(why))
        if folder.startswith('store/fastlane') or '/store/fastlane' in folder:
            problems.append(f'{folder}: a second copy of the fastlane tree inside store/')

    if len(play_roots) > 1:
        problems.append('two Play screenshot trees: ' + ' and '.join(sorted(play_roots))
                        + '; the stale one must be deleted, not left for someone to edit')
    if not has_play:
        problems.append('no google-play folder: a repo with store art must carry a Play set')
    if not has_apple:
        problems.append('no app-store folder: a repo with store art must carry an App Store set')
    return problems, notes


# --------------------------------------------------------------------------
# Self-test. A check that cannot fail is the defect this file exists to catch,
# so the fixture below contains one tree per rule and asserts each is reported,
# plus a clean tree that must report nothing.
# --------------------------------------------------------------------------
def _png(path, w, h):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as fh:
        fh.write(b'\x89PNG\r\n\x1a\n')
        fh.write(struct.pack('>I', 13) + b'IHDR' + struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
        fh.write(b'\x00\x00\x00\x00')


def _fixture(base):
    # clean: both stores, right sizes, right counts
    for loc in ('ar', 'en'):
        for i in range(1, 4):
            _png(f'{base}/clean/store/screenshots/google-play/{loc}/0{i}.png', 1080, 1920)
            _png(f'{base}/clean/store/screenshots/app-store/{loc}/0{i}.png', 1290, 2796)
        _png(f'{base}/clean/store/screenshots/graphics/{loc}/feature.png', 1024, 500)
        _png(f'{base}/clean/store/screenshots/search-ads/{loc}/search.png', 1290, 2796)

    # a 1290x2796 search asset sitting in the App Store folder: every dimension
    # check passes and it would upload as one more screenshot
    for i in range(1, 4):
        _png(f'{base}/search_in_apple/store/screenshots/app-store/en/0{i}.png', 1290, 2796)
        _png(f'{base}/search_in_apple/store/screenshots/google-play/en/0{i}.png', 1080, 1920)
    _png(f'{base}/search_in_apple/store/screenshots/app-store/en/search.png', 1290, 2796)
    _png(f'{base}/search_in_apple/store/screenshots/graphics/en/feature.png', 1024, 500)

    # a 1024x500 file named search.png in graphics: right size, wrong name
    for i in range(1, 4):
        _png(f'{base}/wrong_name_in_graphics/store/screenshots/google-play/en/0{i}.png', 1080, 1920)
        _png(f'{base}/wrong_name_in_graphics/store/screenshots/app-store/en/0{i}.png', 1290, 2796)
    _png(f'{base}/wrong_name_in_graphics/store/screenshots/graphics/en/search.png', 1024, 500)

    # an Apple canvas in a Play folder
    _png(f'{base}/apple_in_play/store/screenshots/google-play/en/01.png', 1170, 2532)
    _png(f'{base}/apple_in_play/store/screenshots/google-play/en/02.png', 1080, 1920)
    _png(f'{base}/apple_in_play/store/screenshots/app-store/en/01.png', 1290, 2796)
    _png(f'{base}/apple_in_play/store/screenshots/app-store/en/02.png', 1290, 2796)
    _png(f'{base}/apple_in_play/store/screenshots/app-store/en/03.png', 1290, 2796)

    # a phone frame in a graphics folder
    _png(f'{base}/frame_in_graphics/store/screenshots/google-play/en/01.png', 1080, 1920)
    _png(f'{base}/frame_in_graphics/store/screenshots/google-play/en/02.png', 1080, 1920)
    _png(f'{base}/frame_in_graphics/store/screenshots/app-store/en/01.png', 1290, 2796)
    _png(f'{base}/frame_in_graphics/store/screenshots/app-store/en/02.png', 1290, 2796)
    _png(f'{base}/frame_in_graphics/store/screenshots/app-store/en/03.png', 1290, 2796)
    _png(f'{base}/frame_in_graphics/store/screenshots/graphics/en/search.png', 1290, 2796)
    _png(f'{base}/frame_in_graphics/store/screenshots/graphics/en/feature.png', 1024, 500)

    # a feature graphic in an App Store folder
    _png(f'{base}/feature_in_apple/store/screenshots/google-play/en/01.png', 1080, 1920)
    _png(f'{base}/feature_in_apple/store/screenshots/google-play/en/02.png', 1080, 1920)
    _png(f'{base}/feature_in_apple/store/screenshots/app-store/en/01.png', 1290, 2796)
    _png(f'{base}/feature_in_apple/store/screenshots/app-store/en/02.png', 1290, 2796)
    _png(f'{base}/feature_in_apple/store/screenshots/app-store/en/feature.png', 1024, 500)

    # a single Play frame
    _png(f'{base}/one_play_frame/store/screenshots/google-play/en/01.png', 1080, 1920)
    for i in range(1, 4):
        _png(f'{base}/one_play_frame/store/screenshots/app-store/en/0{i}.png', 1290, 2796)

    # no Play folder at all: the set lives in test/screenshots
    _png(f'{base}/no_play/store/screenshots/app-store/en/01.png', 1290, 2796)
    _png(f'{base}/no_play/store/screenshots/app-store/en/02.png', 1290, 2796)
    _png(f'{base}/no_play/store/screenshots/app-store/en/03.png', 1290, 2796)
    _png(f'{base}/no_play/test/screenshots/en/01.png', 1170, 2532)

    # two Play trees: one live, one stale, nothing saying which
    _png(f'{base}/two_play_trees/fastlane/metadata/android/en/images/phoneScreenshots/01.png', 1080, 1920)
    _png(f'{base}/two_play_trees/fastlane/metadata/android/en/images/phoneScreenshots/02.png', 1080, 1920)
    _png(f'{base}/two_play_trees/store/screenshots/google-play/en/01.png', 1080, 1920)
    _png(f'{base}/two_play_trees/store/screenshots/google-play/en/02.png', 1080, 1920)
    for i in range(1, 4):
        _png(f'{base}/two_play_trees/store/screenshots/app-store/en/0{i}.png', 1290, 2796)

    # a second copy of the fastlane tree inside store/
    _png(f'{base}/second_copy/store/screenshots/google-play/en/01.png', 1080, 1920)
    _png(f'{base}/second_copy/store/screenshots/google-play/en/02.png', 1080, 1920)
    _png(f'{base}/second_copy/store/screenshots/app-store/en/01.png', 1290, 2796)
    _png(f'{base}/second_copy/store/screenshots/app-store/en/02.png', 1290, 2796)
    _png(f'{base}/second_copy/store/screenshots/app-store/en/03.png', 1290, 2796)
    _png(f'{base}/second_copy/store/fastlane/metadata/android/en/images/phoneScreenshots/01.png', 1080, 1920)
    _png(f'{base}/second_copy/store/fastlane/metadata/android/en/images/phoneScreenshots/02.png', 1080, 1920)


CASES = [
    ('clean', 0, []),
    ('search_in_apple', 1, ['not a numbered frame']),
    ('wrong_name_in_graphics', 1, ['holds feature.png and nothing else']),
    ('apple_in_play', 1, ['Apple canvas in a Play folder']),
    ('frame_in_graphics', 1, ['in a graphics folder']),
    ('feature_in_apple', 1, ['is not a 6.7" canvas']),
    ('one_play_frame', 1, ['Play needs at least 2']),
    ('no_play', 1, ['no google-play folder']),
    ('second_copy', 2, ['second copy of the fastlane tree', 'two Play screenshot trees']),
    ('two_play_trees', 1, ['two Play screenshot trees']),
]


def self_test():
    ok = True
    with tempfile.TemporaryDirectory() as base:
        _fixture(base)
        for name, want, needles in CASES:
            problems, notes = check(os.path.join(base, name))
            got = len(problems)
            status = 'ok' if got == want else 'FAIL'
            if got != want:
                ok = False
            print(f'self-test {name}: expected {want} problem(s), got {got} [{status}]')
            for p in problems:
                print(f'    {p}')
            for needle in needles:
                if not any(needle in p for p in problems):
                    print(f'    MISSING: no problem mentions "{needle}"')
                    ok = False
        # a repo with no images at all is a note, not a defect
        empty = os.path.join(base, 'empty')
        os.makedirs(empty)
        problems, notes = check(empty)
        if problems or not notes:
            print('self-test empty: expected no problems and one note')
            ok = False
        else:
            print(f'self-test empty: no problems, note: {notes[0]}')
    print('self-test PASSED' if ok else 'self-test FAILED')
    return 0 if ok else 2


def main(argv):
    if '--self-test' in argv:
        return self_test()
    if not argv:
        print(__doc__)
        return 2
    total = 0
    for root in argv:
        problems, notes = check(root)
        total += len(problems)
        print(f'== {root}: {len(problems)} problem(s)')
        for p in problems:
            print(f'   {p}')
        for n in notes:
            print(f'   note: {n}')
    return 0 if total == 0 else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
