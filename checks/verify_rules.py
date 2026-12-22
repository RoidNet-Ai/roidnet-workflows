#!/usr/bin/env python3
"""Fail when any repo's copy of the store-art rules differs from the canonical one.

The rules live in checks/store-art-rules.md in this repo and are copied byte for
byte into each app repo, so that the person cropping a frame finds them next to
that app's own geometry notes instead of in a repo they do not have open. A copy
that drifts is a rule that no longer says what the canonical one says, which is
how the check_frames copies drifted before this verifier existed.

Each repo carries the copy at RULES.md inside whatever directory its set lives
in - store/screenshots/, store/art/, store/artwork/, fastlane/screenshots/, or
store/ itself.

Usage:
  verify_rules.py <repo-root> [<repo-root> ...]
  verify_rules.py --fleet <dir containing app repos>
"""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CANON = os.path.join(HERE, "store-art-rules.md")
# Where a repo's set actually lives, so a repo that keeps its art somewhere else
# does not have to move files to be checkable. Each candidate is a set root that
# may hold the copy.
SET_ROOTS = (
    os.path.join("store", "screenshots"),
    os.path.join("store", "art"),
    os.path.join("store", "artwork"),
    os.path.join("fastlane", "screenshots"),
    "store",
)
RELPATHS = tuple(os.path.join(root, "RULES.md") for root in SET_ROOTS)


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def check_repo(root):
    found = [p for p in (os.path.join(root, r) for r in RELPATHS) if os.path.exists(p)]
    if not found:
        return "missing"
    if len(found) > 1:
        return "two copies"
    if digest(found[0]) == digest(CANON):
        return "ok"
    return "drifted"


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    if argv[0] == "--fleet":
        base = argv[1]
        repos = []
        for name in sorted(os.listdir(base)):
            p = os.path.join(base, name)
            if os.path.isdir(os.path.join(p, "store")):
                repos.append(p)
    else:
        repos = argv
    bad = 0
    for r in repos:
        state = check_repo(r)
        if state != "ok":
            bad += 1
            print("%s %s" % (state.upper(), r))
    print("store-art rule copies: %d repos, %d not identical to the canonical file" % (len(repos), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
