#!/usr/bin/env python3
"""Every committed store frame says which capture it was drawn from.

A set's locale is a promise about what is inside the phone. bedtimestories'
en-US Apple set was English headlines over an Arabic home screen, because the
app's own composer fell back to test/screenshots/ar when the locale's captures
were missing. Nothing recorded that, so nothing could catch it.

The composer now writes store/frames_provenance.json as it draws: for each
frame, the set it went into, the capture it was drawn from and that capture's
locale. This reads it back and compares the two facts - what the set claims and
what the frame was drawn from.

    python3 frame_provenance.py <app-root> [...]

Exit status is 1 when a frame's capture locale contradicts its set, when a
committed frame has no record, or when a set exists with no provenance at all.
"""
from __future__ import annotations

import glob
import json
import os
import sys

PROV = os.path.join('store', 'frames_provenance.json')


def sets_on_disk(root):
    out = set()
    for p in glob.glob(os.path.join(root, 'fastlane/screenshots/*/designed*/*.png')):
        out.add(os.path.relpath(os.path.dirname(p), root))
    for p in glob.glob(os.path.join(root,
                                    'fastlane/metadata/android/*/images/phoneScreenshots/*.png')):
        out.add(os.path.relpath(os.path.dirname(p), root))
    return out


def check(root):
    problems, warnings = [], []
    path = os.path.join(root, PROV)
    if not os.path.exists(path):
        on_disk = sets_on_disk(root)
        if on_disk:
            problems.append(
                f'no {PROV} but {len(on_disk)} frame sets exist on disk: nothing '
                f'here can say which capture any of them was drawn from')
        return problems, warnings
    try:
        data = json.load(open(path, encoding='utf-8'))
    except Exception as e:
        return [f'{PROV} is not readable JSON ({e})'], warnings
    frames = data.get('frames') or []
    if not frames:
        return [f'{PROV} records no frames'], warnings

    # Four states, split by what they mean rather than treated alike.
    #
    # Contradiction is a defect: the record says the frame was drawn from
    # another locale's capture, or the capture itself says it was taken in a
    # language the set is not. Those are failures from the first day.
    #
    # Ignorance is not a defect: nobody recorded the capture's locale, and the
    # frame may well be right. Those are warnings with a count, so the
    # migration is measurable instead of invisible - and so the gate does not
    # arrive as a fleet-wide red on the day it lands.
    for r in frames:
        loc = r.get('set_locale', '')
        cap = r.get('capture_locale', '')
        if r.get('fallback'):
            problems.append(
                f"set {r.get('set')} frame {r.get('frame')}: drawn from "
                f"{r.get('capture_file')} which is {cap}, but the set is {loc}")
            continue
        if not cap:
            problems.append(
                f"set {r.get('set')} frame {r.get('frame')}: the capture's "
                f"locale is not recorded ({r.get('capture_file')})")
            continue
        # The path is a claim. The sidecar the capture step writes is the fact.
        sidecar = os.path.join(root, (r.get('capture_file') or '') + '.locale.json')
        fact = None
        if os.path.exists(sidecar):
            try:
                fact = (json.load(open(sidecar, encoding='utf-8')).get('locale')
                        or '').strip()
            except Exception:
                fact = ''
        if fact is None:
            warnings.append(
                f"set {r.get('set')} frame {r.get('frame')}: no locale sidecar "
                f"beside {r.get('capture_file')}, so which locale that capture "
                f"was taken in cannot be told")
            continue
        if not fact:
            warnings.append(
                f"set {r.get('set')} frame {r.get('frame')}: the sidecar for "
                f"{r.get('capture_file')} records no locale (source unknown)")
            continue
        if fact[:2].lower() != loc[:2].lower():
            problems.append(
                f"set {r.get('set')} frame {r.get('frame')}: the capture was "
                f"taken in {fact}, but the set is {loc}")
            continue
        if fact[:2].lower() != cap[:2].lower():
            problems.append(
                f"set {r.get('set')} frame {r.get('frame')}: "
                f"{r.get('capture_file')} sits under {cap} but was taken in "
                f"{fact} - the path is a claim the capture contradicts")

    recorded = {(r.get('set'), int(r.get('frame', 0))) for r in frames}
    for s in sorted(sets_on_disk(root)):
        on_disk = {int(os.path.basename(p)[:2])
                   for p in glob.glob(os.path.join(root, s, '*.png'))
                   if os.path.basename(p)[:2].isdigit()}
        missing = sorted(on_disk - {f for (st, f) in recorded if st == s})
        if missing:
            problems.append(f'set {s}: frames {missing} are committed with no '
                            f'provenance record')
    return problems, warnings


def main(argv):
    bad = 0
    for root in argv[1:]:
        problems, warnings = check(root)
        print(f'== {os.path.basename(root.rstrip("/"))}')
        for p in problems:
            print(f'  RED {p}')
        for w in warnings:
            print(f'  WARN {w}')
        print(f'  {len(problems)} problems, {len(warnings)} warnings '
              f'(captures with no recorded locale: a migration, not a failure)')
        bad += len(problems)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
