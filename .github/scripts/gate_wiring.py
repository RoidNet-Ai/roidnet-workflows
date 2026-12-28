#!/usr/bin/env python3
"""Fail when a gate is not wired, or is wired to nothing.

A gate that exists is not a gate that runs. On 22 December the price gate had
been in sheet/gates.py for days, with a twelve-case self-test, and it fired only
when somebody chose to render - so the frames already committed kept shipping.
The same shape is available to every gate in this repository: delete a step,
rename the log the reader reads, drop the guard checkout, or drop the caller that
makes the app run the whole workflow at all, and nothing goes red. This is the
test that goes red.

It checks, in the reusable check workflow:

  - each gate script is named in a step that runs it,
  - each gate's --selftest runs in the selftest step,
  - the test-truth gate reads a log that the Test step actually writes,
  - the guard is checked out from this workflow's own commit.

And, given an app tree, that the app calls this workflow at all: a caller that
was removed, or never added, means none of the gates run for that app however
well they are wired here.

Usage:
    gate_wiring.py --workflow .github/workflows/flutter-check.yml
    gate_wiring.py --workflow ... --app /path/to/app
    gate_wiring.py --selftest
"""
import glob
import os
import re
import sys
import tempfile

GATES = ('store_compliance.py', 'seed_ids.py', 'bank_manifest.py', 'test_truth.py',
         'store_shot_noop.py', 'price_gate.py', 'name_gate.py', 'zero_seed.py',
         'empty_state.py',
         'clock_seam.py', 'no_manual_release.py', 'guard_paths.py',
         'futurebuilder_in_build.py', 'seed_reach.py', 'date_locale.py',
         'tee_pipefail.py', 'intl_locale_lock.py', 'no_store_submit.py',
         'signing_guard.py', 'release_key_gate.py', 'qmark_lint.py',
         'golden_comparator.py', 'proguard_keep.py', 'admob_app_id.py')

# Checks that are wired but have no --selftest of their own. They are named here
# so that a step which is deleted, renamed, or reduced to a comment fails by name
# instead of quietly leaving the check unrun. This list is the reason a check can
# no longer vanish from this workflow for a month without anything objecting:
# verify_check_frames.py was wired on 23 December after being absent from every
# step since it was written, and no gate noticed, because this registry had never
# been told it existed.
WIRED_ONLY = ('verify_check_frames.py', 'check_frames.py', 'card_fill_gate.py',
              'has_store_set.py', 'verify_rules.py', 'glyph_coverage_test.dart',
              'format_calls.py')

# The glyph guard is a Dart test rather than a script, so it is wired as a file
# the workflow copies in and runs. It lives in WIRED_ONLY with the scripts.
REUSABLE = 'RoidNet-Ai/roidnet-workflows/.github/workflows/flutter-check.yml@'


def read(path):
    try:
        with open(path, encoding='utf-8', errors='replace') as fh:
            return fh.read()
    except OSError:
        return ''


def check_workflow(path):
    """Return (failures, notes)."""
    fails, notes = [], []
    text = read(path)
    if not text:
        return [f'wiring: {path} does not exist, so no gate in it can run'], notes
    for gate in GATES:
        if gate not in text:
            fails.append(f'wiring: {gate} is named in no step of {os.path.basename(path)}')
            continue
        # a step that runs it, not only its selftest
        runs = [l for l in text.splitlines() if gate in l and '--selftest' not in l]
        if not runs:
            fails.append(f'wiring: {gate} appears only as a selftest, so nothing runs it '
                         f'against the app')
        # a step that swallows its exit with `||` cannot fail, however good the
        # gate is. test_truth was wrapped that way for a day and answered every
        # real run with "no test counters" while the wrapper turned it into a
        # warning; the gate has its own --mode for exactly this.
        swallowed = [l.strip() for l in runs if '||' in l]
        if swallowed:
            fails.append(f'wiring: {gate} is run in a step whose failure is swallowed by '
                         f'`||` ({swallowed[0][:90]}), so it can only ever report clean - '
                         f'give the gate a mode instead of wrapping it')
        if f'{gate} --selftest' not in text:
            fails.append(f'wiring: {gate} has no --selftest in the selftest step, so a '
                         f'blunted rule reports clean')
    # the reader must read a log the writer writes
    m = re.search(r'test_truth\.py\s+--log\s+(\S+)', text)
    if not m:
        fails.append('wiring: no step runs test_truth.py against a log')
    else:
        log = m.group(1)
        writers = [l for l in text.splitlines() if 'tee' in l and log in l]
        if not writers:
            fails.append(f'wiring: test_truth reads {log} and no step writes it, so the '
                         f'reader would pass on a file that does not exist')
        else:
            notes.append(f'test_truth reads {log}, written by {len(writers)} step(s)')
    if not re.search(r'path:\s*\.shared-guard', text):
        fails.append('wiring: no step checks the guard out at .shared-guard, so the gate '
                     'scripts are not in the tree when their steps run')
    for gate in WIRED_ONLY:
        if gate not in text:
            fails.append(f'wiring: {gate} is named in no step of {os.path.basename(path)}')
            continue
        runs = [l for l in text.splitlines() if gate in l and '--selftest' not in l]
        if not runs:
            fails.append(f'wiring: {gate} appears only as a selftest, so nothing runs it '
                         f'against the app')
        swallowed = [l.strip() for l in runs if '||' in l]
        if swallowed:
            fails.append(f'wiring: {gate} is run in a step whose failure is swallowed by '
                         f'`||` ({swallowed[0][:90]}), so it can only ever report clean')
    notes.append(f'{len(GATES) + len(WIRED_ONLY)} check(s) expected, '
                 f'{len([f for f in fails if "named in no step" in f or "no job calls" in f])} missing')
    return fails, notes


