"""The four checks a sheet has to pass before it is allowed to be shipped.

They exist because each one caught a real defect: a sheet wearing another app's
palette, a frame showing a screen the app no longer draws, a pro frame showing a
dead checkout, and a price nobody could trace back to the store.
"""
from __future__ import annotations

import json
import os
import re

PLAY_FRAMES = 8
APPLE_FRAMES = 10

# A price the buyer will hold the app to. If a frame shows one, it has to say
# where it came from.
# A price is a currency marker, or an amount with exactly two decimals. A
# thousands-separated count such as "94,800 receipts" is not a price, and the
# lookahead is what tells the two apart.
_PRICE = re.compile(r'(\$|£|€|SAR|AED|USD|ريال|درهم)\s?\d|(\d+[.,]\d{2})(?!\d)')


class GateError(SystemExit):
    pass


def store_limits(frames):
    """Play takes eight, Apple ten. The renderer enforces it, not a memory."""
    if len(frames) > APPLE_FRAMES:
        raise GateError(
            f'{len(frames)} frames: Apple takes {APPLE_FRAMES} per size. Cut '
            f'{len(frames) - APPLE_FRAMES} by the rule that a frame whose message '
            f'another frame already makes is the one that goes.')
    if len(frames) < PLAY_FRAMES:
        raise GateError(
            f'{len(frames)} frames: Play needs {PLAY_FRAMES}. Add '
            f'{PLAY_FRAMES - len(frames)}.')


def captures_are_showable(app_root: str, captures):
    """A screenshot of an error, an empty list or a spinner is worse than none.

    store/captures.json declares what state each capture is in; a capture that is
    not declared is treated as unshowable, so the default is to refuse rather than
    to trust whoever took it.
    """
    path = os.path.join(app_root, 'store', 'captures.json')
    if not os.path.exists(path):
        raise GateError(
            f'missing {path}: declare each capture\'s state (ok, error, empty, '
            f'loading) so a frame cannot ship a screen that shows a failure.')
    declared = json.load(open(path, encoding='utf-8'))
    bad = []
    for name in captures:
        state = declared.get(name)
        if state != 'ok':
            bad.append(f'{name}: {state or "undeclared"}')
    if bad:
        raise GateError(
            'these captures are not shippable: ' + ', '.join(bad) +
            '. An error, empty or loading screen in a store frame reads as a '
            'broken app; fix the capture, do not ship it.')


def prices_are_traceable(app_root: str, frames):
    """A frame that shows a price must be able to say where the price came from."""
    path = os.path.join(app_root, 'store', 'seeded.json')
    seeded = json.load(open(path, encoding='utf-8'))['frames'] if os.path.exists(path) else {}
    seeded = {str(k): v for k, v in seeded.items()}
    untraced = []
    for index, frame in enumerate(frames, start=1):
        text = ' '.join([frame.get('pill') or '', frame.get('sub') or '',
                         frame.get('line') or ''] +
                        [t for line in frame.get('lines') or [] for t, _ in line])
        if _PRICE.search(text) and str(index) not in seeded:
            untraced.append(f'frame {index}: {text.strip()[:60]}')
    if untraced:
        raise GateError(
            'a frame shows a price with no provenance: ' + '; '.join(untraced) +
            '. Either read it from the store at capture time, or record it in '
            'store/seeded.json with what must be re-verified before submission.')


def seeded_notice(app_root: str):
    """Say out loud which frames carry values that are not the app's own."""
    path = os.path.join(app_root, 'store', 'seeded.json')
    if not os.path.exists(path):
        return
    for index, why in sorted(json.load(open(path, encoding='utf-8'))['frames'].items()):
        print(f'SEEDED frame {index}: {why["reason"]}')
        print(f'  {why["must_reverify"]}')


# Words that turn a caption into a price claim. Guideline 2.3.7 rejects a
# screenshot that references a price, that the app is free, or a discount: the
# words are read as a claim about what the buyer pays, and the store price is
# the only place a price may live. pinkwallpaper was rejected on "497 Free
# Wallpapers".
#
# THE WORD IS NOT THE CLAIM, THE POSITION IS. "free" used to be a match
# anywhere, and that made the gate refuse the name of the app it was checking:
# quitvaping's listing title is "Quit Vaping: Vape Free Tracker", and the word
# there is part of a product name, not an offer. The Arabic tagline
# "عدّاد أيام وتوفير المال" is a savings counter the app draws - a feature's
# name - and bare توفير was read as a price claim. Firing on the word alone is
# a gate that fits one app's copy and reds the next app for its name.
# _FREE_CLAIM below asks whether "free" is being asserted of what the buyer
# gets; توفير now needs a figure after it, the way وفّر already did.
#
# What this gate can and cannot reach, because a gate that looks like it covers
# everything and does not is worse than no gate:
#   covers   every caption this kit paints: pill, headline, subline, brand
#            chips, search line, feature line and feature subline.
#   misses   (1) captions painted by a workflow of its own, such as the
#                wallpaper apps' CAPTIONS dicts in
#                ykstytdeneme/.github/workflows/ios_pinkwallpaper_assets.yml;
#            (2) captions that exist only inside an already-rendered PNG, when
#                the script that drew it was never committed (ehliyetsinav's
#                frames 09 and 10, realestateprep's frame 06);
#            (3) text inside the captured app screen. "35 free of 100 - 65
#                locked" drawn by the app is in the image and this gate cannot
#                see it; that is a product-copy decision, not a caption one.
_CLAIM = re.compile(
    r'\bno cost\b|\bat no cost\b|\bcost-free\b'
    r'|\bdiscount\w*\b|\bsale\b|\d\s?%?\s?\boff\b|\bhalf price\b'
    r'|\bsave\s?\d+\s?%|\bcheapest\b|\bprice\b|\bpricing\b'
    # currency: a caption never needs one
    r'|[$£€]\s?\d|\b(?:USD|SAR|AED)\b\s?\d|\d\s?\b(?:USD|SAR|AED)\b'
    r'|ريال|درهم|دولار'
    # Arabic: مجاني "free", خصم "discount", عرض خاص / عروض "offer(s)",
    # توفير "saving", هدية "gift". Bare عرض is display or width in this UI, so
    # it only counts in the offer forms.
    # عروض أسعار is "quotations" - a document an invoicing app produces, not an
    # offer of a price - so the compound is excluded and a bare عروض still
    # counts. Same shape as نقطة (a dot) not being قطة (a cat): the boundary
    # that matters here is inside the phrase, not at the edge of the word.
    # توفير needs a figure after it: "توفير المال" is what a savings counter
    # does, "توفير 20%" is what a buyer is offered.
    r'|مجان\w*|خصم\w*|عرض\s*خاص|عروض(?!\s*أسعار)|توفير\s*(?:\d|%)|وفّ?ر\s?\d|هدية|هدايا'
    # the other store languages the fleet ships in
    r'|\bgratis\b|\bgr[aá]tis\b|kostenlos|\bgratuit\w*|\bgratuito\w*'
    r'|ücretsiz|bedava|\bindirim\w*|descuento|\bangebot\b|rabatt',
    re.I)


