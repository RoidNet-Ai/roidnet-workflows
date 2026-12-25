#!/usr/bin/env python3
"""Flag a date formatter whose month name, or whose digits, come from the wrong language.

An Arabic screen that says "Dec" is wrong for the same reason an English screen
that says "ديسمبر" is wrong, and no image check can see it: the frame is drawn,
the pixels are real, and the month is simply in the other language. It happens
when a formatter is given a fixed locale instead of the language the screen is
being shown in.

There is a second half, and it is why this cannot be a one-line ban. intl gives
Arabic month names AND Arabic-Indic digits together: every ar locale
canonicalises to the digits, so the obvious fix - format with 'en' so the digits
stay Latin - buys the digits by giving up the month name. travel.packinglist did
exactly that, and its own test enforced it. So the rule has two clauses and a
site must satisfy both:

  1. a DateFormat whose pattern carries a month or weekday NAME takes its locale
     from the current language - not from a literal, not from a ternary that
     picks a literal for one language, and not from nothing;
  2. a DateFormat whose locale IS taken from the current language normalises the
     digits on the result, because a derived locale is a locale that can turn
     out to be Arabic.

migrainediary is the reference shape: languageCode into DateFormat, then
latinDigits over the output. Both clauses, one line.

Count a helper by its call sites, not by its definition. A sweep on 24 December
reported fifteen repos defining a latinDigits-style helper and one reaching a
screen; the second number was wrong, because it counted calls inside l10n.dart.
migrainediary alone calls latinDigits from nine places including
pages/insights_page.dart and pages/red_flags_page.dart. A repo can define the
helper, call it from its own wrapper and still never reach a page, and the only
measure that answers "does a user see Arabic-Indic digits" is a call site on a
screen's path - or a framework that formats before our code runs, which is what
MaterialLocalizations.formatTimeOfDay does.

What this replaced, because the old rule looked right and is the reason the
defect survived: travel.packinglist's test required every intl format to carry
'en', on the reasoning that an English locale is how you keep the digits Latin.
It did keep them Latin, and it would have passed an Arabic screen saying "Dec"
for as long as the app lived. A check written to stop one defect can end up
enforcing its mirror image, and nothing in a green run says which one it is.

The line that keeps this honest: a numeric-only pattern is not scanned for a
language. DateFormat('yyyy-MM-dd') has no month name to get wrong, and most of
the fleet's numeric sites are CSV and PDF export formats where a localised digit
or month would corrupt a machine-readable file rather than fix a screen. Only a
pattern with MMM/MMMM/LLL/EEE can show a foreign name.

The escape that keeps a fixed-language formatter legal: a DateFormat subclass
that overrides format() and normalises digits is a deliberate fixed-language
formatter - the Arabic MaterialLocalizations subclass is exactly that - so a
literal locale inside one is allowed. It is one place to audit instead of nine.

What this does NOT cover, and nobody should assume it does:

  - the 76 apps that format dates from their own month-name tables, chosen by a
    language flag. That is correct by construction and unprovable from the
    outside: a table can be right and the flag passed to it wrong, and only a
    test that renders a date in each language can tell. Nothing tests it today.
  - number formatters. Money and counts are formatted with NumberFormat in
    invoice and savingscircle.organizer, both of which choose the digits
    deliberately (invoice records an owner rule of Latin digits in every
    language; savingscircle follows a user setting). That is a product decision
    with a recorded owner, not a defect, and a gate should not overrule it.

Usage:
    date_locale.py [ROOT]
    date_locale.py --selftest
    date_locale.py . --mode=audit
"""
import os
import re
import sys

NAME = re.compile(r'(M{3,}|L{3,}|E{3,}|c{3,})')
DIGITS = re.compile(
    r'(latinDigits|latinizeDigits|toLatinDigits|normalizeDigits|arabicDigits|'
    r'latinize)\s*\(')
SUBCLASS = re.compile(r'class\s+(\w+)\s+extends\s+(?:intl\.)?(?:DateFormat|NumberFormat)\b')
CALL = re.compile(r'(?<![\w$])DateFormat\s*\(')
ASSIGN = r'(?:final|var|const|String)\s+%s\s*=\s*([^;]+);'
LOCALE_OF = ('localeOf', 'languageCode', 'currentLanguage', 'getCurrentLocale')


def read(path):
    try:
        with open(path, encoding='utf-8', errors='replace') as fh:
            return fh.read()
    except OSError:
        return ''


