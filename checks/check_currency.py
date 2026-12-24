"""No set may show the same amount in a different currency when the language changes.

budgetplanner showed 189.63 USD in English and the same 189.63 as SAR in Arabic, because the
currency label followed the interface language instead of the user's stored setting. That is
invisible in any single-language review and obvious the instant two renders of one screen sit
side by side, which is what this does: group the frames of a set by screen, read the text of
each language's copy, and fail when one amount appears with two currencies.

The reading is tesseract with the English model only. Amounts and ISO codes are Latin text in
both languages, so this needs no Arabic model - and that is also its limit: a set that renders
its currency as an Arabic word rather than a code is not caught here, and the check says so
rather than implying coverage it does not have.

Usage: check_currency.py ROOT [ROOT...]
Exit 0 when no screen shows one amount in two currencies, 1 when one does, 2 when nothing could
be read (no tesseract, no frames) - could-not-measure is not a pass.
"""

import os
import re
import shutil
import subprocess
import sys

CODES = ('USD', 'SAR', 'EUR', 'GBP', 'TRY', 'AED', 'EGP', 'KWD', 'QAR', 'JOD', 'ILS', 'CAD',
         'AUD', 'INR', 'PKR', 'MYR', 'IDR', 'NGN', 'ZAR', 'BHD', 'OMR', 'DZD', 'TND', 'MAD')
# 1,160.25 or 42.00 - an amount with two decimals, optional thousands separators.
AMOUNT = re.compile(r'(?<![\d.])(\d{1,3}(?:[,.]\d{3})*[.,]\d{2})(?![\d])')
CODE = re.compile(r'\b(' + '|'.join(CODES) + r')\b')


def ocr(path):
    if not shutil.which('tesseract'):
        return None
    try:
        out = subprocess.run(['tesseract', path, '-', '-l', 'eng'],
                             capture_output=True, text=True, timeout=60)
    except Exception:
        return None
    if out.returncode != 0:
        return None
    return out.stdout


def amount_currency_pairs(text):
    """(amount, currency) for every amount that has a currency code on the same line."""
    pairs = set()
    for line in text.splitlines():
        code = CODE.search(line.upper())
        if not code:
            continue
        for m in AMOUNT.finditer(line):
            amount = m.group(1).replace(',', '')
            pairs.add((amount, code.group(1)))
    return pairs


def main(argv):
    roots = [a for a in argv if not a.startswith('--')]
    if not roots:
        sys.exit('usage: check_currency.py ROOT [ROOT...]')
    if not shutil.which('tesseract'):
        print('::error::tesseract is not installed, so no frame could be read. This is a '
              'could-not-measure, not a pass.')
        return 2

    # screen name -> locale -> (frame, {(amount, currency)})
    screens = {}
    unread = 0
    for root in roots:
        if not os.path.isdir(root):
            continue
        for dirpath, _dirs, names in os.walk(root):
            locale = os.path.basename(dirpath)
            for name in sorted(names):
                if not name.lower().endswith('.png'):
                    continue
                path = os.path.join(dirpath, name)
                text = ocr(path)
                if text is None:
                    unread += 1
                    continue
                screens.setdefault(name, {}).setdefault(locale, []).append(
                    (path, amount_currency_pairs(text)))

    if not screens:
        print('::error::no frame could be read under %s - could not measure' % ', '.join(roots))
        return 2

    failures = 0
    compared = 0
    for screen, by_locale in sorted(screens.items()):
        if len(by_locale) < 2:
            continue
        compared += 1
        # amount -> {locale: currency}
        seen = {}
        for locale, entries in by_locale.items():
            for _path, pairs in entries:
                for amount, code in pairs:
                    seen.setdefault(amount, {}).setdefault(locale, set()).add(code)
        for amount, by_l in sorted(seen.items()):
            codes = set()
            for cs in by_l.values():
                codes |= cs
            if len(codes) > 1:
                failures += 1
                detail = ', '.join('%s: %s' % (loc, '/'.join(sorted(cs)))
                                   for loc, cs in sorted(by_l.items()))
                frames = ', '.join(p for entries in by_locale.values() for p, _ in entries)
                print('CURRENCY %s shows %s in more than one currency (%s) - frames: %s'
                      % (screen, amount, detail, frames))
    print('currency: %d screen(s) compared across languages, %d disagreement(s), %d frame(s) '
          'unreadable' % (compared, failures, unread))
    if unread and not compared:
        print('::error::no screen had frames in two languages, so nothing was compared - could '
              'not measure')
        return 2
    if failures:
        print('::error::the same amount shows in different currencies across languages. The '
              'currency must follow the stored setting, not the interface language.')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
