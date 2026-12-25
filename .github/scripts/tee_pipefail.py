#!/usr/bin/env python3
"""Find a `| tee` step whose exit status is tee's, not the command's.

A step that runs `flutter test 2>&1 | tee log` reports tee's status. GitHub's
default shell for `run` is `bash -e {0}`, with no pipefail, so tee succeeds
whenever it can write and the step is green whatever the test did. That is how
a fleet of tee steps reported success for a month while the log underneath them
said the tests had failed.

The fix is `set -o pipefail` in the same run block, never `|| true`. It has to
come before the tee line: pipefail set after the pipeline does nothing for it,
so that shape is an offender too.

The line that keeps this honest: a piped `echo` or `printf` is a message, and
`echo x | sudo tee /etc/...` is a file write. Neither swallows a command's
status, because there is no command in the pipeline to swallow. They are
counted separately as informational writes rather than reported, because
"fixing" correct code to satisfy a scanner is how a fleet learns to ignore
scanners. The same applies to a build whose status is captured into `$rc`
before the pipe and checked after it.

This reads workflow YAML by step rather than by line: a line-based pass splits
multi-line `run:` blocks and splits substitutions, and both inflate the count.

Usage:
    tee_pipefail.py [ROOT...]
    tee_pipefail.py --selftest
    tee_pipefail.py . --mode=audit
"""
import glob
import os
import re
import sys
import tempfile

import yaml

TEE = re.compile(r'\|\s*tee\b')
PIPEFAIL = re.compile(r'set\s+-[a-z]*o\s+pipefail|set\s+-o\s+pipefail|shell:\s*bash.*-o pipefail')
WRITE_ONLY = re.compile(r'^\s*(echo|printf|cat\s*<<|base64)\b.*\|\s*(sudo\s+)?tee\b')


def steps_of(path):
    try:
        with open(path, encoding='utf-8', errors='replace') as fh:
            doc = yaml.safe_load(fh)
    except Exception as exc:  # noqa: BLE001
        return None, str(exc)
    if not isinstance(doc, dict):
        return None, 'not a mapping'
    out = []
    jobs = doc.get('jobs') or {}
    if not isinstance(jobs, dict):
        return out, None
    for jname, job in jobs.items():
        if not isinstance(job, dict):
            continue
        for i, step in enumerate(job.get('steps') or []):
            if not isinstance(step, dict):
                continue
            run = step.get('run')
            if not isinstance(run, str):
                continue
            out.append((jname, i, step.get('name') or f'step {i + 1}', run))
    return out, None


def scan(root):
    offenders, clean, writes, unparsed = [], 0, [], []
    for path in sorted(glob.glob(os.path.join(root, '.github', 'workflows', '*.yml')) +
                       glob.glob(os.path.join(root, '.github', 'workflows', '*.yaml'))):
        steps, err = steps_of(path)
        if steps is None:
            unparsed.append((path, err))
            continue
        for jname, i, name, run in steps:
            lines = run.split('\n')
            tee_lines = [n for n, ln in enumerate(lines) if TEE.search(ln)]
            if not tee_lines:
                continue
            real = [n for n in tee_lines if not WRITE_ONLY.search(lines[n])]
            if not real:
                writes.append((path, jname, name))
                continue
            # pipefail has to come before the pipeline it governs: set after it,
            # it does nothing for that line, which is why this reads the head of
            # the block rather than the whole of it.
            uncovered = [n for n in real
                         if not PIPEFAIL.search('\n'.join(lines[:n]))]
            if uncovered:
                offenders.append((path, jname, name,
                                  [lines[n].strip() for n in uncovered]))
            else:
                clean += 1
    return offenders, clean, writes, unparsed


# --- self-test -------------------------------------------------------------

