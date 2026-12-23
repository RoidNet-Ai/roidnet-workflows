# -*- coding: utf-8 -*-
"""Run card_fill over every set a repo has, from the shared check.

    python3 checks/card_fill_gate.py <repo> --mode=audit|block

card_fill itself was a step a person ran by hand before signing a set off. That is
documentation, not a gate: it crashed on nine repos nobody pointed it at and no
workflow anywhere said so. This runs it on every set the repo carries.

audit reports and exits 0; block exits 1 on any failing frame, and also when the
check cannot run at all - a gate that skips is the defect it was meant to catch.
"""
import argparse, os, subprocess, sys

SETS = ("app-store", "google-play", "ipad")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("--mode", default="audit", choices=("audit", "block"))
    a = ap.parse_args()
    repo = os.path.abspath(a.repo)
    here = os.path.dirname(os.path.abspath(__file__))
    checker = os.path.join(here, "card_fill.py")
    root = os.path.join(repo, "store", "screenshots")
    sets = [s for s in SETS if os.path.isdir(os.path.join(root, s))]
    if not sets:
        print("card_fill: no store set in this repo, nothing to measure")
        return 0
    try:
        import numpy  # noqa: F401
    except ImportError:
        msg = "card_fill cannot run here: numpy is not installed, so no frame was measured"
        print(msg)
        if a.mode == "block":
            print("##[error]" + msg)
            return 1
        print("::warning::" + msg)
        return 0
    failed = 0
    measured = 0
    for s in sets:
        r = subprocess.run([sys.executable, checker, "--repo", repo,
                            "--set", os.path.join(root, s)],
                           capture_output=True, text=True)
        out = (r.stdout or "") + (r.stderr or "")
        tail = [l for l in out.strip().splitlines() if l.strip()]
        print("== %s" % s)
        for line in tail[-4:]:
            print("   " + line)
        if r.returncode != 0:
            failed += 1
        else:
            for line in tail:
                if " frame(s)," in line:
                    measured += int(line.split(" frame(s),")[0])
    if failed:
        msg = "card_fill: %d set(s) failed or could not be measured" % failed
        print(msg)
        if a.mode == "block":
            print("##[error]" + msg)
            return 1
        print("::warning::" + msg)
        return 0
    print("card_fill: %d frame(s) measured across %d set(s), none failed" % (measured, len(sets)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
