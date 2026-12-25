"""Where a repo keeps the frames it ships, in one place.

TWO QUESTIONS, TWO ANSWERS. "Does this repo have frames" and "does this repo
ship art a shopper sees" are different questions and they have different
answers. Measured over the 84 public repos: 46 ship art, 56 have frames of some
kind. has_store_set.py answers 54, because it counts test/screenshots when the
repo also has a store/ directory - ten of its 54 ship nothing a shopper sees.
Both numbers are true about the question they answer, so this module makes the
caller say which one it is asking: sets(root, "shipping") or sets(root) for any
kind. A gate that quotes one number and means the other reds a repo for a
picture it never ships.

A gate that discovers frames has to know every layout the fleet uses, and the
copies that get compared against them. When that knowledge lives in each gate
separately, one gate's list goes stale and the gate reports the absence as
clean - which is what happened three times: has_store_set missed
fastlane/metadata/<lang>/images/phoneScreenshots, card_fill required
store/screenshots/tools, and price_gate's eight directories were all under
store/, so a repo whose art lives in fastlane was told it had no store set.

So the layouts are stated here once, and every gate asks this module. The rule
that comes with it: a gate that cannot measure a layout says "not measurable
here" and names the path. It never reports "nothing to check".

  sets(root)        every directory that holds frames, with the layout it came from
  has_frames(root)  whether this repo ships or captures any frame at all
  layouts(root)     the layouts that matched, for a gate that needs to say which
"""
import glob
import os

# One entry per layout the fleet has used. A slot is the subdirectory a store
# set lives in (app-store, google-play, graphics, ipad, search-ads); <lang> is
# a locale directory. Ordered widest-first so a gate can report the layout it
# matched rather than a path it guessed.
# Each layout carries what it is, because the gates need different answers. A
# gate that checks shipping art must not be handed a capture directory: those are
# the pictures a build wrote, not the pictures a shopper sees, and measuring one
# as the other reds a repo for a file it never ships.
#   shipping  what a store uploads
#   capture   what a capture run writes
#   fixture   widget goldens the app is compared against
LAYOUTS = (
    ("store/screenshots/<slot>/<lang>", "store/screenshots/*/*", "shipping"),
    ("store/screenshots/<slot>", "store/screenshots/*", "shipping"),
    ("store/frames", "store/frames", "shipping"),
    ("store/art", "store/art", "shipping"),
    ("store/artwork", "store/artwork", "shipping"),
    ("store/apple", "store/apple", "shipping"),
    ("store/google", "store/google", "shipping"),
    ("store/extra_screenshots", "store/extra_screenshots", "shipping"),
    ("fastlane/screenshots/<lang>", "fastlane/screenshots/*", "shipping"),
    ("fastlane/metadata/<lang>/images/phoneScreenshots",
     "fastlane/metadata/*/images/phoneScreenshots", "shipping"),
    ("fastlane/metadata/android/<lang>/images/phoneScreenshots",
     "fastlane/metadata/android/*/images/phoneScreenshots", "shipping"),
    ("store/fastlane/metadata/<lang>/images/phoneScreenshots",
     "store/fastlane/metadata/*/images/phoneScreenshots", "shipping"),
    ("store/fastlane/metadata/android/<lang>/images/phoneScreenshots",
     "store/fastlane/metadata/android/*/images/phoneScreenshots", "shipping"),
    ("store/captures", "store/captures", "capture"),
    ("store/captures_play", "store/captures_play", "capture"),
    ("store/out", "store/out", "capture"),
    ("test/screenshots/<lang>", "test/screenshots/*", "fixture"),
    ("test/goldens/<lang>", "test/goldens/*", "fixture"),
)


