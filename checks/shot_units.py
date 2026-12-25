#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Two invariants every store-shot port must hold, checked across the fleet.

1. THE LOCALE IS A LANGUAGE, THE PREFIX IS A FILE NAME.

   The capture loop builds a file prefix - 'ar', 'ar_tablet', 'home_ar_tablet' -
   and it is tempting to hand that same string to the app as its locale. It is
   not a locale. kneerehab did exactly that: `final lang = (arabic ? 'ar' : 'en')
   + layout.suffix` fed both `File('${captureDir()}/${lang}_$name.png')` and
   `locale: Locale(lang)`, so every Arabic tablet capture drew an English screen
   inside an RTL layout. Nothing failed. The run was green and the picture was
   wrong, and a frame like that reads as a broken translation in an app that has
   none.

   The ports do not share a helper: six separate Dart capture tests, each with
   its own boot function. So the rule is enforced here instead of in a shared
   function - any file that builds a string out of a language literal and
   something else, and then uses that string in a locale position, fails.

2. AN OFFSET'S UNIT IS THE MECHANISM THAT APPLIES IT.

   Two apps, two units, one name:
     - kneerehab crops the capture with PIL, so its offset is a ROW of the
       2064 px wide capture and is used as measured.
     - ibsdiary shifts the screen in CSS inside a scaled card, so its offset is
       a LOGICAL PIXEL of the profile's screen width - half the capture row at
       ratio 2.0 - and had to be halved.
   set_config.py must say which, in OFFSET_UNIT, and render.py must apply the
   offset the way that unit says: a capture row goes through a crop, a logical
   pixel goes through a CSS shift. The declaration and the mechanism are checked
   against each other, so a number measured in one unit cannot be pasted into the
   other.

Run:  python3 shot_units.py <repo-dir> [<repo-dir> ...]
      python3 shot_units.py --root /path/to/clones
