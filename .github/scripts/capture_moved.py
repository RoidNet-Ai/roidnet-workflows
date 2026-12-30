"""Refuse a capture pass that did not move between shots.

Three repos in one night shipped a set where two or three slots were the same picture: the
driver tapped, waited for something, and shot without ever checking that the screen had
changed. walkingplan's en-US raw 01, 08 and 09 are one picture across three slots, which is
not three spare slots and not three screens - it is a pass that produced nothing, wearing a
log that says it produced nine frames.

How the frames were produced decides what a repeat means, and the reader of this message needs to
know which case they are in. An emulator pass that repeats a frame failed to navigate or failed to
wait. A widget-test golden that repeats a frame is a parameter that did not change what was drawn -
it pumps the boundary it is handed, so there is no previous screen to photograph and no timing to
fail. smallbusinessdeductions' family slot is the second kind: the shot passes initialGroup 'gifts',
the widget reads and filters on it, and the frame is identical to slot 01 anyway. A re-shoot does
nothing for that one; the app or the shot's arguments are what needs fixing. Check the repo's capture
command before re-shooting.

So the frame is refused by name at the moment it is produced, before the compositor can turn
it into shipping art. The threshold is the frame check's own (checks/check_frames.py), so the
capture lane and the check lane cannot disagree about what "the same picture" means, and a
pair that is genuinely two states is named in store/frame_exemptions.txt like any other.

Usage: capture_moved.py DIR [DIR...]
Exit 0 when every consecutive pair in a directory differs, 1 when one does not.
capture_moved.py --selftest proves the cases below on synthetic frames.

One pair is not a stall however near-identical it measures: the same screen in
another language. Captures land flat in one directory with the language in the
file name (ipad_en_calc.png beside ipad_ar_calc.png), while composed frame sets
live one language to a directory, so this lane is the one that compares across
languages. The layout, cards and numbers are the same and only the words move,
and on a large iPad canvas the words are a small share of the screen area:
zakatcalculator's eight-language iPad pass measured 38 same-screen pairs at
0.44-1.98% differing, every one of them under the 2% near-duplicate threshold
and every one of them a correct capture. Refusing those refuses the set for
being translated. So a near-identical pair whose names differ only in a known
language token - same device, same screen, different language - is reported as
a locale pair and does not fail. Two limits keep the guard honest: identical
bytes still fail as STALLED whatever the names claim, because a language that
never changed is exactly the stall this guard exists for; and a near-duplicate
within one language, or across languages on different screens, still fails as
SUSPECT, because a duplicated slot shows up inside its own language's set.
"""

import os
import re
import sys

# One definition of "the same picture", owned by the frame check and imported here. Two
# implementations drifted within an hour of this guard being written - it measured the whole
# frame, the check measured the screen box - and the two then named different pairs on the same
# tree. A number that depends on which tool asked is not a number.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                os.pardir, os.pardir, 'checks'))
from check_frames import (  # noqa: E402
    NEAR_DUP_SHARE, _same_bytes, frame_signature, share_differing)

# An exemption a repo cannot write is a rule it cannot answer: a fastlane set had
# no place to name a pair that is genuinely two states, so its only option was a
# red. Every layout the frames live in gets a file, and the first one found wins.
EXEMPTIONS = ('store/frame_exemptions.txt',
              'store/screenshots/frame_exemptions.txt',
              'fastlane/frame_exemptions.txt')


def load_exemptions(start):
    d = os.path.abspath(start)
    for _ in range(5):
        path = next((os.path.join(d, e) for e in EXEMPTIONS
                     if os.path.isfile(os.path.join(d, e))), os.path.join(d, EXEMPTIONS[0]))
        if os.path.isfile(path):
            out = []
            for line in open(path, encoding='utf-8'):
                line = line.rstrip('\n')
                if not line.strip() or line.lstrip().startswith('#'):
                    continue
                parts = line.split('\t')
                if len(parts) >= 3:
                    out.append((os.path.basename(parts[0]), os.path.basename(parts[1])))
            return out
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return []


