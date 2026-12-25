#!/usr/bin/env python3
"""Exit 0 when this repo ships store frames or captures anywhere, 1 when it has none.

The frame-check step fails when the paths it was given do not exist, which is right:
a repo whose frames are somewhere else must not go green because the step looked in
the wrong place. But a repo with no store art at all has nothing to measure, and
failing it for that is a red nobody caused - rubricmaker went red for it this
morning. This is the same set-of-places verify_check_frames.py already knows, so the
two cannot disagree about what a store set is.
"""
import glob
import os
import sys

SET_SLOTS = ("app-store", "google-play", "graphics", "ipad", "search-ads")
SET_DIRS = (os.path.join("store", "captures"),
            os.path.join("test", "goldens"),
            os.path.join("test", "screenshots"))


# Where committed store frames actually live in this fleet. The slots are what the
# frame check has always known; the rest are the layouts twenty-two repos were
# using while the check looked only at store/screenshots and measured nothing.
# Captures and widget goldens are deliberately absent: they are not store art, and
# measuring them would red a repo for a picture it never ships.
FRAME_ROOTS = (os.path.join("store", "screenshots"),
               os.path.join("store", "frames"),
               os.path.join("store", "art"),
               os.path.join("store", "artwork"),
               os.path.join("store", "apple"),
               os.path.join("fastlane", "screenshots"))

# The Play layout carries a language segment, so it cannot be a fixed path: the
# frames live at fastlane/metadata/android/<lang>/images/phoneScreenshots. On 25
# December this was the difference between 29 public repos with a store set and
# 42: 1,163 shopper-visible frames across 42 public repos were outside every frame
# gate, not because anyone decided they should be, but because a path in a list
# was wrong and the check reported the absence as clean.
FRAME_GLOBS = (os.path.join("fastlane", "metadata", "*", "images",
                            "phoneScreenshots"),
               os.path.join("fastlane", "metadata", "*", "*", "images",
                            "phoneScreenshots"))


def _pngs(path):
    for _root, _dirs, names in os.walk(path):
        if any(n.lower().endswith(".png") for n in names):
            return True
    return False


def frame_dirs(root):
    """Every directory under root that holds committed frames, outermost first.

    A parent that carries frames wins over its children, so store/screenshots is
    emitted once rather than once per slot: check_frames walks a tree, and handing
    it both a parent and its child would count every frame twice.
    """
    found = []
    candidates = [os.path.join(root, rel) for rel in FRAME_ROOTS]
    for pattern in FRAME_GLOBS:
        candidates += sorted(glob.glob(os.path.join(root, pattern)))
    for d in candidates:
        if not os.path.isdir(d) or not _pngs(d):
            continue
        if any(d == p or d.startswith(p + os.sep) for p in found):
            continue
        found = [p for p in found if not p.startswith(d + os.sep)]
        found.append(d)
    return found


def has_store_set(root):
    for slot in SET_SLOTS:
        d = os.path.join(root, "store", "screenshots", slot)
        if os.path.isdir(d) and any(f.endswith(".png") for _, _, fs in os.walk(d) for f in fs):
            return True
    for rel in SET_DIRS:
        d = os.path.join(root, rel)
        if not os.path.isdir(d) or not any(f.endswith(".png") for f in os.listdir(d)):
            continue
        if rel.startswith("test" + os.sep) and not os.path.isdir(os.path.join(root, "store")):
            continue
        return True
    return False


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--dirs"]
    root = args[0] if args else "."
    if "--dirs" in sys.argv[1:]:
        # The frame-check step measures these instead of assuming store/screenshots.
        for d in frame_dirs(root):
            print(d)
        sys.exit(0)
    sys.exit(0 if has_store_set(root) else 1)