def check_caller(app_root):
    """Does this app call the reusable check workflow at all?"""
    wfs = glob.glob(os.path.join(app_root, '.github/workflows/*.yml')) + \
          glob.glob(os.path.join(app_root, '.github/workflows/*.yaml'))
    for p in wfs:
        if REUSABLE in read(p):
            return [], [f'caller: {os.path.relpath(p, app_root)} calls the check workflow']
    return [f'caller: no workflow under .github/workflows in {os.path.basename(app_root)} '
            f'calls {REUSABLE} - none of the gates run for this app'], []


# --- self-test -------------------------------------------------------------

GOOD = """jobs:
  check:
    steps:
      - uses: actions/checkout@v4
        with:
          path: .shared-guard
          sparse-checkout: .github/scripts
      - name: Test
        run: |
          set -o pipefail
          flutter test 2>&1 | tee /tmp/flutter-test.log
      - name: The report says what actually ran
        run: python3 .shared-guard/.github/scripts/test_truth.py --log /tmp/flutter-test.log
      - name: A store shot cannot pass without comparing a frame
        run: python3 .shared-guard/.github/scripts/store_shot_noop.py .
      - name: Guards
        run: |
          python3 .shared-guard/.github/scripts/store_compliance.py --selftest
          python3 .shared-guard/.github/scripts/seed_ids.py --selftest
          python3 .shared-guard/.github/scripts/bank_manifest.py --selftest
          python3 .shared-guard/.github/scripts/test_truth.py --selftest
          python3 .shared-guard/.github/scripts/store_shot_noop.py --selftest
          python3 .shared-guard/store-sheet/checks/price_gate.py --selftest
          python3 .shared-guard/.github/scripts/name_gate.py --selftest
          python3 .shared-guard/.github/scripts/zero_seed.py --selftest
          python3 .shared-guard/.github/scripts/empty_state.py --selftest
          python3 .shared-guard/.github/scripts/date_locale.py --selftest
          python3 .shared-guard/.github/scripts/tee_pipefail.py --selftest
          python3 .shared-guard/.github/scripts/intl_locale_lock.py --selftest
          python3 .shared-guard/.github/scripts/clock_seam.py --selftest
          python3 .shared-guard/.github/scripts/no_manual_release.py --selftest
          python3 .shared-guard/.github/scripts/no_store_submit.py --selftest
          python3 .shared-guard/.github/scripts/signing_guard.py --selftest
          python3 .shared-guard/.github/scripts/release_key_gate.py --selftest
          python3 .shared-guard/checks/qmark_lint.py --selftest
          python3 .shared-guard/.github/scripts/guard_paths.py --selftest
          python3 .shared-guard/.github/scripts/seed_reach.py --selftest
          python3 .shared-guard/.github/scripts/futurebuilder_in_build.py --selftest
          python3 .shared-guard/.github/scripts/golden_comparator.py --selftest
          python3 .shared-guard/.github/scripts/proguard_keep.py --selftest
          python3 .shared-guard/.github/scripts/admob_app_id.py --selftest
      - name: Frames
        run: |
          python3 .shared-guard/checks/verify_check_frames.py . --warn
          python3 .shared-guard/checks/card_fill_gate.py . --mode=block
          python3 .shared-guard/checks/check_frames.py store/screenshots
          python3 .shared-guard/.github/scripts/has_store_set.py . --dirs
          python3 .shared-guard/checks/verify_rules.py --local .
          python3 .shared-guard/.github/scripts/format_calls.py .
          cp .shared-guard/checks/glyph_coverage_test.dart test/ && flutter test test/glyph_coverage_test.dart
      - name: WorkManager's database constructor survives R8
        run: python3 .shared-guard/.github/scripts/proguard_keep.py . --mode=block
      - name: An AdMob id that resolves to nothing cannot reach a release
        run: python3 .shared-guard/.github/scripts/admob_app_id.py . --mode=block
      - name: Scans
        run: |
          python3 .shared-guard/.github/scripts/store_compliance.py .
          python3 .shared-guard/.github/scripts/seed_ids.py . --mode=block
          python3 .shared-guard/.github/scripts/bank_manifest.py .
          python3 .shared-guard/store-sheet/checks/price_gate.py .
          python3 .shared-guard/.github/scripts/name_gate.py .
          python3 .shared-guard/.github/scripts/zero_seed.py . --mode=audit
          python3 .shared-guard/.github/scripts/empty_state.py . --mode=audit
          python3 .shared-guard/.github/scripts/date_locale.py . --mode=block
          python3 .shared-guard/.github/scripts/tee_pipefail.py . --mode=block
          python3 .shared-guard/.github/scripts/intl_locale_lock.py .
          python3 .shared-guard/.github/scripts/clock_seam.py . --mode=auto
          python3 .shared-guard/.github/scripts/no_manual_release.py .
          python3 .shared-guard/.github/scripts/no_store_submit.py .
          python3 .shared-guard/.github/scripts/signing_guard.py .
          python3 .shared-guard/.github/scripts/release_key_gate.py .
          python3 .shared-guard/checks/qmark_lint.py .
          python3 .shared-guard/.github/scripts/guard_paths.py
          python3 .shared-guard/.github/scripts/seed_reach.py . --mode=block
          python3 .shared-guard/.github/scripts/futurebuilder_in_build.py .
          python3 .shared-guard/.github/scripts/golden_comparator.py .
"""


