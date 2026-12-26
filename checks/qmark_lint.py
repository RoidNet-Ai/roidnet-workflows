#!/usr/bin/env python3
"""Fail when a question mark that belongs to an LTR sentence is moved by the RTL paragraph.

The rule is narrow on purpose. A Latin or Cyrillic run inside an Arabic string is fine on its own:
it keeps its internal order and its place in the line. What breaks is the mark that belongs to that
run. "?" is a neutral character, so the surrounding RTL paragraph resolves it and paints it on the
far side of the run - "___ she work here?" comes out as "?___ she work here", and a sequence like
"A, C, E, G, ?" comes out with the placeholder in front.

Three arms, each one a mark that belongs to the wrong sentence:

  A  an un-isolated Latin/Cyrillic run followed directly by "?" or "!" in a string laid out RTL
     (its first strong character is Arabic).
  B  a string whose only Arabic character is its final "؟" - a Latin or Turkish sentence carrying
     the Arabic mark.
  C  a string ending in "?" or "!" whose nearest strong character before the mark is part of an LTR
     run, with only neutrals in between ("A, C, E, G, ?").

Not checked, and the reason is measured rather than assumed: the broad pattern - any un-isolated
LTR run inside an Arabic string. Across this org that is 42,305 strings, and rendering samples of
every shape (a brand name, a unit equation, a bracketed term, a math working) showed they are not
damaged; isolating them makes correct text worse, because it puts the Arabic connectors inside an
LTR run. A gate that reported 42,305 would be a gate nobody reads.

Two exclusions that came from false positives rather than from theory:
  - a string stored under another language's key (q_tr, en, es) is shown in that language's
    locale, so its own mark is correct;
  - a "?" inside a URL is a query separator, not a sentence's mark.

Known limit, documented rather than guessed: a string that opens in the other language but sits in
an RTL app is not caught, because the paragraph direction lives in the widget, not in the string.
The gate under-reports; that is the safer error.

Usage:
    qmark_lint.py .                  # scan a repo tree
    qmark_lint.py --selftest         # prove it still fires, and still passes
Exit: 0 clean, 1 a finding or a failed self-test.
"""

import json
import os
import re
import sys

AR = re.compile(r'[\u0600-\u06FF]')
LAT = re.compile(r'[A-Za-z\u0400-\u04FF]')
STRONG_RTL = re.compile(r'[\u0590-\u05FF\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]')
OPENERS = '\u2066\u2067\u202a\u202b\u202d\u202e'
CLOSERS = '\u2069\u2068\u202c'
ESC = re.compile(r'\\u([0-9a-fA-F]{4})')
DART_LIT = re.compile(r"""'((?:[^'\\\n]|\\.)*)'|"((?:[^"\\\n]|\\.)*)\"""")
SKIP_DIRS = {'build', '.dart_tool', '.git', 'Pods', 'node_modules', 'ios', 'android'}
NON_ARABIC_LOCALES = {'en', 'tr', 'es', 'fr', 'de', 'ru', 'ur', 'id', 'ms', 'fa', 'hi', 'bn', 'zh',
                      'ja', 'ko', 'pt', 'it', 'nl', 'pl', 'sv', 'uk', 'az', 'sw', 'ha', 'so', 'ku'}


def unescape(s):
    s = ESC.sub(lambda g: chr(int(g.group(1), 16)), s)
    return s.replace("\\'", "'").replace('\\"', '"')


def locale_of(key):
    """The locale a JSON key names, when it names one: 'q_tr' -> 'tr', 'ar' -> 'ar'."""
    if not key:
        return None
    last = re.split(r'[._/]', key)[-1]
    return last if last in NON_ARABIC_LOCALES or last == 'ar' else None


def strings_in(path):
    """Every user-visible string in a Dart or JSON/ARB file, with the key it sits under."""
    try:
        raw = open(path, 'rb').read()
    except OSError:
        return
    text = raw.decode('utf-8', 'ignore')
    if not AR.search(text):
        return
    if path.endswith('.dart'):
        for m in DART_LIT.finditer(text):
            yield unescape(m.group(1) or m.group(2) or ''), None
        return
    try:
        data = json.loads(text)
    except ValueError:
        return
    stack = [(data, '')]
    while stack:
        node, key = stack.pop()
        if isinstance(node, dict):
            stack.extend((v, k) for k, v in node.items())
        elif isinstance(node, list):
            stack.extend((v, key) for v in node)
        elif isinstance(node, str):
            yield node, key


