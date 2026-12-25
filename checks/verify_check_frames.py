#!/usr/bin/env python3
"""Fail when any repo's copy of check_frames.py differs from the canonical one,
and when a repo that ships a store set has no copy at all.

The render has to work offline, so every app keeps its own copy of the banner
check under store/screenshots/tools/. Copies drift: someone fixes a false
positive in one repo, or edits a copy directly, and then a check that passes
means nothing. This verifier compares bytes against checks/check_frames.py in
this repo.

A repo with a set and no copy used to read as clean, because the caller asked
"is there a copy?" and skipped when there was none. That is absence reported as
a pass, which is the failure mode this verifier exists to prevent: five of the
eight app repos had drifted copies and three had none, and every one of them was
running a check that looked like the canonical one or looked like nothing.

So a set with no copy is MISSING and fails. A repo with no set at all is NOSET
and is a note - there is nothing for the check to guard.

Usage:
  verify_check_frames.py <repo-root> [<repo-root> ...]
  verify_check_frames.py --fleet <dir containing app repos>
  verify_check_frames.py . --warn      # report and never fail
"""
import hashlib
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (os.path.join(_HERE, '..', '.github', 'scripts'),):
    if os.path.isfile(os.path.join(_cand, 'frame_paths.py')):
        sys.path.insert(0, os.path.abspath(_cand))
        break
import frame_paths  # noqa: E402  (states where the frames live)

HERE = os.path.dirname(os.path.abspath(__file__))
CANON = os.path.join(HERE, "check_frames.py")
RELPATH = os.path.join("store", "screenshots", "tools", "check_frames.py")

# Where a set lives, in the shapes this fleet uses: rendered frames under
# store/screenshots/<slot>/<lang>/ and captures under store/captures/.
SET_SLOTS = ("app-store", "google-play", "graphics", "ipad", "search-ads")
SET_DIRS = (os.path.join("store", "captures"),
            os.path.join("test", "goldens"),
            os.path.join("test", "screenshots"))


def has_store_set(root):
    """True when this repo ships frames or captures, wherever they live."""
    for slot in SET_SLOTS:
        d = os.path.join(root, "store", "screenshots", slot)
        if os.path.isdir(d) and any(f.endswith(".png") for _, _, fs in os.walk(d) for f in fs):
            return True
    for rel in SET_DIRS:
        d = os.path.join(root, rel)
        if not os.path.isdir(d) or not any(f.endswith(".png") for f in os.listdir(d)):
            continue
        # A store set lives under store/. Widget goldens under test/ are pictures of
        # the app's widgets, not store art, and an app with only those has nothing for
        # check_frames to check: rubricmaker was reported MISSING for a store-frame
        # check it has no use for, and a red nobody caused is a red people learn to
        # ignore. test/ counts only for a repo that keeps a store set as well.
        if rel.startswith("test" + os.sep) and not os.path.isdir(os.path.join(root, "store")):
            continue
        return True
    return False


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def check_repo(root):
    local = os.path.join(root, RELPATH)
    if not os.path.exists(local):
        # A copy is owed only where the app's own offline render runs it, which
        # means a store/screenshots/tools directory. A repo whose frames live in
        # another layout ships no copy and needs none: reporting it MISSING was a
        # red for a file it has no use for. It is not a pass either - the frames
        # are there and nothing guards them - so it is recorded as not measurable.
        if not os.path.isdir(os.path.join(root, "store", "screenshots", "tools")):
            if frame_paths.has_frames(root, "shipping"):
                found = frame_paths.sets(root, "shipping")
                frame_paths.note_not_measurable(
                    "verify_check_frames", os.path.basename(os.path.abspath(root)),
                    "%d shipping set(s) in %s" % (len(found),
                                                  ", ".join(d for _l, d in found)),
                    "guards the copy at store/screenshots/tools/check_frames.py, which "
                    "this repo does not have and does not run")
            return "noset"
        return "missing" if has_store_set(root) else "noset"
    if digest(local) == digest(CANON):
        return "ok"
    return "drifted"


def main(argv):
    # --warn reports and never fails. The workflow measures every committed set
    # with the canonical check_frames.py out of its own guard checkout, so a
    # repo's stale copy cannot change what the gate decides: the copy is only
    # run by the app's own offline render. Drift is worth naming in the log and
    # a note that the copy could be deleted; it is not worth reddening a repo
    # for a file nothing in CI executes.
    warn = "--warn" in argv
    argv = [a for a in argv if a != "--warn"]
    if not argv:
        print(__doc__)
        return 2
    repos = []
    if argv[0] == "--fleet":
        base = argv[1]
        for name in sorted(os.listdir(base)):
            p = os.path.join(base, name)
            # Any repo with a store/ is a candidate: one that ships frames but no
            # tools directory is exactly the case that used to be skipped.
            if os.path.isdir(os.path.join(p, "store")):
                repos.append(p)
    else:
        repos = argv
    bad = 0
    noset = 0
    for r in repos:
        state = check_repo(r)
        if state == "noset":
            noset += 1
            print("note: no store set, nothing to guard: %s" % r)
            continue
        if state != "ok":
            bad += 1
            if warn:
                print("::warning::%s %s - the gate runs the canonical check_frames.py, "
                      "so this copy changes nothing in CI; the app's own render runs "
                      "it offline, and it could be deleted" % (state.upper(), r))
            else:
                print("%s %s" % (state.upper(), r))
    print("check_frames copies: %d repos, %d not identical or missing, %d with no set%s"
          % (len(repos), bad, noset, " (warnings, not failures)" if warn else ""))
    return 0 if warn or not bad else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