# Languages this fleet ships or plausibly will, as the token a capture file name
# carries. Deliberately not every ISO code: a token that is also an ordinary
# English word in a screen name ('in', 'am', 'as', 'or', 'so') would let a real
# duplicate hide behind a language it never claimed. An unknown token parses as
# no language at all, and the pair is judged as before - the conservative side.
LANGUAGES = frozenset(
    'af ar az bg bn cs da de el en es fa fi fil fr gu he hi hr hu id it ja ka kk '
    'kn ko ky ml mn mr ms nb nl pa pl ps pt ro ru sk sr sv sw ta te tg th tr '
    'uk ur uz vi zh'.split())
# What may stand in front of the language token: ipad_en_calc, phone_ar_home.
DEVICE_PREFIXES = frozenset(
    'android ios ipad iphone phone raw tablet'.split())
# Script subtags that ride with the language: zh-Hans, sr-Latn, uz-Cyrl.
SCRIPTS = frozenset('arab cyrl hans hant latn'.split())


def _language_and_screen(name):
    """(language, screen tokens) a capture file name declares, or None.

    The language token sits first (en_calc), after a device prefix
    (ipad_en_calc), or last (calc_en, welcome_ar), optionally with a region or
    script beside it (en-US_01, 01_ar-SA, zh-Hans_home). Everything else in the
    name is the screen's identity, so two names are the same screen in another
    language exactly when their screen tokens match and their languages do not.
    Position decides an ambiguous token: en_id is the English shot of a screen
    called id, calc_id is the Indonesian shot of calc.
    """
    stem = os.path.splitext(os.path.basename(name))[0]
    tokens = [t for t in re.split(r'[_-]+', stem) if t]
    if len(tokens) < 2:
        return None
    positions = [0, len(tokens) - 1]
    if tokens[0].lower() in DEVICE_PREFIXES and len(tokens) > 2:
        positions.insert(1, 1)
    # calc_en_US: the language is second to last and the region last.
    if len(tokens) > 2 and len(tokens[-1]) == 2:
        positions.append(len(tokens) - 2)
    for pos in positions:
        lang = tokens[pos].lower()
        if lang not in LANGUAGES:
            continue
        consumed = {pos}
        # A region or script after the language is part of the locale, not of
        # the screen - but only when a screen token survives removing it, so
        # en_id keeps id as its screen, and only when the region is written as
        # a region (en-US, ar-SA, the fleet's locale spelling). A lowercase
        # two-letter token after the language is a screen token until proven
        # otherwise: reading en_id_home as English-Indonesia would let it pass
        # against en_home, two different screens in one language.
        nxt = pos + 1
        if nxt < len(tokens) and len(tokens) - len(consumed) > 1:
            tok = tokens[nxt]
            if tok.lower() in SCRIPTS or (len(tok) == 2 and tok.isupper()):
                consumed.add(nxt)
                lang = '%s-%s' % (lang, tok.lower())
        screen = tuple(t.lower() for i, t in enumerate(tokens)
                       if i not in consumed)
        if screen:
            return lang, screen
    return None


def same_screen_other_language(a, b):
    """True when two capture names declare one screen in two languages."""
    pa, pb = _language_and_screen(a), _language_and_screen(b)
    return bool(pa and pb and pa[0] != pb[0] and pa[1] == pb[1])


