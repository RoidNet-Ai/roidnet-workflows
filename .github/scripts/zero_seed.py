#!/usr/bin/env python3
"""Flag a store seed or capture fixture whose progress is all zero.

A store frame exists to show a live app. A seed that sets answered 0, readiness
0%, streak 0 and 0 of a daily goal is not a live app - it is the state nobody is
in, and it is exactly what the frame will show. The frame then sells an app that
looks unused, and nothing fails: the seed runs, the capture succeeds, the pixels
are real.

The line that keeps this honest: it reads seeds and capture fixtures under test/
only, never runtime defaults. An app whose first-run state is zero is correct; an
app whose STORE FRAME is drawn from that state is the defect. If a file cannot be
told apart from a default, it is not scanned - reddening every app's initial
state would be the gate that teaches everyone to ignore gates.

How it decides: collect the progress signals in the file - a scalar named for
progress (answered, readiness, streak, goal, completed, seen, total...) with a
numeric value, and a map named for progress (attempts, correct, answered, seen,
done) with entries. If there is at least one signal, no map has an entry, and
every scalar is zero, the seed draws a first-run user.

Usage:
    zero_seed.py [ROOT]
    zero_seed.py --selftest
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import seed_ids as si  # noqa: E402

SCALAR = re.compile(
    r"['\"]?(answered|answeredCount|answered_count|correct|readiness|streak|"
    r"missedStreak|dailyGoal|daily_goal|goal|completed|seen|progressPercent|"
    r"percent|total)['\"]?\s*:\s*(-?\d+(?:\.\d+)?)\b", re.I)
MAP = re.compile(
    r"['\"]?(attempts|correct|answered|seen|done|history|sessions)['\"]?\s*:\s*"
    r"(?:\{[^{}]*\}|jsonDecode\(|jsonEncode\(|<String)", re.I)
MAP_EMPTY = re.compile(r"['\"]?(attempts|correct|answered|seen|done)['\"]?\s*:\s*(?:\{\s*\}|<[^>]*>\{\s*\}|const\s*\{\s*\})", re.I)


def signals(text):
    """(scalar_values, map_has_entries) for one seed file."""
    values = [float(v) for _n, v in SCALAR.findall(text)]
    has_entries = False
    for m in MAP.finditer(text):
        body = m.group(0)
        if MAP_EMPTY.match(body):
            continue
        if '{' in body and re.search(r"'[^']+'\s*:", body):
            has_entries = True
        elif 'jsonDecode' in body or 'jsonEncode' in body:
            # a map built inline; entries are whatever string keys follow
            has_entries = True
        elif '<String' in body:
            has_entries = bool(re.search(r"'[^']+'\s*:", text[m.end():m.end() + 200]))
    return values, has_entries


NO_HARNESS = 'no seed or catalog file in test/'


def scan_report(root):
    """(offenders, notes, coverage) for one app tree.

    coverage is (measured, seed_files, judged, reason). Seeds that carry no
    progress signal are not a clean result: this gate has nothing to judge there,
    and it says so rather than letting a green stand for a repo nobody looked at.
    """
    offenders, notes = [], []
    seeds = si.seed_files(root)
    if not seeds:
        notes.append('no shot harness in test/, nothing to check')
        return offenders, notes, (False, 0, 0, NO_HARNESS)
    checked = 0
    for path in seeds:
        text = si.read(path)
        values, has_entries = signals(text)
        if not values and not has_entries:
            continue
        checked += 1
        if has_entries:
            continue
        if values and all(v == 0 for v in values):
            offenders.append((os.path.relpath(path, root),
                              f'every progress field in this seed is zero '
                              f'({", ".join(sorted({n for n, _ in SCALAR.findall(text)}))}), '
                              f'so the frame it draws shows a first-run user'))
    notes.append(f'{len(seeds)} seed file(s), {checked} carrying a progress signal')
    if not checked:
        return offenders, notes, (
            False, len(seeds), 0,
            f'{len(seeds)} seed file(s) in test/ carry no progress signal, '
            f'so no frame can be judged')
    return offenders, notes, (True, len(seeds), checked, None)


def scan(root):
    """Return (offenders, notes). Kept for callers that only want the findings."""
    offenders, notes, _coverage = scan_report(root)
    return offenders, notes


# --- self-test -------------------------------------------------------------

CLEAN = {
    'assets/questions/bank.json': '{"questions": [{"id": "gk-001"}]}',
    'test/screenshot_test.dart': (
        "void main() {\n"
        "  final demoAttempts = <String, int>{'gk-001': 1};\n"
        "  final demoCorrect = <String, int>{'gk-001': 1};\n"
        "  SharedPreferences.setMockInitialValues({'attempts': demoAttempts});\n"
        "}\n"),
}
ZERO = {
    'test/screenshot_test.dart': (
        "void main() {\n"
        "  SharedPreferences.setMockInitialValues({\n"
        "    'progress_v1': '{\"answered\": 0, \"readiness\": 0.0, \"streak\": 0, "
        "\"dailyGoal\": 0}',\n"
        "  });\n"
        "}\n"),
}
PARTIAL = {
    'test/screenshot_test.dart': (
        "void main() {\n"
        "  SharedPreferences.setMockInitialValues({\n"
        "    'progress_v1': '{\"answered\": 0, \"streak\": 4, \"readiness\": 0}',\n"
        "  });\n"
        "}\n"),
}
DEFAULTS = {
    'lib/core/state/app_state.dart': (
        "class AppState {\n"
        "  int answered = 0;\n"
        "  double readiness = 0;\n"
        "  int streak = 0;\n"
        "}\n"),
}


def build(base, files):
    for rel, text in files.items():
        p = os.path.join(base, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'w', encoding='utf-8').write(text)


def selftest():
    import tempfile
    fails = []

    def run(name, files):
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, name)
            build(root, files)
            return scan(root)

    off, _ = run('clean', CLEAN)
    if off:
        fails.append(f'a seeded app with progress was flagged: {off}')

    off, _ = run('zero', ZERO)
    if not off:
        fails.append('NOT CAUGHT: a seed whose every progress field is zero')

    off, _ = run('partial', PARTIAL)
    if off:
        fails.append(f'a seed with one live field was flagged: {off}')

    off, _ = run('defaults', DEFAULTS)
    if off:
        fails.append(f'runtime defaults were flagged, and they must never be: {off}')

    # A repo with no seed file has not been checked, and must not read as clean.
    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, 'bare')
        build(root, {'lib/core/state/app_state.dart': 'class AppState { int answered = 0; }'})
        off, _notes, coverage = scan_report(root)
        if off:
            fails.append(f'a tree with no seed file was flagged: {off}')
        if coverage[0]:
            fails.append('a tree with no seed file counted as measured')
        if coverage[3] != NO_HARNESS:
            fails.append(f'a tree with no seed file gave the wrong reason: {coverage[3]!r}')

    # A seed file carrying no progress signal is not judged either.
    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, 'nosignal')
        build(root, {'test/screenshot_test.dart': (
            "void main() {\n"
            "  SharedPreferences.setMockInitialValues({'theme': 'dark'});\n"
            "}\n")})
        off, _notes, coverage = scan_report(root)
        if off:
            fails.append(f'a seed with no progress signal was flagged: {off}')
        if coverage[0]:
            fails.append('a seed with no progress signal counted as measured')

    if fails:
        for f in fails:
            print(f'::error::zero seed self-test failed: {f}')
        return 1
    print('zero seed self-test: an all-zero seed is caught, a live seed and a zero runtime '
          'default are not')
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
    offenders, notes, coverage = scan_report(root)
    measured, seed_count, judged, reason = coverage
    for n in notes:
        print(f'note: {n}')
    if not measured:
        print(f'not measurable here: {reason}')
    for rel, msg in offenders:
        print(f'::{"error" if mode == "block" else "warning"} file={rel}::{msg}')
    if not measured:
        print(f'zero seed: {len(offenders)} failed, 0 measured, 1 not measurable ({reason})')
        return 0
    print(f'zero seed: {len(offenders)} failed, 1 measured, 0 not measurable '
          f'({judged} seed(s) judged in {seed_count} seed file(s))')
    if not offenders:
        return 0
    return 1 if mode == 'block' else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