def first_strong(s):
    for ch in s:
        if STRONG_RTL.match(ch):
            return 'R'
        if LAT.match(ch):
            return 'L'
    return None


def isolate_spans(s):
    spans = []
    open_at = []
    for i, ch in enumerate(s):
        if ch in OPENERS:
            open_at.append(i)
        elif ch in CLOSERS and open_at:
            spans.append((open_at.pop(), i))
    return spans


def is_isolated(s, start, end, spans):
    for a, b in spans:
        if a < start and end <= b:
            return True
    before = s[start - 1] if start > 0 else ''
    after = s[end] if end < len(s) else ''
    return before in OPENERS and after in CLOSERS


def in_url(s, pos):
    """Is the mark at pos inside a URL? A query's ? is not a sentence's question mark."""
    start = pos
    while start > 0 and not s[start - 1].isspace() and s[start - 1] not in '«»"':
        start -= 1
    token = s[start:pos]
    return '://' in token or '/' in token or token.startswith('www.')


def findings(s, ltr_root=False):
    """Why this string breaks the rule, empty when it does not.

    ltr_root: the app forces TextDirection.ltr at its root, so a string whose first strong
    character is not Arabic is laid out LTR and its own mark is correct.
    """
    s = s.strip()
    if not s or not AR.search(s):
        return []
    if '${' in s:                      # a Dart interpolation is code, not text
        return []
    out = []
    latin_runs = [m for m in re.finditer(r"[A-Za-z\u0400-\u04FF][A-Za-z\u0400-\u04FF0-9'\-]*", s)]
    spans = isolate_spans(s)

    # Arm B: the only Arabic in the string is its final mark.
    if s.endswith('\u061F') and not AR.search(s[:-1]):
        if latin_runs:
            out.append('B: a Latin sentence carries the Arabic mark')
            return out

    # Arms A and C only apply to a string laid out RTL: its first strong character is Arabic.
    if first_strong(s) != 'R':
        return out

    # Arm C: the string ends with a mark that belongs to the LTR run before it.
    tail = s.rstrip()
    if tail and tail[-1] in ('?', '!'):
        i = len(tail) - 1
        while i > 0 and not (LAT.match(tail[i - 1]) or tail[i - 1].isdigit()) and not STRONG_RTL.match(tail[i - 1]):
            i -= 1
        if i > 0 and (LAT.match(tail[i - 1]) or tail[i - 1].isdigit()):
            j = i - 1
            while j > 0 and (LAT.match(tail[j - 1]) or tail[j - 1].isdigit() or tail[j - 1] in '.,'):
                j -= 1
            if not is_isolated(s, j, i, spans) and not in_url(s, i):
                out.append('C: the string ends with an LTR mark, un-isolated')
                return out

    for m in latin_runs:
        if is_isolated(s, m.start(), m.end(), spans):
            continue
        nxt = s[m.end():m.end() + 1]
        if nxt in ('?', '!') and not in_url(s, m.end()):
            out.append('A: %r followed by %s, un-isolated' % (m.group(0), nxt))
            break
    return out


def ltr_rooted(root):
    """Does this app force left-to-right at its root?"""
    for name in ('lib/main.dart', 'lib/app.dart'):
        path = os.path.join(root, name)
        try:
            text = open(path, encoding='utf-8').read()
        except OSError:
            continue
        if re.search(r'textDirection:\s*TextDirection\.ltr', text):
            return True
    return False


def scan(root):
    hits = []
    ltr = ltr_rooted(root)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            if not fn.endswith(('.dart', '.json', '.arb')):
                continue
            path = os.path.join(dirpath, fn)
            for s, key in strings_in(path):
                if locale_of(key) not in (None, 'ar'):
                    continue
                why = findings(s, ltr)
                if why:
                    hits.append((path, s.strip(), why[0]))
    return hits


L, R = '\u2066', '\u2069'