def main(argv):
    if '--selftest' in argv:
        return selftest()
    dirs = [a for a in argv if not a.startswith('-')]
    if not dirs:
        sys.exit('usage: capture_moved.py DIR [DIR...]')
    failures = 0
    locales = 0
    for d in dirs:
        if not os.path.isdir(d):
            continue
        exempt = load_exemptions(d)
        # One directory at a time. The same slot rendered at two sizes is one screen, not a
        # stall, and comparing across directories named sixteen pairs on walkingplan where
        # eight were ar-SA/designed-1179x2556/02 against ar-SA/designed/02. check_frames has
        # always grouped by directory for the same reason; this now matches it.
        by_dir = {}
        for r, _ds, ns in os.walk(d):
            for n in ns:
                if n.lower().endswith('.png'):
                    by_dir.setdefault(r, []).append(os.path.join(r, n))
        files = sorted(f for group in by_dir.values() for f in group)
        if len(files) < 2:
            print('%s: %d frame(s), nothing to compare' % (d, len(files)))
            continue
        # Every shot against every earlier shot, not just the one before it. Measured on
        # walkingplan's raw pass: slot 10 re-photographed slot 03's screen after the pass had
        # already moved on, so comparing only the previous shot caught 1 of the 6 duplicates
        # the frame check finds. Ten shots is at most 45 comparisons, and a stall is worth
        # more than the arithmetic.
        for dirname in sorted(by_dir):
            seen = []
            for f in sorted(by_dir[dirname]):
                try:
                    sig = frame_signature(f)
                except Exception as exc:
                    print('UNREADABLE %s: %s' % (f, exc))
                    failures += 1
                    continue
                if sig is None:
                    print('UNREADABLE %s: it will not open' % f)
                    failures += 1
                    continue
                sig, size = sig
                for prev_name, prev_sig, prev_size in seen:
                    if size != prev_size:
                        continue  # a different size is a different capture
                    share = share_differing(prev_sig, sig)
                    if share > NEAR_DUP_SHARE:
                        continue
                    pair = (os.path.basename(prev_name), os.path.basename(f))
                    stalled = _same_bytes(prev_name, f)
                    if stalled:
                        # Two identical files are one file. A STALLED pair cannot be exempted:
                        # no reading of a caption makes one file into two screens.
                        failures += 1
                        print('STALLED %s and %s are the same bytes (%.2f%% of the screen area '
                              'differs) - one file written twice, so the screen the later slot '
                              'owes was never photographed' % (prev_name, f, share))
                        continue
                    if same_screen_other_language(prev_name, f):
                        # Same screen, another language: the words moved and
                        # nothing else was owed. Printed, never silent, so the
                        # log still names every pair the threshold caught.
                        locales += 1
                        print('LOCALE %s and %s are the same screen in another '
                              'language (%.2f%% of the screen area differs) - '
                              'not a stalled capture' % (prev_name, f, share))
                    elif pair in exempt or pair[::-1] in exempt:
                        print('EXEMPT %s and %s - SUSPECT, and the pair is named in %s'
                            % (prev_name, f, ', '.join(EXEMPTIONS)))
                    else:
                        failures += 1
                        print('SUSPECT %s and %s are near-identical (%.2f%% of the screen area '
                            'differs) - the capture may not have moved between these two '
                            'shots: either the screen the later one owes was never photographed, '
                            'or it is the same screen with different content, which is what the '
                            'caption test settles' % (prev_name, f, share))
                seen.append((f, sig, size))
        print('%s: %d frame(s) compared, %d same-screen locale pair(s) '
              'reported, not refused' % (d, len(files), locales))
    if failures:
        print('::error::the capture did not move between %d pair(s) of shots; re-shoot rather '
              'than dropping the slot, and name a pair that is genuinely two states in %s'
              % (failures, ', '.join(EXEMPTIONS)))
        return 1
    return 0


def _shot(path, variant):
    """One synthetic screen: same layout, a word-block that moves by variant.

    variant 0 and 1 are two languages of one screen - near-identical, under
    the threshold, different bytes. variant 2 is another screen entirely.
    """
    from PIL import Image, ImageDraw
    im = Image.new('RGB', (400, 800), (245, 247, 250))
    dr = ImageDraw.Draw(im)
    dr.rectangle([0, 0, 400, 120], fill=(20, 90, 70))
    for i in range(4):
        y = 200 + i * 130
        dr.rectangle([30, y, 370, y + 100], fill=(255, 255, 255),
                     outline=(210, 215, 220))
        dr.rectangle([50, y + 20, 50 + 120 + variant * 6, y + 38],
                      fill=(40, 40, 40))
        dr.rectangle([50, y + 55, 230, y + 68], fill=(120, 120, 120))
    if variant == 2:
        dr.rectangle([0, 150, 400, 800], fill=(30, 40, 90))
    im.save(path)


