#!/usr/bin/env python3
"""Refuse a capture walk that taps a coordinate when its label is not on screen.

The defect, in the shape it took by 25 December 2026:

    if [ -n "$coords" ]; then adb shell input tap $coords
    else adb shell input tap $((W*fx/100)) $((H*fy/100)); fi   # <-- this line

A tap by fraction cannot fail. It always sends something and always reports that
it was sent, so a walk can send ninety taps, land none of them on a control, and
report success on every one - which is what happened in another app's exam walk:
option rows tapped at four fixed heights, in the gaps between them, 0 answers
landed in 90 attempts, over two runs, with someone reading the log.

The right shape is a tap on a node with a real rect, and a loud refusal when
there is no such node. A decorative tap is not the concern here; a walk taps
labels to move between screens, so every fallback is a step whose success is
assumed.

Usage:
  fraction_tap_check.py <file> [<file> ...]        scan these files
  fraction_tap_check.py --repo DIR                 scan DIR for capture walks
  fraction_tap_check.py --selftest                 prove the checker

Exit 0 = clean, 1 = a fraction tap was found, 2 = usage.

The allowlist is checks/fraction_tap_allow.txt: one path per line, # comments.
It only shrinks. An entry whose file no longer offends is itself a failure, so
the list cannot quietly become a place where defects go to be forgotten.
"""
import os
import re
import sys
import tempfile

# A tap whose coordinates are a fraction of the screen rather than a node's rect.
PATTERNS = [
    re.compile(r'input tap\s+\$\(\(', ),          # adb shell input tap $((W*95/100)) ...
    re.compile(r'tap_frac\b'),
    re.compile(r'input tap\s+\$\(\s*W\s*\*'),
]
# A file only counts as a walk if it also taps something.
IS_WALK = re.compile(r'input tap|tapw\s|tap_frac')
ALLOW = 'fraction_tap_allow.txt'


def scan(text):
    hits = []
    for n, line in enumerate(text.splitlines(), 1):
        code = line.split('#', 1)[0]
        if not IS_WALK.search(code) and not any(p.search(code) for p in PATTERNS):
            continue
        if any(p.search(code) for p in PATTERNS):
            hits.append((n, line.strip()))
    return hits


def load_allow(root):
    path = os.path.join(root, ALLOW)
    if not os.path.exists(path):
        return {}
    out = {}
    for line in open(path, encoding='utf-8'):
        line = line.strip()
        if line and not line.startswith('#'):
            out[line] = True
    return out


def main(argv):
    if len(argv) >= 2 and argv[1] == '--selftest':
        bad = 'if [ -n "$c" ]; then adb shell input tap $c; else adb shell input tap $((W*95/100)) $((H*6/100)); fi\n'
        good = 'if [ -n "$c" ]; then adb shell input tap $c; else echo "no label"; return 1; fi\n'
        ok = bool(scan(bad)) and not scan(good)
        print('selftest %s' % ('ok' if ok else 'FAILED'))
        return 0 if ok else 1
    if len(argv) >= 3 and argv[1] == '--repo':
        root = argv[2]
        files = []
        for base, dirs, names in os.walk(root):
            dirs[:] = [d for d in dirs if d not in ('.git', 'node_modules', 'build')]
            for name in names:
                if name.endswith(('.sh', '.dart', '.py')):
                    files.append(os.path.join(base, name))
    elif len(argv) >= 2:
        root = os.getcwd()
        files = argv[1:]
    else:
        sys.stderr.write(__doc__)
        return 2
    allow = load_allow(root)
    failures, stale = [], []
    for path in files:
        # The checker names the patterns it looks for, so it matches itself.
        if os.path.basename(path) == os.path.basename(__file__):
            continue
        try:
            text = open(path, encoding='utf-8', errors='replace').read()
        except OSError:
            continue
        hits = scan(text)
        rel = os.path.relpath(path, root)
        if hits and rel not in allow:
            for n, line in hits:
                failures.append('%s:%d: %s' % (rel, n, line))
        if not hits and rel in allow:
            stale.append(rel)
    for f in failures:
        print('FRACTION TAP: ' + f)
    for s in stale:
        print('ALLOWLIST STALE: %s no longer has a fraction tap; remove it from %s'
              % (s, ALLOW))
    if failures or stale:
        print('%d fraction tap(s), %d stale allowlist entr(y/ies). A tap by '
              'fraction cannot fail, so it is a step whose success is assumed.'
              % (len(failures), len(stale)))
        return 1
    print('no fraction taps in %d file(s)' % len(files))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