BAD = """jobs:
  build:
    steps:
      - name: Run the tests
        run: |
          flutter test 2>&1 | tee /tmp/flutter-test.log
"""
GOOD = """jobs:
  build:
    steps:
      - name: Run the tests
        run: |
          set -o pipefail
          flutter test 2>&1 | tee /tmp/flutter-test.log
"""
LATE = """jobs:
  build:
    steps:
      - name: Run the tests
        run: |
          flutter test 2>&1 | tee /tmp/flutter-test.log
          set -o pipefail
"""
INFO = """jobs:
  build:
    steps:
      - name: Say how the build went
        run: |
          set +e
          flutter build apk --release > build.log 2>&1
          rc=$?
          set -e
          echo "flutter build apk exit=$rc" | tee -a build.log
          if [ $rc -ne 0 ]; then exit 1; fi
"""
SUDO = """jobs:
  build:
    steps:
      - name: Point the resolver at the mirror
        run: echo "nameserver 1.1.1.1" | sudo tee /etc/resolv.conf
"""
MIXED = """jobs:
  build:
    steps:
      - name: Run the tests
        run: |
          set -o pipefail
          flutter test 2>&1 | tee /tmp/flutter-test.log
      - name: Build the APK
        run: flutter build apk 2>&1 | tee /tmp/build.log
"""


def build(base, text, name='.github/workflows/ci.yml'):
    path = os.path.join(base, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)


def selftest():
    fails = []

    def run(text):
        with tempfile.TemporaryDirectory() as tmp:
            build(tmp, text)
            return scan(tmp)

    off, clean, _w, _u = run(BAD)
    if not off:
        fails.append('NOT CAUGHT: a tee step with no pipefail')
    if clean:
        fails.append('the bad workflow was also counted clean')
    if off and 'Run the tests' not in off[0][2]:
        fails.append(f'the offender was not named by its step: {off[0][2]}')

    off, clean, _w, _u = run(GOOD)
    if off:
        fails.append(f'a tee step with pipefail was flagged: {off}')
    if clean != 1:
        fails.append('a tee step with pipefail was not counted')

    off, _c, _w, _u = run(LATE)
    if not off:
        fails.append('NOT CAUGHT: pipefail set after the pipeline, which does nothing for it')

    off, _c, writes, _u = run(INFO)
    if off:
        fails.append(f'an echo of an exit code that is checked after the pipe was flagged: {off}')
    if len(writes) != 1:
        fails.append('an informational tee was not counted separately')

    off, _c, _w, _u = run(SUDO)
    if off:
        fails.append(f'a privileged file write was flagged: {off}')

    off, clean, _w, _u = run(MIXED)
    if len(off) != 1 or 'Build the APK' not in off[0][2]:
        fails.append(f'the bad step in a mixed workflow was not the one named: {off}')

    if fails:
        for f in fails:
            print(f'::error::tee pipefail self-test failed: {f}')
        return 1
    print('tee pipefail self-test: a tee step with no pipefail is caught and named, pipefail set '
          'after the pipeline is caught, and a piped echo, a privileged file write and a step '
          'that already sets pipefail are not')
    return 0


def main(argv):
    if '--selftest' in argv:
        return selftest()
    mode = 'block'
    for a in argv:
        if a.startswith('--mode='):
            mode = a.split('=', 1)[1]
    roots = [a for a in argv if not a.startswith('-')] or ['.']
    offenders, clean, writes, unparsed = [], 0, [], []
    for root in roots:
        off, c, w, u = scan(root)
        offenders += off
        clean += c
        writes += w
        unparsed += u
    for path, err in unparsed:
        print(f'note: could not parse {path}: {err}')
    for path, jname, name, lines in offenders:
        for ln in lines:
            print(f'::{"error" if mode == "block" else "warning"} file={path}::'
                  f'{jname} / {name}: {ln}')
    if not offenders:
        print(f'tee pipefail: every piped step reports its own command '
              f'({clean} with pipefail, {len(writes)} informational writes)')
        return 0
    print(f'tee pipefail: {len(offenders)} step(s) report tee\'s status instead of the command\'s')
    return 1 if mode == 'block' else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
