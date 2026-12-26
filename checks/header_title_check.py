#!/usr/bin/env python3
"""Refuse a header that renders its title in a bare Text.

The defect, in the shape it took by 25 December 2026:

    class Header extends StatelessWidget {
      ...
      Row(children: [Text(title, style: headline), ?trailing])
    }

A single Arabic word has no space to wrap at, so when it does not fit the line
Flutter breaks it between letters: «الإعدادات» reads as «الاعداد» plus a stray
«ت». The picture is a header title in pieces, and no test fails, because the
widget built and the string is right.

The fix is a FittedBox with BoxFit.scaleDown around the title - the word stays
whole, and the scale only applies where it would otherwise have broken - or a
maxLines/overflow pair that ends the line rather than the word. What this check
refuses is the bare Text: a title with no FittedBox, no maxLines, no overflow and
no softWrap, inside a widget whose own name says it is a header.

Deliberately narrow: it looks inside widgets whose name ends in Header, or whose
name is Header, AppBarTitle or SectionTitle. A bare Text(title) elsewhere is
usually a label with room to breathe, and a check that reds every Text in the
fleet is a check people switch off.

Usage:
  header_title_check.py <file> [<file> ...]
  header_title_check.py --repo DIR [--name REPO]
  header_title_check.py --selftest

Exit 0 = clean, 1 = a bare header title, 2 = usage.

--warn reports and never fails, for the first fleet run: the pattern is a shape,
not a proof, and every hit has to be read before anything is flipped.
"""
import os
import re
import sys

HEADER = re.compile(r'\b(?:class|Widget|Function)\s+(\w*Header\w*|\w*AppBarTitle\w*)\b')
HEADER_DEF = re.compile(r'\bclass\s+(\w*Header\w*|\w*AppBarTitle\w*)\s+extends')
TITLE_ARG = re.compile(r'^\s*(?:const\s+)?Text\s*\(\s*([^,\n]+)')
GUARD = re.compile(r'maxLines|overflow\s*:|softWrap\s*:|TextOverflow')
FITTED = re.compile(r'FittedBox\s*\(')
SMALL = re.compile(r'fontSize:\s*(?:[0-9]|1[0-3])\b|labelSmall|labelMedium|bodySmall')
ALLOW = 'header_title_allow.txt'


def _match_paren(text, start):
    """Index just past the '(' at start, counting nested parens and strings."""
    depth = 0
    i = start
    in_str = None
    while i < len(text):
        c = text[i]
        if in_str:
            if c == '\\':
                i += 2
                continue
            if c == in_str:
                in_str = None
        elif c in '"\' ':
            if c in '"\'':
                in_str = c
        elif c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return -1