Exit 1 on any failure, 2 on a repo it could not read.
"""
import glob
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (os.path.join(_HERE, '..', '.github', 'scripts'),):
    if os.path.isfile(os.path.join(_cand, 'frame_paths.py')):
        sys.path.insert(0, os.path.abspath(_cand))
        break
import frame_paths  # noqa: E402  (states where the frames live)

LANG_LITERAL = re.compile(r"'(ar|en)'")
ASSIGN = re.compile(r"^\s*(?:final\s+|const\s+|var\s+|String\s+)?([A-Za-z_]\w*)\s*=\s*(.+?);\s*$")
SHOT_TEST = re.compile(r"(shot|screenshot|capture)", re.I)
UNITS = ("capture_row", "logical_px")


def test_files(repo):
    tdir = os.path.join(repo, "test")
    if not os.path.isdir(tdir):
        return []
    out = []
    for root, _dirs, files in os.walk(tdir):
        for f in files:
            if f.endswith(".dart") and SHOT_TEST.search(f):
                out.append(os.path.join(root, f))
    return sorted(out)


def check_locale(path):
    """A value built from a language literal plus anything else may not be a locale."""
    text = open(path, encoding="utf-8", errors="replace").read()
    lines = text.splitlines()
    prefixed = {}
    for i, line in enumerate(lines, 1):
        m = ASSIGN.match(line)
        if not m:
            continue
        name, rhs = m.group(1), m.group(2)
        if "+" in rhs and LANG_LITERAL.search(rhs) and not rhs.strip().startswith("'"):
            prefixed[name] = i
    if not prefixed:
        return []
    problems = []
    for i, line in enumerate(lines, 1):
        for name, decl in prefixed.items():
            if not re.search(r"\b%s\b" % re.escape(name), line):
                continue
            in_locale = re.search(r"Locale\(\s*%s\b" % re.escape(name), line) or \
                        re.search(r"'locale'\s*:\s*%s\b" % re.escape(name), line)
            if in_locale:
                problems.append(
                    "%s:%d: %s is a file prefix built at line %d and is passed as a "
                    "locale. The app falls back to its default language while the "
                    "direction stays, so the frame is one language's words in the "
                    "other's layout." % (os.path.basename(path), i, name, decl))
    return problems


def check_unit(repo):
    tools = os.path.join(repo, "store", "screenshots", "tools")
    cfgp = os.path.join(tools, "set_config.py")
    rndp = os.path.join(tools, "render.py")
    if not (os.path.exists(cfgp) and os.path.exists(rndp)):
        return []
    cfg = open(cfgp, encoding="utf-8", errors="replace").read()
    rnd = open(rndp, encoding="utf-8", errors="replace").read()
    m = re.search(r"^OFFSET_UNIT\s*=\s*(.+)$", cfg, re.M)
    if not m:
        return ["set_config.py: no OFFSET_UNIT. Say whether the offsets are capture "
                "rows (the frame crops the capture) or logical px (the card shifts the "
                "screen in CSS); they differ by the capture's ratio."]
    rhs = m.group(1).strip()
    if rhs.startswith("{"):
        # one unit per profile, where the two profiles apply the offset differently
        declared = re.findall(r":\s*['\"]([a-z_]+)['\"]", rhs)
    else:
        declared = re.findall(r"['\"]([a-z_]+)['\"]", rhs)
    units = [u for u in declared if u in UNITS]
    if not units or len(units) != len(declared):
        return ["set_config.py: OFFSET_UNIT is %r; the two units in use are %s."
                % (m.group(1).strip(), " and ".join(UNITS))]
    problems = []
    crops = ".crop(" in rnd
    css = re.search(r"margin-top\s*:\s*-", rnd) is not None or "translateY(-" in rnd
    if "capture_row" in units and not crops:
        problems.append("render.py declares capture_row offsets but never crops the "
                        "capture; a row means nothing to a CSS shift.")
    if "logical_px" in units and not css:
        problems.append("render.py declares logical_px offsets but never shifts in "
                        "CSS; a logical pixel means nothing to a PIL crop.")
    if crops and css and not ({"capture_row", "logical_px"} <= set(units)):
        problems.append("render.py both crops the capture and shifts in CSS, so one "
                        "OFFSET_UNIT cannot describe both. Name the unit per profile.")
    return ["render.py: " + p for p in problems]


# The App Store iPad slot, 13-inch. A capture that will be composed into this card
# must be this shape.
IPAD = (2064, 2752)
PHONE_SLOTS = ((1320, 2868), (1290, 2796), (1242, 2688), (1170, 2532))


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(26)
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    import struct
    return struct.unpack(">II", head[16:24])


def check_canvas(repo):
    """A capture's shape has to be the shape of the card it is composed into.

    kneerehab's tablet pass took the phone's 844 dp height and widened it to 1032,
    so every tablet capture came out 2064 x 1688 - a landscape shape. Dropped into
    the 2064 x 2752 iPad card it is the app the size of a postage stamp with the
    gradient showing under it, and it passes every check that looks at the composed
    frame rather than at the capture's aspect.
    """
    import glob
    problems = []
    caps = sorted(glob.glob(os.path.join(repo, "store", "captures", "*tablet*.png")))
    sizes = {}
    for c in caps:
        sz = png_size(c)
        if not sz:
            problems.append("%s: not a readable PNG" % os.path.basename(c))
            continue
        sizes.setdefault(sz, []).append(os.path.basename(c))
    for (w, h), files in sizes.items():
        if w >= h:
            problems.append("store/captures: %d tablet capture(s) are landscape (%dx%d), "
                            "and the iPad card is portrait %dx%d. First: %s"
                            % (len(files), w, h, IPAD[0], IPAD[1], files[0]))
        elif abs(w / h - IPAD[0] / IPAD[1]) > 0.02:
            problems.append("store/captures: tablet captures are %dx%d, aspect %.3f, "
                            "and the iPad card is %dx%d, aspect %.3f. First: %s"
                            % (w, h, w / h, IPAD[0], IPAD[1], IPAD[0] / IPAD[1], files[0]))
    if len(sizes) > 1:
        problems.append("store/captures: the tablet captures are not one shape: %s"
                        % ", ".join("%dx%d" % k for k in sorted(sizes)))
    for f in sorted(glob.glob(os.path.join(repo, "store", "screenshots", "ipad", "*", "*.png"))):
        sz = png_size(f)
        if sz and sz != IPAD:
            problems.append("%s: an iPad frame is %dx%d; the slot is %dx%d"
                            % (os.path.relpath(f, repo), sz[0], sz[1], IPAD[0], IPAD[1]))
            break
    return problems


def check(repo):
    problems = []
    files = test_files(repo)
    if not files and not os.path.isdir(os.path.join(repo, "store")):
        return []  # not an app repo
    if not files:
        problems.append("no capture test found under test/")
    for f in files:
        problems.extend(check_locale(f))
    problems.extend(check_unit(repo))
    problems.extend(check_canvas(repo))
    return problems


def main(argv):
    repos = []
    if len(argv) > 2 and argv[1] == "--root":
        root = argv[2]
        repos = [os.path.join(root, d) for d in sorted(os.listdir(root))
                 if os.path.isdir(os.path.join(root, d))]
    elif len(argv) > 1:
        repos = argv[1:]
    else:
        print(__doc__)
        return 2
    bad = 0
    for repo in repos:
        if not os.path.isdir(repo):
            print("%s: not a directory" % repo)
            bad = 1
            continue
        problems = check(repo)
        name = os.path.basename(os.path.abspath(repo))
        tools = os.path.join(repo, "store", "screenshots", "tools")
        if problems:
            bad = 1
            print("FAIL %s" % name)
            for p in problems:
                print("  " + p)
        elif not os.path.isdir(tools):
            # Nothing was measured: this check reads the repo's own set_config.py
            # and render.py. An empty problem list from a check that never opened a
            # file is not a pass, so it names the frames it could not measure and
            # the path it looked for.
            found = frame_paths.sets(repo, "shipping") + frame_paths.sets(repo, "capture")
            n = sum(len(glob.glob(os.path.join(repo, d, "**", "*.png"), recursive=True))
                    for _label, d in found)
            where = ", ".join(sorted({d for _l, d in found})) or "none"
            if n:
                print(frame_paths.note_not_measurable(
                    "shot_units", name, "%d frame(s) in %s" % (n, where),
                    "reads store/screenshots/tools/set_config.py and render.py, "
                    "which this repo does not have"))
            else:
                print(frame_paths.note_not_measurable(
                    "shot_units", name, "no frames in any known layout",
                    "reads store/screenshots/tools/set_config.py and render.py"))
        else:
            print("ok   %s" % name)
    return bad


if __name__ == "__main__":
    sys.exit(main(sys.argv))
