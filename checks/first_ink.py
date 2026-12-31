#!/usr/bin/env python3
"""Fail when one language's frame starts materially higher than another's.

A capture aligned at the top edge clips Arabic and leaves English clean: the text
box's top sits on the viewport's top edge, Arabic's ascenders and hamza rise above
that box, English's cap height does not. The frame then looks perfect in English
and is missing the top of its own heading in Arabic - a defect that only ever
appears in one language, and never in a single-language look.

The check compares the languages of one screen against each other rather than
against a threshold, because there is no magic number: what matters is that
Arabic's first ink is not nearer the top edge than English's. Measured on the
giftplanner captures, a clean pair reads 68 and 69 rows out of 2900; a clipped one
reads something like 4 and 69.

    python3 first_ink.py store/captures [store/captures_play ...]
    python3 first_ink.py --selftest

Exit 1 when a screen's languages disagree by more than --tolerance rows.
"""
import os
import re
import sys

LANGS = {'en', 'ar', 'id', 'fr', 'de', 'es', 'tr', 'ur', 'hi', 'zh', 'ru', 'pt',
         'it', 'nl', 'ja', 'ko', 'fa', 'bn', 'ms', 'th', 'vi', 'pl', 'uk', 'ro',
         'el', 'he', 'sv', 'da', 'fi', 'no', 'cs', 'hu', 'bg', 'hr', 'sk', 'sr',
         'sl', 'lt', 'lv', 'et', 'ca', 'gl', 'eu', 'af', 'sw', 'am', 'az', 'kk',
         'uz', 'ky', 'tg', 'mn', 'ne', 'si', 'ta', 'te', 'ml', 'kn', 'gu', 'pa',
         'mr', 'or', 'as'}
DEVICE = {'ipad', 'iphone', 'tablet', 'phone', 'android', 'ios'}
SCRIPTS = {'arab', 'cyrl', 'hans', 'hant', 'latn'}


def language_and_screen(name):
    """(language, screen) a capture name declares, or None - the same rule the
    capture guard uses, so a pair the guard calls a locale pair is a pair here."""
    stem = os.path.splitext(os.path.basename(name))[0]
    tokens = [t for t in re.split(r'[_-]+', stem) if t]
    if len(tokens) < 2:
        return None
    positions = [0, len(tokens) - 1]
    if tokens[0].lower() in DEVICE and len(tokens) > 2:
        positions.insert(1, 1)
    if len(tokens) > 2 and len(tokens[-1]) == 2:
        positions.append(len(tokens) - 2)
    for pos in positions:
        lang = tokens[pos].lower()
        if lang not in LANGS:
            continue
        consumed = {pos}
        nxt = pos + 1
        if nxt < len(tokens) and len(tokens) - len(consumed) > 1:
            tok = tokens[nxt]
            if tok.lower() in SCRIPTS or (len(tok) == 2 and tok.isupper()):
                consumed.add(nxt)
        screen = tuple(t.lower() for i, t in enumerate(tokens) if i not in consumed)
        if screen:
            return lang, screen
    return None


def first_ink_row(path, tol=18):
    """The first row that carries anything but the frame's own background."""
    from PIL import Image
    import numpy as np
    a = np.array(Image.open(path).convert('RGB')).astype(int)
    background = a[2, 2]
    ink = (np.abs(a - background).max(axis=2) > tol)
    rows = np.where(ink.any(axis=1))[0]
    return int(rows[0]) if rows.size else a.shape[0]


def check(dirs, tolerance=24):
    problems = []
    for d in dirs:
        by_screen = {}
        for name in sorted(os.listdir(d)):
            if not name.lower().endswith('.png'):
                continue
            parsed = language_and_screen(name)
            if not parsed:
                continue
            lang, screen = parsed
            by_screen.setdefault(screen, {})[lang] = os.path.join(d, name)
        for screen, langs in sorted(by_screen.items()):
            if len(langs) < 2:
                continue
            rows = {lang: first_ink_row(p) for lang, p in langs.items()}
            low = min(rows.values())
            high = max(rows.values())
            if high - low > tolerance:
                nearer = [l for l, r in rows.items() if r == low]
                problems.append(
                    '%s/%s: %s starts at row %d, %s at row %d - %d rows apart. '
                    'A frame whose top is nearer the edge in one language than '
                    'another is usually clipped there: Arabic rises above the '
                    'text box and English does not.'
                    % (d, '_'.join(screen), '/'.join(sorted(nearer)), low,
                       '/'.join(sorted(set(rows) - set(nearer))), high, high - low))
    return problems


def _shot(path, top_ink_row, width=400, height=800):
    from PIL import Image, ImageDraw
    im = Image.new('RGB', (width, height), (250, 248, 245))
    dr = ImageDraw.Draw(im)
    dr.rectangle([40, top_ink_row, 360, top_ink_row + 40], fill=(30, 30, 30))
    im.save(path)


def selftest():
    import tempfile
    tmp = tempfile.mkdtemp(prefix='first_ink_')
    ok = True

    def case(label, files, want_problems):
        nonlocal ok
        d = tempfile.mkdtemp(dir=tmp)
        for name, row in files.items():
            _shot(os.path.join(d, name), row)
        got = check([d])
        passed = len(got) == want_problems
        ok = ok and passed
        print('%-4s %s: %d problem(s), wanted %d'
              % ('ok' if passed else 'FAIL', label, len(got), want_problems))
        for g in got:
            print('     ' + g)

    case('a clean pair', {'page_en.png': 68, 'page_ar.png': 69}, 0)
    case('clipped Arabic', {'page_en.png': 69, 'page_ar.png': 4}, 1)
    case('clipped English', {'page_en.png': 3, 'page_ar.png': 70}, 1)
    case('two screens, one language each', {'one_en.png': 68, 'two_ar.png': 4}, 0)
    case('nameless English is not a pair', {'page.png': 4, 'page_ar.png': 70}, 0)
    print('selftest %s' % ('passed' if ok else 'failed'))
    return 0 if ok else 1


def main(argv):
    if '--selftest' in argv:
        return selftest()
    tolerance = 24
    if '--tolerance' in argv:
        i = argv.index('--tolerance')
        tolerance = int(argv[i + 1])
        del argv[i:i + 2]
    dirs = [a for a in argv if not a.startswith('-')]
    if not dirs:
        print(__doc__.strip())
        return 2
    problems = check(dirs, tolerance)
    for p in problems:
        print(p)
    print('%d problem(s) across %d director(ies)' % (len(problems), len(dirs)))
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
