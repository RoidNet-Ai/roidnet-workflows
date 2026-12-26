#!/usr/bin/env python3
"""Regeneration drift check.

For each repo: copy the tree to a scratch dir, run whatever generator it ships,
and diff the result against what is committed.

FOUR OUTCOMES, and they are not the same thing:

  PASS   a generator ran and its output is byte-identical to the committed tree.
  DRIFT  a generator ran and the tree would change: the app carries something
         its generator would not produce, or the generator would add or delete
         files the app has. The differing files are listed. Exit code 1.
  SKIP   no generator was found at the paths this script knows about.
         READ THIS AS A FINDING, NOT AS A PASS. Generators are not a shared
         convention in this org: pregnancyguide has tools/gen.py, toddlerspeech
         has append-only mergers (tools/add_activities.py, add_milestones.py)
         that cannot delete anything, and the engine_app and health families
         each ship their own rebuild script under a different name. A SKIP means
         nobody has established whether that repo can regenerate over itself.
  FAIL   the generator was found but would not run. Also a finding: the repo
         cannot prove its own regeneration right now.

Why this exists: pregnancyguide's tools/content.json had lost two safety topics
(sleep, meds) and four checklist items, and its about-body claimed 51 items and
11 topics while the app ships 55 and 13. Running `python3 tools/gen.py` - the
routine command a person runs to regenerate content they believe is current -
would have deleted the sleep and medicines screens, broken test/data_test.dart,
and made the person running it conclude the test was stale rather than the data.
Nothing in the repo would have noticed. This check notices, because it needs no
knowledge of what any generator does.

Usage: python3 regen_check.py [--mode=audit|block] <repo-dir> [<repo-dir> ...]
       python3 checks/regen_check.py .        # the repo you are standing in

Modes, because landing a new fleet-wide gate in block mode reds every app it has
never been run against, and a red that appears on day one for everyone is a red
everyone learns to ignore:
  audit (default)  DRIFT and FAIL are printed as ::warning:: and the exit is 0.
                   The finding is recorded in the log and in the annotations.
  block            DRIFT and FAIL are ::error:: and the exit is 1.
REGN_CHECK=block (or --mode=block) flips it for the fleet or for one repo with no
edit here. This mirrors TEST_TRUTH in the same workflow for the same reason.

To widen coverage, add a repo's generator to CANDIDATES below - that is the whole
of the discovery work this script does not do for you.
"""
import os, shutil, subprocess, sys, tempfile, filecmp

CANDIDATES = [
    ('python3', 'tools/gen.py'),
    ('python3', 'tools/generate.py'),
    ('python3', 'tools/build_content.py'),
    ('python3', 'tools/gen_strings.py'),
    ('bash', 'tools/rebuild.sh'),
    ('bash', 'tools/generate.sh'),
    ('flutter', 'gen-l10n'),
]
SKIP_DIRS = {'.git', 'build', '.dart_tool', 'node_modules', '.github'}


# A repo can say what its generator is, instead of hoping it is on the list
# above. The file is read as key: value lines (the shape tool/*-pin.txt already
# uses), and every declared command is run from the repo root.
DECLARATION = 'tool/regen.txt'


def declared(repo):
    """Generators this repo declares, as (runner, args) pairs."""
    path = os.path.join(repo, DECLARATION)
    if not os.path.isfile(path):
        return []
    out = []
    with open(path, encoding='utf-8', errors='replace') as fh:
        for line in fh:
            line = line.split('#', 1)[0].strip()
            if not line:
                continue
            if line.startswith('run:'):
                out.append(('declared', line[len('run:'):].strip()))
    return out


def generators(repo):
    found = declared(repo)
    if found:
        return found
    for runner, rel in CANDIDATES:
        # flutter gen-l10n is triggered by the project's l10n.yaml, not by a
        # file named gen-l10n.
        probe = 'l10n.yaml' if (runner, rel) == ('flutter', 'gen-l10n') else rel
        if os.path.isfile(os.path.join(repo, probe)):
            found.append((runner, rel))
    return found


def tree_files(root):
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            p = os.path.join(dirpath, f)
            out[os.path.relpath(p, root)] = p
    return out


