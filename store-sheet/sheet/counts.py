"""The counts contract.

Every number a frame prints is read from store/counts.json, which the app's own
test writes from the app's own content. A number typed into copy cannot drift
from the app if there is nowhere to type it.
"""
from __future__ import annotations

import json
import os


class CountsError(SystemExit):
    pass


def load(app_root: str) -> dict:
    path = os.path.join(app_root, 'store', 'counts.json')
    if not os.path.exists(path):
        raise CountsError(
            f'missing {path}: the store sheet cannot print a number it cannot '
            f'read. Run the app\'s counts test first.')
    counts = json.load(open(path, encoding='utf-8'))
    if not counts:
        raise CountsError(f'{path} is empty')
    return counts


def fill(text, counts):
    """Fill {name} placeholders, and refuse a name the counts file does not have."""
    if not isinstance(text, str):
        return text
    try:
        return text.format(**counts)
    except KeyError as missing:
        raise CountsError(
            f'{missing} is not in store/counts.json, so this line would print a '
            f'placeholder: {text!r}')
