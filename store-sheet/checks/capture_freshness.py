#!/usr/bin/env python3
"""Compare a fresh capture set against the committed one: did the app move?

    python3 capture_freshness.py <fresh-dir> <committed-dir> [...]

The second stage of the staleness question. art_staleness.py compares git dates
and can only point; this compares pixels and can decide. A capture that comes
back byte-identical is evidence the app did not move, which is a clearance; a
date check that stays quiet is only evidence nobody looked.

Exit 0 when every committed capture is reproduced, 1 when any differs or is
missing from the fresh set, 2 on a usage error. Files present only in the fresh
set are reported and do not fail: a lane that gained a screen is not a defect.

One caution, learned on the first run: the "committed" side has to be the set
the lane last produced, not whatever is sitting in a working tree. These folders
are usually gitignored, so a local leftover from an older run reads as a screen
the lane has stopped making - savingscircle had a row_ar.png the current lane
does not capture and has never shipped. A file only on that side is reported
because a lane that silently drops a screen is worth seeing, but check whether
it is debris before treating it as one.
"""
import hashlib
import os
import sys


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv):
    if len(argv) < 2 or len(argv) % 2:
        print(__doc__)
        return 2
    bad = 0
    for i in range(0, len(argv), 2):
        fresh, committed = argv[i], argv[i + 1]
        if not os.path.isdir(fresh) or not os.path.isdir(committed):
            print("%s / %s: not a directory" % (fresh, committed))
            bad += 1
            continue
        names = sorted(n for n in os.listdir(committed) if n.endswith(".png"))
        same = changed = 0
        for n in names:
            a, b = os.path.join(fresh, n), os.path.join(committed, n)
            if not os.path.exists(a):
                print("  MISSING from the fresh set: %s" % n)
                bad += 1
                continue
            if digest(a) == digest(b):
                same += 1
            else:
                changed += 1
                print("  CHANGED: %s" % n)
        extra = sorted(set(os.listdir(fresh)) - set(names))
        extra = [n for n in extra if n.endswith(".png")]
        print("%s: %d identical, %d changed, %d new"
              % (committed, same, changed, len(extra)))
    print("clear" if bad == 0 else "%d capture(s) need a re-render" % bad)
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