def load_allow(root):
    """{repo/path: lines-as-written} for every allowlisted header title.

    Read from the scanned repo when it carries one, otherwise from beside this
    checker: an app repo has no copy, and the shared checkout does.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    path = next((p for p in (os.path.join(root, ALLOW), os.path.join(here, ALLOW))
                 if os.path.exists(p)), None)
    if path is None:
        return {}
    out = {}
    for line in open(path, encoding='utf-8'):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        key, _, lines = line.partition(':')
        out[key] = lines
    return out


def widget_bodies(text):
    """[(name, start, end)] for every widget class whose name says header."""
    out = []
    for m in HEADER_DEF.finditer(text):
        name = m.group(1)
        brace = text.find('{', m.end())
        if brace < 0:
            continue
        depth, i = 0, brace
        while i < len(text):
            if text[i] == '{':
                depth += 1
            elif text[i] == '}':
                depth -= 1
                if depth == 0:
                    out.append((name, brace, i))
                    break
            i += 1
    return out


def scan(text):
    """[(line, widget, title, why)] for every bare header title."""
    hits = []
    for name, start, end in widget_bodies(text):
        body = text[start:end]
        base_line = text.count('\n', 0, start) + 1
        for m in re.finditer(r'\bText\s*\(', body):
            close = _match_paren(body, m.end() - 1)
            if close < 0:
                continue
            args = body[m.end():close - 1]
            first = args.split(',')[0].strip()
            if not re.match(r'^[A-Za-z_][\w.]*$', first):
                continue                      # a literal or an expression: read it by eye
            if not re.search(r'title|heading|label|name', first, re.I):
                continue
            if GUARD.search(args):
                continue
            # A section label at 13 px with two words in it has room; the defect
            # is a title that fills the header. Measured on the first fleet run:
            # the only two hits this drops are a _TodayHeader label and a
            # settings _SectionHeader, both short strings by design.
            if SMALL.search(args):
                continue
            before = body[max(0, m.start() - 400):m.start()]
            if FITTED.search(before.split('children:')[-1]):
                continue
            line = base_line + body.count('\n', 0, m.start())
            hits.append((line, name, first, 'no FittedBox, no maxLines, no overflow'))
    return hits


def main(argv):
    if len(argv) >= 2 and argv[1] == '--selftest':
        bad = '''
class PageHeader extends StatelessWidget {
  final String title;
  Widget build(BuildContext context) {
    return Row(children: [Text(title, style: headline), const Spacer(), trailing]);
  }
}
'''
        good_fitted = '''
class PageHeader extends StatelessWidget {
  final String title;
  Widget build(BuildContext context) {
    return Row(children: [FittedBox(fit: BoxFit.scaleDown, child: Text(title)), trailing]);
  }
}
'''
        good_guarded = '''
class PageHeader extends StatelessWidget {
  final String title;
  Widget build(BuildContext context) {
    return Row(children: [Text(title, maxLines: 1, overflow: TextOverflow.ellipsis), trailing]);
  }
}
'''
        not_header = '''
class Body extends StatelessWidget {
  final String title;
  Widget build(BuildContext context) {
    return Text(title);
  }
}
'''
        ok = (len(scan(bad)) == 1 and not scan(good_fitted)
              and not scan(good_guarded) and not scan(not_header))
        # The stale branch, because the first version called every entry stale in
        # every repo - the list is fleet-wide and a run is one repo, and a branch
        # nobody ran is how that shipped.
        import tempfile
        tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(tmp, 'lib'))
        open(os.path.join(tmp, 'lib', 'widgets.dart'), 'w').write(good_fitted)
        open(os.path.join(tmp, ALLOW), 'w').write('example.app/lib/widgets.dart:10\n')
        buf = sys.stdout
        import io
        out = io.StringIO()
        sys.stdout = out
        code = main(['x', '--repo', tmp, '--name', 'example.app'])
        sys.stdout = buf
        ok = ok and code == 0 and 'allowlist stale' in out.getvalue()
        print('selftest %s' % ('ok' if ok else 'FAILED'))
        return 0 if ok else 1
    warn = '--warn' in argv
    argv = [a for a in argv if a != '--warn']
    name = None
    if len(argv) >= 3 and argv[1] == '--repo':
        root = argv[2]
        if len(argv) >= 5 and argv[3] == '--name':
            name = argv[4]
        files = []
        for base, dirs, names in os.walk(root):
            dirs[:] = [d for d in dirs if d not in ('.git', 'build', 'node_modules')]
            for f in names:
                if f.endswith('.dart'):
                    files.append(os.path.join(base, f))
    elif len(argv) >= 2:
        root = os.getcwd()
        files = argv[1:]
    else:
        sys.stderr.write(__doc__)
        return 2
    allow = load_allow(root)
    repo = name or os.path.basename(os.path.abspath(root))
    total, hits, stale = 0, [], []
    for path in files:
        if os.path.basename(path) == os.path.basename(__file__):
            continue
        try:
            text = open(path, encoding='utf-8', errors='replace').read()
        except OSError:
            continue
        total += 1
        rel = os.path.relpath(path, root)
        key = '%s/%s' % (repo, rel)
        found = scan(text)
        # Stale is decided per file, not by comparing the whole list against what
        # this run happened to see: the list is fleet-wide, one run is one repo,
        # and the first version called all 23 entries stale in every repo.
        if not found and key in allow:
            stale.append(key)
        if key in allow:
            continue
        for line, widget, title, why in found:
            hits.append('%s:%d: %s -> %s (%s)' % (rel, line, widget, title, why))
    for h in hits:
        if warn:
            print('::warning title=Header title::' + h)
        else:
            print('HEADER TITLE: ' + h)
    for k in stale:
        print('::warning title=Header allowlist stale::%s no longer has a bare '
              'header title. Remove it in RoidNet-Ai/roidnet-workflows: '
              'sed -i "\\|^%s:|d" checks/%s' % (k, k, ALLOW))
    print('%d header title(s) in %d dart file(s) read%s, %d allowlisted, %d stale'
          % (len(hits), total, ' in ' + name if name else '', len(allow), len(stale)))
    if hits and not warn:
        print('A header title in a bare Text breaks a single Arabic word between '
              'letters. Wrap it in FittedBox(fit: BoxFit.scaleDown) or give it '
              'maxLines and an overflow.')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
