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
  fraction_tap_check.py --repo DIR --warn          report and never fail (first run)
  fraction_tap_check.py --repo DIR --shrink        drop allowlist entries whose walk is fixed
  fraction_tap_check.py --repo DIR --strict-allowlist   a stale entry is exit 3, not a warning

Exit 0 = clean, 1 = a fraction tap was found, 2 = usage, 3 = only a stale
allowlist entry and --strict-allowlist was passed.

A stale entry does not fail the run by default, and that is deliberate. The
allowlist lives in this repository while the walks it names live in the app
repos, so the lane that fixes a walk cannot edit the entry in the same change -
it has no copy of this file. Failing the app for it puts a red on the repo that
did the right thing, in a file it cannot touch. So a stale entry is reported as
a warning annotation that names the file and the one-line removal, and
`--shrink` rewrites the list where it can. The list still only shrinks; what
changed is who pays for the removal.

The allowlist is checks/fraction_tap_allow.txt: one `<repo>/<path>` per line,
with optional `:lines` for the reader (matching ignores line numbers, so a line
that moves does not resurrect a false red). It only shrinks. An entry whose file
no longer offends is itself a failure, so the list cannot quietly become a place
where defects go to be forgotten.
"""
import os
import re
import sys
import tempfile

# A tap whose coordinates are a fraction of the screen rather than a node's rect.
PATTERNS = [
    re.compile(r'input tap\s+\$\(\(', ),          # adb shell input tap $((W*95/100)) ...
    re.compile(r'tap_frac\b'),
    re.compile(r'input tap\s+\$\s*W\s*\*'),
    # The same fallback spelled through python rather than shell arithmetic:
    #   adb shell input tap $(python3 -c "print(int($w*$fx))") $(python3 -c ...)
    # One repo writes it this way, and a pattern that only knows W*fx/100 finds
    # three of the four and calls the fleet clean with a live fallback in it.
    re.compile(r'print\(\s*int\(\s*\$'),
    # And the bare absolute pair: a helper that takes x,y from its caller and taps
    # them when the label is not found, spelled `input tap $fx $fy` and logged as
    # `tapping $fx,$fy`. Three spellings in the fleet; a pattern that knows one of
    # them declares a clean fleet with live fallbacks in it.
    re.compile(r'input tap\s+\$\{?[A-Za-z_]+\}?\s+\$\{?[A-Za-z_]+\}?'),
    re.compile(r'tapping\s+\$fx\s*,\s*\$fy'),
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
    """{repo/path: lines-as-written} for every allowlisted capture walk.

    Read from the scanned repo when it carries one, otherwise from beside this
    checker: an app repo has no copy of the allowlist, and the shared checkout
    does. Without the fallback every app would be told its allowlisted file is a
    new defect.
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


