#!/usr/bin/env python3
"""Fail when any repo's copy of check_frames.py differs from the canonical one.

The render has to work offline, so every app keeps its own copy of the banner
check under store/screenshots/tools/. Copies drift: someone fixes a false
positive in one repo, or edits a copy directly, and then a check that passes
means nothing. This verifier compares bytes against checks/check_frames.py in
this repo.

Usage:
  verify_check_frames.py <repo-root> [<repo-root> ...]
  verify_check_frames.py --fleet <dir containing app repos>
"""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CANON = os.path.join(HERE, "check_frames.py")
RELPATH = os.path.join("store", "screenshots", "tools", "check_frames.py")


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def check_repo(root):
    local = os.path.join(root, RELPATH)
    if not os.path.exists(local):
        return "missing"
    if digest(local) == digest(CANON):
        return "ok"
    return "drifted"


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    repos = []
    if argv[0] == "--fleet":
        base = argv[1]
        for name in sorted(os.listdir(base)):
            p = os.path.join(base, name)
            if os.path.isdir(os.path.join(p, "store", "screenshots", "tools")):
                repos.append(p)
    else:
        repos = argv
    bad = 0
    for r in repos:
        state = check_repo(r)
        if state != "ok":
            bad += 1
            print("%s %s" % (state.upper(), r))
    print("check_frames copies: %d repos, %d not identical to the canonical file" % (len(repos), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