def calls(src, pattern):
    """Yield (start, line_no, args) for each call matching `pattern`."""
    for m in pattern.finditer(src):
        line_start = src.rfind('\n', 0, m.start()) + 1
        if '//' in src[line_start:m.start()]:
            continue
        i, depth, in_s, buf, args = m.end(), 1, None, [], []
        while i < len(src) and depth:
            ch = src[i]
            if in_s:
                buf.append(ch)
                if ch == '\\':
                    buf.append(src[i + 1] if i + 1 < len(src) else '')
                    i += 2
                    continue
                if ch == in_s:
                    in_s = None
            elif ch in '\'"':
                in_s = ch
                buf.append(ch)
            elif ch == '(':
                depth += 1
                buf.append(ch)
            elif ch == ')':
                depth -= 1
                if depth == 0:
                    args.append(''.join(buf))
                    break
                buf.append(ch)
            elif ch == ',' and depth == 1:
                args.append(''.join(buf))
                buf = []
            else:
                buf.append(ch)
            i += 1
        yield m.start(), src.count('\n', 0, m.start()) + 1, [a.strip() for a in args]


def literal(arg):
    m = re.fullmatch(r"""['"](.*)['"]""", arg.strip(), re.S)
    return m.group(1) if m else None


def span_of_class(src, match):
    brace = src.find('{', match.end())
    if brace < 0:
        return None
    depth = 0
    for i in range(brace, len(src)):
        if src[i] == '{':
            depth += 1
        elif src[i] == '}':
            depth -= 1
            if depth == 0:
                return match.start(), i
    return None


def wrapper_spans(src):
    """Spans of DateFormat subclasses that normalise digits in format()."""
    out = []
    for m in SUBCLASS.finditer(src):
        span = span_of_class(src, m)
        if not span:
            continue
        body = src[span[0]:span[1]]
        if 'format(' in body and DIGITS.search(body):
            out.append(span)
    return out


def digits_wrapped(src, start):
    window = src[max(0, start - 200):start]
    for cut in (';', '{', '}', ','):
        idx = window.rfind(cut)
        if idx >= 0:
            window = window[idx + 1:]
    for m in DIGITS.finditer(window):
        tail = window[m.end() - 1:]
        if tail.count('(') - tail.count(')') > 0:
            return True
    return False


def classify(src, arg):
    """('literal'|'guarded'|'derived'|'expr'|'absent', detail)."""
    if arg is None:
        return 'absent', None
    lit = literal(arg)
    if lit is not None:
        return 'literal', lit
    expr = arg
    ident = re.fullmatch(r'[A-Za-z_$][\w$]*', arg.strip())
    if ident:
        m = re.search(ASSIGN % re.escape(ident.group(0)), src, re.S)
        if m:
            expr = m.group(1)
        else:
            return 'expr', None
    if re.search(r'\?[^:]*[\'"]', expr):
        return 'guarded', expr.strip()
    if any(k in expr for k in LOCALE_OF):
        return 'derived', None
    return 'expr', None


def scan(root):
    offenders, notes = [], []
    lib = os.path.join(root, 'lib')
    if not os.path.isdir(lib):
        notes.append('no lib/, nothing to check')
        return offenders, notes
    files = name_sites = derived = 0
    for dirpath, _dirs, names in os.walk(lib):
        for name in sorted(names):
            if not name.endswith('.dart'):
                continue
            path = os.path.join(dirpath, name)
            src = read(path)
            if 'DateFormat' not in src:
                continue
            files += 1
            rel = os.path.relpath(path, root)
            spans = wrapper_spans(src)
            for start, line, args in calls(src, CALL):
                pattern = literal(args[0]) if args else None
                kind, detail = classify(src, args[1] if len(args) > 1 else None)
                where = f'{rel}:{line}'
                named = bool(pattern and NAME.search(pattern))
                if named:
                    name_sites += 1
                if kind in ('derived', 'expr') and named:
                    derived += 1
                if any(s <= start <= e for s, e in spans):
                    continue
                if named:
                    if kind == 'literal':
                        offenders.append((where,
                                          f"a month or weekday name formatted with a fixed "
                                          f"locale '{detail}' ({pattern!r}): the name is in "
                                          f"that language whatever language the screen is in"))
                        continue
                    if kind == 'absent':
                        offenders.append((where,
                                          f"a month or weekday name formatted with no locale "
                                          f"({pattern!r}): intl falls back to en_US, so the name "
                                          f"is English on every screen"))
                        continue
                    if kind == 'guarded':
                        offenders.append((where,
                                          f"a month or weekday name whose locale is a literal "
                                          f"for one language ({pattern!r}): {detail}"))
                        continue
                if kind in ('derived', 'expr') and not digits_wrapped(src, start):
                    offenders.append((where,
                                      f"locale taken from the current language but the digits are "
                                      f"not normalised ({pattern!r}): an Arabic language gives "
                                      f"Arabic-Indic digits, so wrap the result in latinDigits()"))
    notes.append(f'{files} file(s) call DateFormat, {name_sites} site(s) carry a month or '
                 f'weekday name, {derived} take their locale from the current language')
    return offenders, notes