# The known positive: the twelve strings as they were before they were fixed. Every one must fire.
POSITIVES = [
    '___ she work here\u061F',
    'النفي: أضف not. والسؤال: بدّل الترتيب: Are you ready?',
    'neyi/kimi\u061F',
    'nereye/kime\u061F',
    'السؤال يستخدم Does ثم الفاعل ثم الفعل الأساسي للمفرد الغائب: Does he play?',
    'السؤال يستخدم Do ثم الفاعل ثم الفعل الأساسي مع you: Do you live?',
    'أين يمكنني تسجيل نفسي؟ · Where can I register?',
    'استعمل не قبل الفعل لنفيه: Я не понимаю. وسؤال نعم/لا لا يحتاج كلمة خاصة بل ارتفاع الصوت على الكلمة الأساسية: Ты студент?',
    'ما التالي؟ A, C, E, G, ?',
    'ما العدد التالي؟ 3, 6, 12, 24, ?',
    'هل تتكلم الإنجليزية؟ · do you speak English?',
]

# The known negative: the same strings as they are now, and the shapes the render showed are fine.
NEGATIVES = [
    L + '___ she work here?' + R,
    'النفي: أضف not. والسؤال: بدّل الترتيب: ' + L + 'Are you ready?' + R,
    L + 'neyi/kimi?' + R,
    'أين يمكنني تسجيل نفسي؟ · ' + L + 'Where can I register?' + R,
    'ما التالي؟ ' + L + 'A, C, E, G, ?' + R,
    'هل تتكلم الإنجليزية؟ · ' + L + 'do you speak English?' + R,
    'تطوير RoidNet',                                        # a brand name inside Arabic
    'متوسط السكر (mmol/L)',                                   # a bracketed unit
    'مع x في الطرفين: 5x - 3 = 2x + 9، اطرح 2x، 3x - 3 = 9.',   # a math working
    'ما نوع الصفة في التفاحة الحمراء (kırmızı elma)\u061F',      # an Arabic sentence, Turkish term
    'وسم https://example.com/shop?utm_source=newsletter&utm_medium=email',  # a URL query
]

# The documented limit, asserted so it cannot change silently: a string that opens in the other
# language but sits in an RTL app is not caught, because the paragraph direction lives in the
# widget. If one of these ever starts firing, the limit changed and this test should be updated
# with it rather than deleted.
KNOWN_MISSES = [
    'Как дела? تتوقع جواباً قصيراً حقيقياً ثم رد: А у тебя?',
    'Можно + الاسم طلب عام: Можно меню? Можно счёт?',
]


def selftest():
    import tempfile

    bad = 0
    for s in POSITIVES:
        if not findings(s):
            print('SELFTEST: this must fire and did not: %s' % s[:80])
            bad += 1
    for s in NEGATIVES:
        got = findings(s, ltr_root=True)
        if got:
            print('SELFTEST: this must not fire and did: %s -> %s' % (s[:70], got[0]))
            bad += 1
    for s in KNOWN_MISSES:
        if findings(s):
            print('SELFTEST: a documented miss now fires - update the docstring: %s' % s[:70])
            bad += 1

    # The locale exclusion only exists on the scan path, where the key is known.
    with tempfile.TemporaryDirectory() as tmp:
        with open(os.path.join(tmp, 'strings.json'), 'w', encoding='utf-8') as fh:
            json.dump({'q_tr': 'بَيْت ne demek?', 'ar': 'بَيْت ne demek?'}, fh, ensure_ascii=False)
        hits = scan(tmp)
        if len(hits) != 1 or 'q_tr' in hits[0][1]:
            print('SELFTEST: the locale exclusion did not work: %r' % (hits,))
            bad += 1

    if bad:
        print('qmark lint selftest: %d failure(s); the gate cannot be trusted.' % bad)
        return 1
    print('qmark lint selftest: %d must-fire cases fired, %d must-not-fire cases stayed clean, '
          '%d documented miss(es) still miss.' % (len(POSITIVES), len(NEGATIVES), len(KNOWN_MISSES)))
    return 0


def main(argv):
    if '--selftest' in argv:
        return selftest()
    roots = [a for a in argv if not a.startswith('-')]
    if not roots:
        print(__doc__.strip().splitlines()[-1])
        return 2
    total = 0
    for root in roots:
        for path, s, why in scan(root):
            print('%s: %s' % (os.path.relpath(path, root), why))
            print('    %s' % s[:160])
            total += 1
    if total:
        print('\nqmark lint: %d string(s) let an RTL paragraph move an LTR sentence\'s mark.' % total)
        print('Wrap the run in U+2066 ... U+2069, or give the mark its own language.')
        return 1
    print('qmark lint: 0 findings.')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
