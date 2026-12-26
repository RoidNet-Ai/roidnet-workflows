#!/usr/bin/env python3
"""Fail when a repo's copy of the art-manifest check differs from the canonical one.

test/art_manifest_test.dart is copied into each app repo and each repo RUNS ITS OWN
COPY, so a stale copy silently changes what CI decides. That is not true of the
frame check, which the workflow runs out of the guard checkout - which is why
gate-18 can afford to warn about drift there and this cannot.

The defect this exists for: on 26 December the canonical file here was 654 lines
while every repo that carries it ran 802. "Sync from canonical" would have been a
silent downgrade of sixty repos, and nothing compared the two, so the drift ran in
the direction nobody was looking.

    python3 checks/art_manifest/verify_copy.py --local /path/to/repo
    python3 checks/art_manifest/verify_copy.py --local /path/to/repo --warn
"""
import hashlib
import os
import sys

CANON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "art_manifest_test.dart")
COPY = "test/art_manifest_test.dart"


def digest(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def main(argv):
    warn = "--warn" in argv
    args = [a for a in argv if not a.startswith("--")]
    root = args[0] if args else "."
    if not os.path.exists(CANON):
        print("NOTE no canonical copy beside this script; nothing to compare")
        return 0
    canon = digest(CANON)
    target = os.path.join(root, COPY)
    if not os.path.exists(target):
        print(f"NOTE {COPY} is not in this repo; absence is not drift")
        return 0
    got = digest(target)
    if got == canon:
        print(f"COPY ok {COPY} matches the canonical file ({canon[:12]})")
        return 0
    print(f"COPY DRIFT {COPY} is {got[:12]} but the canonical file is {canon[:12]}."
          f"\n  The repo runs its own copy, so this changes what CI decides."
          f"\n  Replace it with the canonical file, byte for byte: checks/art_manifest/art_manifest_test.dart")
    if warn:
        print("  (warn mode: reported, not failing)")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
