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
