#!/usr/bin/env python3
"""Flag a vendored font that is a variable face whose default is not its name.

A file called Nunito-Bold.ttf that is a variable font defaults to ExtraLight
when something loads it by path, so a compositor draws a hairline headline
while the app, which declares weight 700 in pubspec, looks right. The defect
looks like a design choice, which is why it survives review.

Usage:
  variable_fonts.py PATH...        report every such face under these roots
  variable_fonts.py --selftest [PATH...]   prove the detector on a variable
                                   face found under these roots (needs one)

Exit 1 when something is found, so it can be wired into a lane.
"""
import os
import sys

from PIL import ImageFont

EXPECTED = {"regular": 400, "medium": 500, "semibold": 600, "bold": 700,
            "extrabold": 800, "black": 900, "heavy": 900, "light": 300}


def expected_weight(path):
    stem = os.path.splitext(os.path.basename(path))[0].lower().replace("-", "").replace("_", "")
    best = None
    for name, weight in EXPECTED.items():
        if stem.endswith(name):
            if best is None or len(name) > len(best[0]):
                best = (name, weight)
    return best[1] if best else None


def weight_axis_default(font):
    try:
        axes = font.get_variation_axes()
    except Exception:
        return None
    for axis in axes:
        name = axis["name"]
        if isinstance(name, bytes):
            name = name.decode("utf-8", "ignore")
        if name == "Weight":
            return axis.get("default")
    return None


def check(paths):
    found = []
    for root in paths:
        for base, _dirs, files in os.walk(root):
            for name in sorted(files):
                if not name.lower().endswith((".ttf", ".otf")):
                    continue
                full = os.path.join(base, name)
                want = expected_weight(full)
                if want is None:
                    continue
                try:
                    font = ImageFont.truetype(full, 24)
                except Exception:
                    continue
                default = weight_axis_default(font)
                if default is None:
                    continue
                if abs(float(default) - want) > 1:
                    found.append((full, want, default))
    return found


def selftest(roots=None):
    import tempfile

    roots = roots or ("assets/fonts", os.path.join("..", "assets", "fonts"))
    src = None
    for root in roots:
        for base, _dirs, files in os.walk(root):
            for name in files:
                if name.lower().endswith(".ttf"):
                    f = ImageFont.truetype(os.path.join(base, name), 24)
                    if weight_axis_default(f) is not None:
                        src = os.path.join(base, name)
                        break
            if src:
                break
        if src:
            break
    if not src:
        print("selftest skipped: no variable face in this checkout")
        return 0
    tmp = tempfile.mkdtemp()
    dst = os.path.join(tmp, "Test-Bold.ttf")
    import shutil
    shutil.copyfile(src, dst)
    hits = check([tmp])
    if not hits:
        print("selftest FAILED: a variable face named -Bold did not get flagged")
        return 1
    print("selftest ok: %s flagged (wants %s, default %s)" % hits[0])
    return 0


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    if argv[0] == "--selftest":
        return selftest(argv[1:] or None)
    hits = check(argv)
    for path, want, default in hits:
        print("%s\twanted %s\tdefault %s" % (path, want, default))
    if hits:
        print("%d variable face(s) whose default is not their name" % len(hits))
        return 1
    print("no variable face defaults to the wrong weight")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
