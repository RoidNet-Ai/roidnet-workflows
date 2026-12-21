#!/usr/bin/env python3
"""Fail a build when a FutureBuilder's future is created inside build().

The shape: `FutureBuilder<T>(future: someRepository.load(), ...)` written in a
build method. Every rebuild - a theme change, a rotation, a keyboard opening, a
parent's setState - starts the future again. FutureBuilder keeps the old
snapshot while the new one runs, so the screen does not blank; the cost is the
work: an asset bank decoded again, a database read re-run, a network call
repeated, per rebuild.

The fix is where the future is made, not which widget wraps it: create it once
in initState (or in a field initialised there) and hand that stored future to
FutureBuilder. A future stored in state is fine and is not reported.

Usage:
    python3 futurebuilder_in_build.py [APP_DIR]          # judge, exit 1 on a hit
    python3 futurebuilder_in_build.py --selftest         # prove the guard catches
    python3 futurebuilder_in_build.py --report-only ...  # print, always exit 0

A single line may be excused with a comment on the same line or the line above:

    future: widget.repo.load(), // futurebuilder-ok: reload when the filter changes

Nothing here reads Arabic, comments or test files. It reads Dart's punctuation.
"""
import os
import re
import sys

OPENERS = '( '

def _dart_files(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in {'.git', 'build', '.dart_tool', 'ios', 'android', 'macos', 'windows', 'linux', 'web'}]
        for name in filenames:
            if name.endswith('.dart'):
                yield os.path.join(dirpath, name)


def _match_paren(text, start):
    """Index just past the ')' that closes the '(' at start, or -1."""
    depth = 0
    i = start
    n = len(text)
    while i < n:
        c = text[i]
        if c in '([{':
            depth += 1
        elif c in ')]}':
            depth -= 1
            if depth == 0:
                return i + 1
        elif c == "'" or c == '"':
            quote = c
            i += 1
            while i < n:
                if text[i] == '\\':
                    i += 2
                    continue
                if text[i] == quote:
                    break
                i += 1
        i += 1
    return -1


def _future_expression(args):
    """(text, offset) after `future:` in a FutureBuilder's argument list."""
    m = re.search(r'\bfuture\s*:\s*', args)
    if not m:
        return None, -1
    i = m.end()
    depth = 0
    out = []
    n = len(args)
    while i < n:
        c = args[i]
        if c in '([{':
            depth += 1
        elif c in ')]}':
            if depth == 0:
                break
            depth -= 1
        elif c == ',' and depth == 0:
            break
        out.append(c)
        i += 1
    return ''.join(out).strip(), m.end()


def _excused(lines, index):
    for i in (index, index - 1):
        if 0 <= i < len(lines) and 'futurebuilder-ok' in lines[i]:
            return True
    return False


def scan(root):
    hits = []
    for path in _dart_files(root):
        try:
            text = open(path, encoding='utf-8', errors='replace').read()
        except OSError:
            continue
        if 'FutureBuilder' not in text:
            continue
        lines = text.split('\n')
        for m in re.finditer(r'FutureBuilder\s*(?:<[^;{}]*?>)?\s*\(', text):
            open_at = text.index('(', m.end() - 1)
            close_at = _match_paren(text, open_at)
            if close_at < 0:
                continue
            expr, offset = _future_expression(text[open_at + 1:close_at - 1])
            if not expr or offset < 0:
                continue
            if '(' not in expr:
                continue  # a stored future: an identifier or a field chain
            line_no = text.count('\n', 0, open_at + 1 + offset) + 1
            if _excused(lines, line_no - 1):
                continue
            hits.append((os.path.relpath(path, root), line_no, ' '.join(expr.split())[:100]))
    return hits


SELFTEST_GOOD = '''import 'package:flutter/material.dart';

class Good extends StatefulWidget {
  const Good({super.key});
  @override
  State<Good> createState() => _GoodState();
}

class _GoodState extends State<Good> {
  late final Future<String> _loaded;
  @override
  void initState() {
    super.initState();
    _loaded = Future<String>.value('ready');
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<String>(
      future: _loaded,
      builder: (context, snap) => Text(snap.data ?? ''),
    );
  }
}
'''

SELFTEST_BAD = '''import 'package:flutter/material.dart';

class Bad extends StatefulWidget {
  const Bad({super.key});
  @override
  State<Bad> createState() => _BadState();
}

class _BadState extends State<Bad> {
  @override
  Widget build(BuildContext context) {
    return FutureBuilder<String>(
      future: _repo.load(widget.id),
      builder: (context, snap) => Text(snap.data ?? ''),
    );
  }
}
'''

SELFTEST_EXCUSED = '''import 'package:flutter/material.dart';

class Excused extends StatelessWidget {
  const Excused({super.key});
  @override
  Widget build(BuildContext context) {
    return FutureBuilder<String>(
      future: _repo.load(query), // futurebuilder-ok: reload when the query changes
      builder: (context, snap) => Text(snap.data ?? ''),
    );
  }
}
'''


def selftest():
    import tempfile
    ok = True
    cases = [
        ('stored future', SELFTEST_GOOD, 0),
        ('future made in build', SELFTEST_BAD, 1),
        ('excused line', SELFTEST_EXCUSED, 0),
    ]
    for label, source, expected in cases:
        with tempfile.TemporaryDirectory() as tmp:
            lib = os.path.join(tmp, 'lib')
            os.makedirs(lib)
            open(os.path.join(lib, 'page.dart'), 'w', encoding='utf-8').write(source)
            found = scan(tmp)
            got = 1 if found else 0
            status = 'ok' if got == expected else 'BROKEN'
            if got != expected:
                ok = False
            print(f'{status}: {label} -> {got} hit(s), expected {expected}')
    return 0 if ok else 1


def main(argv):
    args = [a for a in argv[1:]]
    if '--selftest' in args:
        return selftest()
    report_only = '--report-only' in args
    paths = [a for a in args if not a.startswith('--')]
    root = paths[0] if paths else '.'
    hits = scan(root)
    for path, line, expr in hits:
        print(f'{path}:{line}: the future is created in build(): future: {expr}')
    if not hits:
        print('no FutureBuilder is given a future created in build()')
        return 0
    print(f'\n{len(hits)} future(s) created in build(). Move each one to initState or a')
    print('state field and pass the stored future to FutureBuilder. A line that must')
    print('reload on purpose can be excused with: // futurebuilder-ok: <reason>')
    return 0 if report_only else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