def sets(root=".", kind=None):
    """Every directory under `root` that holds at least one PNG, with its layout.

    Returns a list of (layout, directory) sorted, with duplicates removed: a repo
    that keeps both store/screenshots and fastlane/screenshots is two sets, not
    one, and a gate should say so.
    """
    seen = {}
    for label, pattern, this_kind in LAYOUTS:
        if kind is not None and this_kind != kind:
            continue
        for d in sorted(glob.glob(os.path.join(root, pattern))):
            if not os.path.isdir(d):
                continue
            if not glob.glob(os.path.join(d, "*.png")):
                continue
            seen.setdefault(os.path.relpath(d, root), (label, this_kind))
    return sorted((label, path) for path, (label, _k) in seen.items())


def layouts(root=".", kind=None):
    """The distinct layout labels that matched, in LAYOUTS order."""
    found = {label for label, _ in sets(root, kind)}
    return [label for label, _k, _kind in LAYOUTS if label in found]


def has_frames(root=".", kind=None):
    return bool(sets(root, kind))


def kinds(root="."):
    """Which kinds of frames this repo has: shipping, capture, fixture."""
    present = {k for _label, _p, k in LAYOUTS if sets(root, k)}
    return sorted(present)


# Every gate that cannot measure something records it here as well as printing it.
# A not-measurable line that nobody counts is silence with better manners: the
# summary step at the end of the run reads this file and puts the count beside the
# pass count, so "all green" cannot be said while ten repos were never measured.
NOT_MEASURED = os.environ.get("GATE_NOT_MEASURED", ".gate-not-measured.txt")


def note_not_measurable(gate, subject, what, why):
    """Record a not-measurable result for the run summary, and return the line.

    `what` is what was found (frames and where), `why` is what this gate reads
    instead. Both go into the file so the summary can name the path each gate
    looked for, which is the whole difference between an absence that is a fact
    and an absence that is a defect wearing a green tick.
    """
    try:
        with open(NOT_MEASURED, "a", encoding="utf-8") as fh:
            fh.write("%s\t%s\t%s\t%s\n" % (gate, subject, what, why))
    except OSError:
        pass
    return ("n/a  %s  not measurable here: %s; this check %s"
            % (subject, what, why))


def selftest():
    """Both ways: every layout is found, and a fixture is not called shipping.

    A discovery list is only worth what it refuses. This builds a tree with one
    directory per layout plus a fixture, and checks that each is found under its
    own kind and that the fixture never answers the shipping question.
    """
    import tempfile

    global NOT_MEASURED
    NOT_MEASURED = os.path.join(tempfile.gettempdir(), "frame_paths-selftest.txt")
    ok = True
    with tempfile.TemporaryDirectory() as root:
        made = []
        for label, pattern, kind in LAYOUTS:
            d = pattern.replace("*", "en")
            path = os.path.join(root, d)
            os.makedirs(path, exist_ok=True)
            open(os.path.join(path, "01_home.png"), "wb").close()
            made.append((label, d, kind))
        for label, d, kind in made:
            found = dict((p, l) for l, p in sets(root, kind))
            if d not in found:
                print("FAIL %s not found as %s" % (d, kind))
                ok = False
            elif found[d] != label:
                print("FAIL %s reported as %s, expected %s" % (d, found[d], label))
                ok = False
        shipping = {p for _l, p in sets(root, "shipping")}
        for label, d, kind in made:
            if kind != "shipping" and d in shipping:
                print("FAIL %s is a %s but answered the shipping question" % (d, kind))
                ok = False
        # A directory with no PNG is not a set.
        empty = os.path.join(root, "store", "screenshots", "ipad")
        os.makedirs(empty, exist_ok=True)
        if any(p == os.path.relpath(empty, root) for _l, p in sets(root)):
            print("FAIL an empty directory was reported as a set")
            ok = False
    print("frame_paths selftest: %s" % ("ok" if ok else "FAILED"))
    return 0 if ok else 1


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        raise SystemExit(selftest())
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    found = sets(root)
    if not found:
        print("no frames in any known layout under %s" % root)
        raise SystemExit(1)
    for label, path in found:
        n = len(glob.glob(os.path.join(root, path, "*.png")))
        print("%-58s %-52s %d png" % (path, label, n))