# --- self-test -------------------------------------------------------------

REFERENCE = {
    'lib/ui/fmt.dart': (
        "String fullDate(BuildContext context, DateTime d) {\n"
        "  final locale = Localizations.localeOf(context).languageCode;\n"
        "  return latinDigits(DateFormat('d MMMM y', locale).format(d));\n"
        "}\n"),
}
EXPORT_ONLY = {
    'lib/report/export.dart': (
        "String cell(DateTime t) => DateFormat('yyyy-MM-dd HH:mm').format(t);\n"
        "String named(DateTime t) => DateFormat('dd/MM/yyyy', 'en').format(t);\n"
        "String file(DateTime a) => 'm_${DateFormat('yyyyMMdd').format(a)}.csv';\n"),
}
WRAPPER = {
    'lib/main.dart': (
        "class _LatinDateFormat extends intl.DateFormat {\n"
        "  _LatinDateFormat(String pattern) : super(pattern, 'ar');\n"
        "  @override\n"
        "  String format(DateTime date) => latinizeDigits(super.format(date));\n"
        "}\n"
        "final _medium = _LatinDateFormat('d MMM y');\n"),
}
HARDCODED = {
    'lib/main.dart': "const _f = DateFormat('d MMM y', 'en');\n",
}
ABSENT = {
    'lib/main.dart': "String label(DateTime d) => DateFormat('MMMM y').format(d);\n",
}
DERIVED_NO_DIGITS = {
    'lib/ui/fmt.dart': (
        "String dayMonth(BuildContext context, DateTime d) {\n"
        "  final locale = Localizations.localeOf(context).languageCode;\n"
        "  return DateFormat('d MMMM', locale).format(d);\n"
        "}\n"),
}
GUARDED_NAME = {
    'lib/ui/fmt.dart': (
        "String dayMonth(BuildContext context, DateTime d) {\n"
        "  final lang = Localizations.localeOf(context).languageCode;\n"
        "  final locale = lang == 'ar' ? 'en' : lang;\n"
        "  return latinDigits(DateFormat('d MMMM', locale).format(d));\n"
        "}\n"),
}


def build(base, files):
    for rel, text in files.items():
        p = os.path.join(base, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', encoding='utf-8') as fh:
            fh.write(text)


def selftest():
    import tempfile
    fails = []

    def run(name, files):
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, name)
            build(root, files)
            return scan(root)[0]

    for name, files in (('reference', REFERENCE), ('export', EXPORT_ONLY),
                        ('wrapper', WRAPPER)):
        got = run(name, files)
        if got:
            fails.append(f'{name} was flagged: {got}')
    for name, files in (('hardcoded', HARDCODED), ('absent', ABSENT),
                        ('derived', DERIVED_NO_DIGITS), ('guarded', GUARDED_NAME)):
        if not run(name, files):
            fails.append(f'NOT CAUGHT: {name}')

    if fails:
        for f in fails:
            print(f'::error::date locale self-test failed: {f}')
        return 1
    print('date locale self-test: a fixed, missing or one-language-literal locale on a month '
          'name is caught, an unnormalised derived locale is caught, and the reference shape, a '
          'numeric export format and a digit-normalising subclass are not')
    return 0


def main(argv):
    if '--selftest' in argv:
        return selftest()
    mode = 'block'
    for a in argv:
        if a.startswith('--mode='):
            mode = a.split('=', 1)[1]
    args = [a for a in argv if not a.startswith('-')]
    root = args[0] if args else '.'
    offenders, notes = scan(root)
    for n in notes:
        print(f'note: {n}')
    if not offenders:
        print('date locale: every month and weekday name is formatted in the current language')
        return 0
    for rel, msg in offenders:
        print(f'::{"error" if mode == "block" else "warning"} file={rel}::{msg}')
    print(f'date locale: {len(offenders)} site(s) format a month or weekday name in another language')
    return 1 if mode == 'block' else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