def selftest():
    fails = []
    tmp = tempfile.mkdtemp()

    def put(name, text):
        p = os.path.join(tmp, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'w', encoding='utf-8').write(text)
        return p

    def expect(label, cond, detail=''):
        if not cond:
            fails.append(f'{label}{": " + detail if detail else ""}')

    # GOOD is hand-written, so it has to name every gate in GATES, and it has
    # drifted: seed_reach.py joined GATES on 24 December (3ed732f) and the
    # fixture was not updated, so this selftest failed on main for a day and
    # every app's "the guard still catches what it is for" step went red with
    # it. Report the fixture by name, so the next person is told which entry is
    # missing instead of reading it as the real workflow being unwired.
    stale = [g for g in GATES
             if not any(g in ln and '--selftest' not in ln
                        for ln in GOOD.splitlines())]
    expect('the selftest fixture names every gate in GATES', not stale,
           'add to GOOD in this file: ' + ', '.join(stale))

    good = put('good/flutter-check.yml', GOOD)
    f, _ = check_workflow(good)
    expect('a fully wired workflow passes', not f, str(f))

    missing_step = GOOD.replace(
        '      - name: The report says what actually ran\n'
        '        run: python3 .shared-guard/.github/scripts/test_truth.py --log /tmp/flutter-test.log\n', '')
    f, _ = check_workflow(put('nostep/flutter-check.yml', missing_step))
    expect('a removed gate step fails', any('test_truth' in x for x in f), str(f))

    no_tee = GOOD.replace('flutter test 2>&1 | tee /tmp/flutter-test.log', 'flutter test')
    f, _ = check_workflow(put('notee/flutter-check.yml', no_tee))
    expect('a reader with no writer fails', any('no step writes it' in x for x in f), str(f))

    no_guard = GOOD.replace('      - uses: actions/checkout@v4\n        with:\n'
                            '          path: .shared-guard\n'
                            '          sparse-checkout: .github/scripts\n', '')
    f, _ = check_workflow(put('noguard/flutter-check.yml', no_guard))
    expect('a missing guard checkout fails', any('checks the guard out' in x for x in f), str(f))

    swallowed = GOOD.replace(
        'run: python3 .shared-guard/.github/scripts/test_truth.py --log /tmp/flutter-test.log',
        'run: python3 .shared-guard/.github/scripts/test_truth.py --log /tmp/flutter-test.log '
        '|| echo "::warning::never mind"')
    f, _ = check_workflow(put('swallowed/flutter-check.yml', swallowed))
    expect('a gate whose exit is swallowed fails', any('swallowed' in x for x in f), str(f))

    only_selftest = GOOD.replace('          python3 .shared-guard/.github/scripts/seed_ids.py . --mode=block\n', '')
    f, _ = check_workflow(put('selftest-only/flutter-check.yml', only_selftest))
    expect('a gate that only self-tests fails', any('only as a selftest' in x for x in f), str(f))

    no_admob_gate = GOOD.replace(
        "      - name: An AdMob id that resolves to nothing cannot reach a release\n"
        "        run: python3 .shared-guard/.github/scripts/admob_app_id.py . --mode=block\n", '')
    f, _ = check_workflow(put('noadmob/flutter-check.yml', no_admob_gate))
    expect('a dropped empty-AdMob-id gate fails by name',
           any('admob_app_id.py' in x for x in f), str(f))

    no_proguard = GOOD.replace(
        "      - name: WorkManager's database constructor survives R8\n"
        "        run: python3 .shared-guard/.github/scripts/proguard_keep.py . --mode=block\n", '')
    f, _ = check_workflow(put('noproguard/flutter-check.yml', no_proguard))
    expect('a dropped launch-crash gate fails by name',
           any('proguard_keep.py' in x for x in f), str(f))

    no_frame_verifier = GOOD.replace(
        '          python3 .shared-guard/checks/verify_check_frames.py . --warn\n', '')
    f, _ = check_workflow(put('noframes/flutter-check.yml', no_frame_verifier))
    expect('a dropped frame verifier fails by name',
           any('verify_check_frames.py' in x for x in f), str(f))

    no_glyph = GOOD.replace(
        '          cp .shared-guard/checks/glyph_coverage_test.dart test/ && flutter test test/glyph_coverage_test.dart\n', '')
    f, _ = check_workflow(put('noglyph/flutter-check.yml', no_glyph))
    expect('a dropped glyph call fails by name',
           any('glyph_coverage_test.dart' in x for x in f), str(f))

    app_ok = os.path.join(tmp, 'app_ok')
    put('app_ok/.github/workflows/check.yml', 'jobs:\n  c:\n    uses: ' + REUSABLE + 'main\n')
    f, _ = check_caller(app_ok)
    expect('an app that calls the workflow passes', not f, str(f))

    app_none = os.path.join(tmp, 'app_none')
    put('app_none/.github/workflows/check.yml', 'jobs:\n  c:\n    steps: []\n')
    f, _ = check_caller(app_none)
    expect('an app with no caller fails', bool(f), str(f))

    if fails:
        for x in fails:
            print(f'::error::gate wiring self-test failed: {x}')
        return 1
    print('gate wiring self-test: a removed step, a reader with no writer, a missing guard '
          'checkout, a selftest-only gate, a gate whose exit is swallowed, a dropped frame '
          'verifier, a dropped glyph call, a dropped launch-crash gate and a missing caller '
          'all go red')
    return 0