# "eyes-free", "hands-free", "vape-free" describe what a screen asks of you, not
# what it costs. pelvicfloortrainer's "EYES-FREE SESSION" and quitvaping's own
# name are that shape, and a rule that reads them as price claims is a rule that
# refuses correct copy.
_COMPOUND_FREE = re.compile(r'\b[\w]+-free\b|\bfree-[\w]+\b', re.I)

# "free" is a claim when it is asserted of what a buyer gets, and only then:
#   a quantity in front   "2 weeks free", "252 questions free", "40 free", "100% free"
#   a thing given after   "free trial", "free version", "free download", "free app"
#   an infinitive after   "free to start", "free to try"
#   an assertion alone    "always free", "totally free", a caption ending on it
# A word in the middle of a name - "Vape Free Tracker" - is none of those. The
# one shape this rule no longer reaches is a name that is itself a claim with no
# figure in it ("Free Wallpapers"); the brand-name edge check in
# no_price_claims_in_brand covers the leading "Free", and nothing covers the
# rest, which is named here rather than papered over.
_FREE_CLAIM = re.compile(
    r'\bfor\s+free\b'
    r'|\b(?:always|totally|completely|entirely|absolutely|100\s?%)\s+free\b'
    r'|\b(?:day|days|week|weeks|month|months|year|years)\s+free\b'
    r'|\d[\s\w%.,+-]{0,24}\bfree\b'
    r'|\bfree\s+(?:trial|version|download|app|forever|today|now|upgrade|plan|tier|'
    r'preview|account|access|shipping|of\s+charge|to\s+\w+)'
    r'|\bfree\s*[::]|\bfree\s*$', re.I)


def _caption_text(frame):
    return ' '.join([frame.get('pill') or '', frame.get('sub') or '',
                     frame.get('line') or ''] +
                    [t for line in frame.get('lines') or [] for t, _ in line])


def no_price_claims(frames, lang=''):
    """A caption says what the app gives, never what it costs or that part is free."""
    bad = []
    for index, frame in enumerate(frames, start=1):
        text = _COMPOUND_FREE.sub(' ', _caption_text(frame))
        hit = _CLAIM.search(text) or _FREE_CLAIM.search(text)
        if hit:
            bad.append(f'frame {index} ({lang}): "{hit.group(0)}" in "{text.strip()[:70]}"')
    if bad:
        raise GateError(
            'a caption claims a price, a discount, or that part of the app is '
            'free: ' + '; '.join(bad) + '. Say what the app gives instead: a '
            'count, a topic, what a screen holds. If a frame existed only to '
            'make the free-tier point, it needs a different point.')


def no_price_claims_in_brand(config):
    """The header, search and feature images paint the brand chips and lines."""
    bad = []
    for lang in ('en', 'ar'):
        pairs = [('search line', (config.get('search') or {}).get(lang, '')),
                 ('feature', (config.get('feature') or {}).get(lang, '')),
                 ('feature sub', (config.get('feature_sub') or {}).get(lang, ''))]
        brand = (config.get('brand') or {}).get(lang)
        if brand:
            name, tagline, chips = brand
            pairs = ([('brand name', name), ('tagline', tagline)] + pairs +
                     [(f'chip {i}', c) for i, c in enumerate(chips or [], start=1)])
        for label, text in pairs:
            text = _COMPOUND_FREE.sub(' ', text or '')
            hit = _CLAIM.search(text) or _FREE_CLAIM.search(text)
            # a name that opens on "free" is making the claim, whatever follows it
            if not hit and label == 'brand name' and re.match(r'\s*free\b', text, re.I):
                hit = re.match(r'\s*free\b', text, re.I)
            if hit:
                bad.append(f'{lang} {label}: "{hit.group(0)}" in "{text}"')
    if bad:
        raise GateError('the brand art carries a price claim: ' + '; '.join(bad) +
                        '. The header and search images are reviewed like any frame.')