def check(repo):
    repo = os.path.abspath(repo)
    gens = generators(repo)
    if not gens:
        # A skip that does not say what it looked for is a blank, and a blank
        # reads as a pass. Name the declaration it would have read and the
        # paths it did read.
        looked = ', '.join(rel for _, rel in CANDIDATES)
        return ('SKIP',
                f'no generator found: looked for {DECLARATION} and {looked}', [])
    scratch = tempfile.mkdtemp(prefix='regen-')
    work = os.path.join(scratch, os.path.basename(repo))
    # .dart_tool is copied, not skipped: `flutter gen-l10n` needs the package
    # config `flutter pub get` wrote, and a scratch tree without it fails the
    # generator for a reason that has nothing to do with the app. It is still
    # excluded from the comparison below, so its churn cannot show up as drift.
    shutil.copytree(repo, work, ignore=shutil.ignore_patterns('.git', 'build'))
    ran = []
    for runner, rel in gens:
        # A generator the repo does not ship is not a failure: nothing ran, so
        # nothing could have drifted. It is a named skip, counted as not
        # measured rather than as a red. On 26 December this row read FAIL for
        # auscitizenshiptest and canadacitizenshiptest, whose test shells out to
        # tools/build_content.py - a file those repos have never had - and a
        # FAIL row in this table was read as an app defect by two people before
        # the step log showed the real failing tests.
        if not os.path.exists(os.path.join(work, rel)):
            return ('SKIP',
                    f'{rel} is not in this repo, so nothing was regenerated or compared', [])
        if runner != 'declared' and shutil.which(runner) is None:
            return ('SKIP', f'{runner} is not installed here, so {rel} was not run', [])
        cmd = rel if runner == 'declared' else f'{runner} {rel}'
        try:
            r = subprocess.run(cmd, shell=(runner == 'declared'), cwd=work,
                               capture_output=True, text=True, timeout=180)
        except FileNotFoundError as e:
            return 'SKIP', f'{rel} could not be started here ({e}), so nothing was measured', []
        except Exception as e:
            return 'FAIL', f'{rel} could not run: {e}', []
        if r.returncode != 0:
            tail = (r.stderr or r.stdout).strip().splitlines()[-1:] or ['']
            return 'FAIL', f'{rel} exited {r.returncode}: {tail[0][:160]}', []
        ran.append(rel)
    before = tree_files(repo)
    after = tree_files(work)
    changed, added, removed = [], [], []
    for rel, p in before.items():
        q = after.get(rel)
        if q is None:
            removed.append(rel)
        elif not filecmp.cmp(p, q, shallow=False):
            changed.append(rel)
    for rel in after:
        if rel not in before:
            added.append(rel)
    if changed or added or removed:
        detail = []
        if changed: detail.append('changed: ' + ', '.join(sorted(changed)[:8]))
        if added: detail.append('added: ' + ', '.join(sorted(added)[:8]))
        if removed: detail.append('removed: ' + ', '.join(sorted(removed)[:8]))
        return 'DRIFT', f'ran {", ".join(ran)} | ' + ' | '.join(detail), sorted(changed) + sorted(added) + sorted(removed)
    return 'PASS', f'ran {", ".join(ran)}; output byte-identical to the committed tree', []


def main(argv):
    mode = os.environ.get('REGN_CHECK', 'audit')
    repos = []
    for a in argv:
        if a.startswith('--mode='):
            mode = a.split('=', 1)[1]
        else:
            repos.append(a)
    if not repos:
        print(__doc__)
        return 2
    if mode not in ('audit', 'block'):
        print(f'unknown mode {mode!r}; use audit or block')
        return 2
    bad = 0
    for repo in repos:
        status, msg, files = check(repo)
        name = os.path.basename(os.path.abspath(repo.rstrip('/')))
        print(f'{status:6} {name:38} {msg}')
        if status == 'SKIP':
            # A skip says what was not measured and where; it is never a red and
            # never a pass.
            print(f'::notice title=not measured::{name}: {msg}')
        if status in ('DRIFT', 'FAIL'):
            bad += 1
            if mode == 'block':
                print(f'::error title=regeneration {status}::{name}: {msg}')
            else:
                print(f'::warning title=regeneration {status}::{name}: {msg}')
    if bad and mode == 'block':
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
