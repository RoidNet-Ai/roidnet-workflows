#!/usr/bin/env python3
"""Fail when a frame gate stops measuring.

The class this guards, in the shape it took on 26 December 2026: the store-art
lane's frame gate built its frame list from one config key, ten of fourteen repos
declared the art under other keys, and it printed "checked 0 frames" as a clean
line on a repo with 24 committed frames. A gate that cannot find its input
reports the absence as a pass.

One repo cannot catch this: in a single repo a zero count is often the truth -
asvabprep's 18 "store" frames live under store/raw-captures-en-ar, a raw capture
directory rather than a shipping set, and "no store set" is correct there. The
comparison only means anything across the fleet, and only over time: a gate that
measured N frames last week and measures 0 this week, on the same frames, has
stopped seeing.

So this keeps a baseline, one line per repo per gate, and fails when a count
falls to zero or by more than half while the frames on disk are unchanged.

    frame_count_baseline.py --clones DIR [--update] [--json]
    frame_count_baseline.py --selftest

Exit 0 when every count held, 1 when one dropped, 2 when the baseline is missing.
"""
import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
BASELINE = os.path.join(HERE, 'frame_count_baseline.json')

# gate id, script, how its workflow step calls it, and the regex that yields the count
GATES = [
    ('gate-21', 'checks/check_frames.py', ['{repo}'],
     re.compile(r'store-frame check \[all\]: (\d+) files')),
    ('gate-23', 'checks/check_currency.py', 'sets',
     re.compile(r'currency: (\d+) screen\(s\) compared')),
]


def frames_on_disk(repo):
    n = 0
    for base, dirs, names in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in ('.git', 'build', 'android', 'ios', 'web', 'linux', 'macos', 'windows')]
        n += sum(1 for f in names if f.endswith('.png') and '/store/' in os.path.join(base, f) + '/')
    return n


def sets_for(repo):
    r = subprocess.run([sys.executable, os.path.join(ROOT, '.github/scripts/has_store_set.py'),
                        repo, '--dirs'], capture_output=True, text=True)
    return [d for d in (r.stdout or '').split() if d]


def measure(repo):
    out = {}
    for gate, script, how, rx in GATES:
        if how == 'sets':
            sets = sets_for(repo)
            if not sets:
                out[gate] = 0
                continue
            best = 0
            for d in sets:
                r = subprocess.run([sys.executable, os.path.join(ROOT, script), d],
                                   capture_output=True, text=True, timeout=600)
                m = rx.search(r.stdout or '')
                if m:
                    best += int(m.group(1))
            out[gate] = best
        else:
            r = subprocess.run([sys.executable, os.path.join(ROOT, script), repo],
                               capture_output=True, text=True, timeout=600)
            m = rx.search(r.stdout or '')
            out[gate] = int(m.group(1)) if m else 0
    return out


def judge(baseline, now, frames_now, frames_before):
    """[(repo, gate, before, after, why)] for every count that fell while the frames did not."""
    bad = []
    for repo, gates in baseline.items():
        if repo not in now:
            continue
        same_frames = frames_now.get(repo) == frames_before.get(repo)
        for gate, before in gates.items():
            after = now[repo].get(gate, 0)
            if not same_frames:
                continue
            if before > 0 and (after == 0 or after < before / 2):
                bad.append((repo, gate, before, after,
                            'the frames on disk are unchanged (%d)' % frames_now.get(repo, 0)))
    return bad


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument('--clones')
    ap.add_argument('--update', action='store_true')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args(argv)

    if a.selftest:
        base = {'r': {'gate-21': 10}}
        now = {'r': {'gate-21': 0}}
        same = judge(base, now, {'r': 5}, {'r': 5})
        moved = judge(base, now, {'r': 5}, {'r': 4})
        half = judge({'r': {'gate-21': 10}}, {'r': {'gate-21': 4}}, {'r': 5}, {'r': 5})
        ok = (len(same) == 1 and not moved and len(half) == 1)
        print('frame count baseline selftest: %s' % ('ok' if ok else 'FAILED'))
        return 0 if ok else 1

    if not a.clones:
        ap.print_usage()
        return 2
    repos = sorted(d for d in os.listdir(a.clones) if os.path.isdir(os.path.join(a.clones, d)))
    now, frames = {}, {}
    for r in repos:
        path = os.path.join(a.clones, r)
        frames[r] = frames_on_disk(path)
        now[r] = measure(path)
    if a.update or not os.path.exists(BASELINE):
        payload = {'frames': frames, 'counts': now}
        open(BASELINE, 'w').write(json.dumps(payload, indent=2, sort_keys=True) + '\n')
        print('baseline written: %d repo(s)' % len(now))
        return 0
    old = json.load(open(BASELINE))
    bad = judge(old.get('counts', {}), now, frames, old.get('frames', {}))
    if a.json:
        print(json.dumps({'dropped': bad}, indent=2))
    for repo, gate, before, after, why in bad:
        print('FRAME COUNT DROPPED: %s %s measured %d, now %d, and %s'
              % (repo, gate, before, after, why))
    print('frame counts: %d repo(s), %d dropped' % (len(now), len(bad)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
