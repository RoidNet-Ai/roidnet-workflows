"""The sheet's colours, read from the app's own theme.

The sheet is part of the app it sells, so its ground, pill, accent word and ink
come from the same constants the app's screens use. No colour is typed here, and
a name that no longer exists stops the render instead of letting this app quietly
wear another app's palette.
"""
from __future__ import annotations

import pathlib
import re

# The apps keep their colours in one of these; every one that exists is read.
CANDIDATES = ('lib/app_config.dart', 'lib/core/app_config.dart',
              'lib/core/theme/app_theme.dart', 'lib/theme/app_theme.dart')
# both spellings the apps use: `paper: Color(0xFF...)` in a palette map and
# `static const Color paper = Color(0xFF...)` in a config class
_NAMED = re.compile(r'(?:static const (?:Color )?)?(\w+)\s*[:=]\s*Color\(0xFF([0-9A-Fa-f]{6})\)')


def colours(root):
    found = {}
    for rel in CANDIDATES:
        path = pathlib.Path(root) / rel
        if not path.exists():
            continue
        for m in _NAMED.finditer(path.read_text(encoding='utf-8')):
            found.setdefault(m.group(1), tuple(int(m.group(2)[i:i + 2], 16)
                                               for i in (0, 2, 4)))
    if not found:
        raise SystemExit(f'no colours found in any of {CANDIDATES} under {root}')
    return found


def store_palette(root, spec):
    """(ground top, ground bottom, pill, accent word, ink) by constant name."""
    have = colours(root)
    missing = [name for name in spec if name not in have]
    if missing:
        raise SystemExit(
            f'{", ".join(missing)} missing from the app theme under {root}: the '
            f'store sheet must take its colours from this app, not another app\'s')
    return tuple(have[name] for name in spec)


def _mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def brand(root, seed_name, accent_name):
    """The dark template's ground, built from the app's own seed and accent."""
    have = colours(root)
    for name in (seed_name, accent_name):
        if name not in have:
            raise SystemExit(f'{name} missing from the app theme under {root}: the '
                             f"store sheet must take its colours from this app")
    seed, accent = have[seed_name], have[accent_name]

    def hx(c):
        return '#%02X%02X%02X' % c
    return {'top': hx(_mix(seed, (0, 0, 0), 0.45)),
            'bottom': hx(_mix(seed, (255, 255, 255), 0.16)),
            'accent': hx(accent),
            'glow': hx(_mix(accent, seed, 0.55))}
