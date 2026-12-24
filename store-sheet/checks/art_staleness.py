#!/usr/bin/env python3
"""Report repos whose shipped store art is older than the code it depicts.

    python3 art_staleness.py /path/to/repo [...]

A frame carries a claim about the app. Nothing compares that claim to the app,
so art shot before a change keeps publishing the old behaviour - bedtimestories
on 24 December: its captures were committed on the 13th under a commit that put
Arabic-Indic digits in the Arabic UI, the app moved to Latin digits on the 15th,
and every frame kept drawing the digits the app no longer uses.

The comparison is two git dates, so it costs nothing and needs no CI run:
the newest commit touching a shipped-art folder against the newest touching lib/.
Equal dates are not stale - a commit that changes both is one decision.

Exit 1 if any repo is stale, 0 otherwise, 2 on a usage error.
"""
import subprocess
import sys

ART_PATHS = [
    "fastlane/metadata/android",
    "fastlane/screenshots",
    "store/appstore",
    "store/art",
    "store/frames",
    "store/screenshots",
]


def last_commit(root, paths):
    out = subprocess.run(
        ["git", "-C", root, "log", "-1", "--format=%ct %h %ad %s", "--date=short", "--"] + paths,
        capture_output=True, text=True)
    if out.returncode != 0 or not out.stdout.strip():
        return None
    ts, rest = out.stdout.strip().split(" ", 1)
    return int(ts), rest


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    stale = 0
    for root in argv:
        art = last_commit(root, ART_PATHS)
        lib = last_commit(root, ["lib"])
        if art is None or lib is None:
            print("%-28s no art or no lib to compare" % root.rstrip("/").split("/")[-1])
            continue
        name = root.rstrip("/").split("/")[-1]
        if lib[0] > art[0]:
            stale += 1
            print("%-28s STALE  art %s   lib %s" % (name, art[1], lib[1]))
        else:
            print("%-28s ok     art %s" % (name, art[1]))
    print("\n%d of %d stale" % (stale, len(argv)))
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