def main(argv):
    if '--selftest' in argv:
        return selftest()
    workflow = '.github/workflows/flutter-check.yml'
    app = None
    capture = None
    i = 0
    while i < len(argv):
        if argv[i] == '--workflow' and i + 1 < len(argv):
            workflow = argv[i + 1]; i += 2; continue
        if argv[i] == '--app' and i + 1 < len(argv):
            app = argv[i + 1]; i += 2; continue
        if argv[i] == '--capture-workflow' and i + 1 < len(argv):
            capture = argv[i + 1]; i += 2; continue
        i += 1
    fails, notes = check_workflow(workflow)
    for n in notes:
        print(f'note: {n}')
    if capture:
        text = read(capture)
        if 'test_truth.py' not in text:
            fails.append(f'wiring: {os.path.basename(capture)} does not call the artifact '
                         f'half of test_truth, so a capture that wrote nothing passes')
        elif 'touch /tmp/capture-start' not in text and 'capture-start' not in text:
            fails.append(f'wiring: {os.path.basename(capture)} reads a marker nothing touches')
        else:
            print('note: capture workflow calls the artifact half and marks its own start')
    if app:
        f2, n2 = check_caller(app)
        fails += f2
        for n in n2:
            print(f'note: {n}')
    if not fails:
        print('gate wiring: every gate is wired and reads something real')
        return 0
    for x in fails:
        print(f'::error::{x}')
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
