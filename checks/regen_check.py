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

Usage: python3 regen_check.py <repo-dir> [<repo-dir> ...]
Exit code 0 when every repo is PASS or SKIP, 1 when any repo DRIFTs or FAILs.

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


def generators(repo):
    found = []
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
        return 'SKIP', 'no generator found', []
    scratch = tempfile.mkdtemp(prefix='regen-')
    work = os.path.join(scratch, os.path.basename(repo))
    shutil.copytree(repo, work, ignore=shutil.ignore_patterns(*SKIP_DIRS))
    ran = []
    for runner, rel in gens:
        try:
            r = subprocess.run([runner, rel], cwd=work, capture_output=True,
                               text=True, timeout=180)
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
    if not argv:
        print(__doc__)
        return 2
    bad = 0
    for repo in argv:
        status, msg, files = check(repo)
        print(f'{status:6} {os.path.basename(repo.rstrip("/")):38} {msg}')
        if status in ('DRIFT', 'FAIL'):
            bad += 1
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