def main(argv):
    if len(argv) >= 2 and argv[1] == '--selftest':
        bad = 'if [ -n "$c" ]; then adb shell input tap $c; else adb shell input tap $((W*95/100)) $((H*6/100)); fi\n'
        bad_py = 'adb shell input tap $(python3 -c "print(int($w*$fx))") 200\n'
        bad_abs = 'echo "tapping $fx,$fy"; adb shell input tap $fx $fy\n'
        good = 'if [ -n "$c" ]; then adb shell input tap $c; else echo "no label"; return 1; fi\n'
        ok = (bool(scan(bad)) and bool(scan(bad_py)) and bool(scan(bad_abs))
              and not scan(good))
        # A witness for the stale branch and for --shrink, because both were
        # added to stop a fixed repo paying for a list it cannot edit, and a
        # branch nobody has run is the shape of half the defects this fleet
        # found today.
        tmp = tempfile.mkdtemp()
        walk = os.path.join(tmp, 'tool')
        os.makedirs(walk)
        open(os.path.join(walk, 'emulator_shots.sh'), 'w').write(good)
        open(os.path.join(tmp, ALLOW), 'w').write('# header\nexample.app/tool/emulator_shots.sh:70\n')
        before = main(['x', '--repo', tmp, '--name', 'example.app'])
        strict = main(['x', '--repo', tmp, '--name', 'example.app', '--strict-allowlist'])
        after = main(['x', '--repo', tmp, '--name', 'example.app', '--shrink'])
        left = open(os.path.join(tmp, ALLOW)).read()
        ok = ok and before == 0 and strict == 3 and after == 0 \
            and 'example.app/tool/emulator_shots.sh' not in left
        print('selftest %s' % ('ok' if ok else 'FAILED'))
        return 0 if ok else 1
    warn = '--warn' in argv
    shrink = '--shrink' in argv
    strict = '--strict-allowlist' in argv
    argv = [a for a in argv if a not in ('--warn', '--shrink', '--strict-allowlist')]
    name = None
    if len(argv) >= 3 and argv[1] == '--repo':
        root = argv[2]
        if len(argv) >= 5 and argv[3] == '--name':
            name = argv[4]
        files = []
        for base, dirs, names in os.walk(root):
            dirs[:] = [d for d in dirs if d not in ('.git', 'node_modules', 'build')]
            # Not `name`: that is the repo name the allowlist is keyed by, and
            # reusing it made every key the last file's basename.
            for fname in names:
                if fname.endswith(('.sh', '.dart', '.py')):
                    files.append(os.path.join(base, fname))
    elif len(argv) >= 2:
        root = os.getcwd()
        files = argv[1:]
    else:
        sys.stderr.write(__doc__)
        return 2
    allow = load_allow(root)
    allow_path = next((p for p in (os.path.join(root, ALLOW),
                                   os.path.join(os.path.dirname(os.path.abspath(__file__)), ALLOW))
                       if os.path.exists(p)), None)
    # The allowlist is keyed by repo, because one file serves the whole fleet and
    # every app has a tool/emulator_shots.sh.
    repo = name or os.path.basename(os.path.abspath(root))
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
        key = '%s/%s' % (repo, rel)
        if hits and key not in allow:
            for n, line in hits:
                failures.append('%s:%d: %s' % (rel, n, line))
        if not hits and key in allow:
            stale.append(key)
    for f in failures:
        if warn:
            # A warning annotation, because a step with continue-on-error is
            # invisible in the API: it cannot be told from a passed step. The
            # first fleet run reports, it does not block, and the count comes from
            # these lines.
            print('::warning title=Fraction tap::' + f)
        else:
            print('FRACTION TAP: ' + f)
    # The stale half of the list, said as a to-do rather than a red. The lane
    # that fixed the walk has no copy of this file; failing its repo for that is
    # a red it cannot clear. The command below is the whole fix, and --shrink
    # runs it where the list lives.
    removed = []
    for s in stale:
        if shrink and allow_path:
            try:
                text = open(allow_path, encoding='utf-8').read()
                keep = [l for l in text.splitlines(True)
                        if l.strip().split(':', 1)[0] != s]
                if len(keep) != len(text.splitlines(True)):
                    open(allow_path, 'w', encoding='utf-8').write(''.join(keep))
                    removed.append(s)
                    print('ALLOWLIST SHRUNK: %s removed from %s' % (s, allow_path))
                    continue
            except OSError as exc:
                print('ALLOWLIST STALE: %s; could not rewrite %s (%s)' % (s, allow_path, exc))
        print('::warning title=Allowlist stale::%s no longer has a fraction tap. '
              'Remove it in RoidNet-Ai/roidnet-workflows (not in this repo): '
              'sed -i "\\|^%s:|d" checks/%s'
              % (s, s, ALLOW))
    stale = [s for s in stale if s not in removed]
    if failures:
        print('%d fraction tap(s), %d stale allowlist entr(y/ies). A tap by '
              'fraction cannot fail, so it is a step whose success is assumed.'
              % (len(failures), len(stale)))
        if warn:
            print('WARN ONLY on this run: reported, not blocked. Classify every hit '
                  'as a real fallback or a false positive, then flip it.')
            return 0
        return 1
    if stale:
        print('%d stale allowlist entr(y/ies); no live fraction tap.' % len(stale))
        return 3 if strict else 0
    print('no fraction taps in %d file(s)' % len(files))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
