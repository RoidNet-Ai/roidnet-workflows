#!/usr/bin/env python3
"""Exit 0 when this repo ships store frames or captures anywhere, 1 when it has none.

The frame-check step fails when the paths it was given do not exist, which is right:
a repo whose frames are somewhere else must not go green because the step looked in
the wrong place. But a repo with no store art at all has nothing to measure, and
failing it for that is a red nobody caused - rubricmaker went red for it this
morning. This is the same set-of-places verify_check_frames.py already knows, so the
two cannot disagree about what a store set is.
"""
import os
import sys

SET_SLOTS = ("app-store", "google-play", "graphics", "ipad", "search-ads")
SET_DIRS = (os.path.join("store", "captures"),
            os.path.join("test", "goldens"),
            os.path.join("test", "screenshots"))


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
    sys.exit(0 if has_store_set(sys.argv[1] if len(sys.argv) > 1 else ".") else 1)
