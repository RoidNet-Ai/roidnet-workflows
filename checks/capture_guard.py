#!/usr/bin/env python3
"""Refuse a capture harness that returns early when the frame it wants already exists.

The defect this exists for, in the shape it took in nine repos by 22 December 2026:

    Future<void> _shoot(WidgetTester tester, GlobalKey key, String name) async {
      final path = '${captureDir()}/$name.png';
      if (File(path).existsSync()) return;      // <-- this line
      ...
    }

With that line in place a capture run writes nothing, reports success, and leaves
the committed set at whatever age it already was. Byte-identical output is then not
evidence that the set is current; it is evidence that the helper did nothing. The
check after a capture run is that the capture files changed (mtimes moved), never
that the run was green.

What counts as a capture harness: a .dart file that both draws a widget tree to an
image (`toImage(`) and finds it through a `RepaintBoundary`. What counts as the
guard: a positive existence test whose body is a bare `return;`. The inverses are
deliberately not flagged, because they are correct code:

  * `if (!f.existsSync()) return;`        a font that is not there is not loaded
  * `if (icons.existsSync()) { ... }`     load the icon font when it is present
  * `if (Directory(...).existsSync()) return '<dir>';`  pick the capture directory
  * `if (stamp.existsSync()) return;`     idempotent marker in a one-shot migration

Usage:
  capture_guard.py <file.dart> [<file.dart> ...]     scan these files
  capture_guard.py --staged                          scan the staged .dart files
  capture_guard.py --selftest                        prove the checker and its wiring

Exit 0 = clean, 1 = a guard was found (or the selftest failed), 2 = usage.
"""
import os
import re
import subprocess
import sys
import tempfile

HARNESS_MARKS = ('toImage(', 'RepaintBoundary')


def is_harness(text):
    return all(m in text for m in HARNESS_MARKS)


def guards(text):
    """Yield (line, condition) for every positive-exists guard with a bare return."""
    out = []
    for m in re.finditer(r'if\s*\(', text):
        i = m.end()
        depth = 1
        while i < len(text) and depth > 0:
            if text[i] == '(':
                depth += 1
            elif text[i] == ')':
                depth -= 1
            i += 1
        cond = text[m.end():i - 1].strip()
        if 'exists' not in cond.lower():
            continue
        if cond.lstrip().startswith('!'):
            continue
        after = text[i:i + 400].lstrip()
        if after.startswith('{'):
            body, depth2 = '', 0
            for k, ch in enumerate(after):
                if ch == '{':
                    depth2 += 1
                elif ch == '}':
                    depth2 -= 1
                    if depth2 == 0:
                        body = after[1:k]
                        break
        else:
            body = after.split('\n')[0]
        if re.search(r'\breturn\s*;', body):
            out.append((text.count('\n', 0, m.start()) + 1, cond))
    return out


def scan(paths):
    """Return a list of 'path:line: condition' strings, one per guard found."""
    found = []
    for p in paths:
        try:
            text = open(p, encoding='utf-8', errors='replace').read()
        except OSError as e:
            print(f'capture_guard: cannot read {p}: {e}', file=sys.stderr)
            continue
        if not is_harness(text):
            continue
        for line, cond in guards(text):
            found.append(f'{p}:{line}: {cond}')
    return found


def staged_dart():
    r = subprocess.run(['git', 'diff', '--cached', '--name-only', '--diff-filter=ACM'],
                       capture_output=True, text=True)
    return [f for f in r.stdout.split('\n') if f.endswith('.dart') and os.path.exists(f)]


def selftest():
    """Prove the checker fires and stays quiet, and that the gate still calls it."""
    here = os.path.dirname(os.path.abspath(__file__))
    fails = []

    def case(name, text, want):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'store_shots_test.dart')
            open(p, 'w').write(text)
            n = len(scan([p]))
        ok = (n > 0) == want
        print(f'  {"ok  " if ok else "FAIL"} {name}: {n} guard(s), wanted {"one" if want else "none"}')
        if not ok:
            fails.append(name)

    harness = (
        "Future<void> _shoot(WidgetTester tester, GlobalKey key, String name) async {\n"
        "  final path = '${captureDir()}/$name.png';\n"
        "  %s\n"
        "  final boundary = key.currentContext!.findRenderObject()! as RenderRepaintBoundary;\n"
        "  final image = await boundary.toImage(pixelRatio: 3.0);\n"
        "  File(path).writeAsBytesSync(bytes);\n"
        "}\n")
    case('a harness that skips an existing frame', harness % 'if (File(path).existsSync()) return;', True)
    case('a harness that skips through a block', harness % 'if (File(path).existsSync()) {\n    return;\n  }', True)
    case('a harness that always writes', harness % '// always write', False)
    case('a font that is not there is not loaded',
         "Future<void> _font(String fam, String path) async {\n"
         "  final f = File(path);\n"
         "  if (!f.existsSync()) return;\n"
         "  final b = RenderRepaintBoundary();\n"
         "  await b.toImage();\n}\n", False)
    case('a capture directory chosen by existence',
         "String captureDir() {\n"
         "  final d = Directory.systemTemp;\n"
         "  if (Directory('${d.path}/store').existsSync()) return '${d.path}/store/captures';\n"
         "  final b = RenderRepaintBoundary();\n"
         "  b.toImage();\n"
         "  return d.path;\n}\n", False)

    # Wiring: a gate nobody calls is a suggestion. Remove the call and this fails.
    gate = os.path.join(here, 'prepush_gate.sh')
    if not os.path.exists(gate):
        print('  FAIL prepush_gate.sh is not beside this file')
        fails.append('gate missing')
    else:
        g = open(gate, encoding='utf-8').read()
        ok = bool(re.search(r'python3\s+"?\$checker"?\s+\$harness', g))
        print(f'  {"ok  " if ok else "FAIL"} prepush_gate.sh runs capture_guard.py on the staged harness')
        if not ok:
            fails.append('gate does not run the checker')
        push = os.path.join(here, 'safe_push.sh')
        if os.path.exists(push):
            s = open(push, encoding='utf-8').read()
            ok = bool(re.search(r'bash\s+"?\$gate"?', s))
            print(f'  {"ok  " if ok else "FAIL"} safe_push.sh runs prepush_gate.sh')
            if not ok:
                fails.append('nothing runs the gate')

    print('selftest:', 'PASS' if not fails else f'FAIL ({len(fails)})')
    return 0 if not fails else 1


def main(argv):
    if '--selftest' in argv:
        return selftest()
    if '--staged' in argv:
        paths = staged_dart()
    elif argv:
        paths = argv
    else:
        print(__doc__)
        return 2
    found = scan(paths)
    for f in found:
        print(f)
    if found:
        print(f'capture_guard: {len(found)} capture helper(s) return early when the frame exists')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