def selftest():
    """Prove the locale rule and its limits on synthetic frames.

    The cases that matter: same screen in another language passes however
    near-identical; the same pair in identical bytes still fails, because the
    language never changed; a near-duplicate inside one language still fails;
    different screens across languages still fail; an unknown language token
    buys nothing.
    """
    import contextlib
    import io
    import shutil
    import tempfile

    parser_cases = [
        ('ipad_en_calc.png', 'ipad_ar_calc.png', True),
        ('en_01.png', 'ar_01.png', True),
        ('welcome_en.png', 'welcome_ar.png', True),
        ('en-US_01.png', 'ar-SA_01.png', True),
        ('01_en-US.png', '01_ar-SA.png', True),
        ('zh-Hans_home.png', 'zh-Hant_home.png', True),
        ('en_id.png', 'ar_id.png', True),
        ('en_id_home.png', 'en_home.png', False),
        ('ipad_en_id_home.png', 'ipad_ar_id_home.png', True),
        ('ipad_en_calc.png', 'ipad_en_fitr.png', False),
        ('ipad_en_calc.png', 'phone_ar_calc.png', False),
        ('en_01.png', 'ar_02.png', False),
        ('xx_calc.png', 'en_calc.png', False),
        ('calc.png', 'fitr.png', False),
    ]
    # (label, {filename: variant}, want exit, want substring)
    frame_cases = [
        ('same screen, other language passes',
         {'ipad_en_calc.png': 0, 'ipad_ar_calc.png': 1}, 0, 'LOCALE'),
        ('suffix language passes',
         {'welcome_en.png': 0, 'welcome_ar.png': 1}, 0, 'LOCALE'),
        ('identical bytes across languages still stall',
         {'ipad_en_calc.png': 0, 'ipad_ar_calc.png': 0}, 1, 'STALLED'),
        ('near-duplicate in one language still fails',
         {'ipad_en_calc.png': 0, 'ipad_en_fitr.png': 1}, 1, 'SUSPECT'),
        ('different screens across languages still fail',
         {'en_01.png': 0, 'ar_02.png': 1}, 1, 'SUSPECT'),
        ('unknown language token buys nothing',
         {'xx_calc.png': 0, 'en_calc.png': 1}, 1, 'SUSPECT'),
        ('a different screen in one language passes',
         {'ipad_en_calc.png': 0, 'ipad_en_fitr.png': 2}, 0, 'compared'),
        ('eight languages of one screen pass together',
         {'ipad_%s_calc.png' % lang: i for i, lang in
          enumerate('en ar tr ur id fr ms bn'.split())}, 0, 'LOCALE'),
    ]
    bad = 0
    for a, b, want in parser_cases:
        got = same_screen_other_language(a, b)
        mark = 'ok  ' if got == want else 'FAIL'
        bad += got != want
        print('%s name %s vs %s: want %s, got %s' % (mark, a, b, want, got))
    for label, files, want_exit, want_text in frame_cases:
        d = tempfile.mkdtemp(prefix='capture_moved_selftest_')
        try:
            for name, variant in files.items():
                _shot(os.path.join(d, name), variant)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                got_exit = main([d])
            out = buf.getvalue()
        finally:
            shutil.rmtree(d, ignore_errors=True)
        ok = got_exit == want_exit and want_text in out
        bad += not ok
        print('%s %s: want exit %d with %s, got exit %d'
              % ('ok  ' if ok else 'FAIL', label, want_exit, want_text,
                 got_exit))
        if not ok:
            print(out)
    print('FAILED' if bad else 'all cases behave')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
