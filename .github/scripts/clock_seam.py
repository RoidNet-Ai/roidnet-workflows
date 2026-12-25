#!/usr/bin/env python3
"""Fail when a repo has pictures that can drift and reads the wall clock in lib/.

A golden is a picture of a particular day, and it was not written as one. On 22
December lessonplanner's week-grid shot drew the real Monday, so a capture taken
on any other day moved every cell in the frame; seatingplan's three goldens moved
the moment its day was pinned, which is how long they had been a picture of the
day the test ran rather than of the app. Five repos were migrated to a seam
(lib/core/clock.dart, or package:clock) and their shots pinned.

This is the gate for the rest of the fleet, and it is deliberately the narrow
rule and not the wide one. A whole-repo ban on DateTime.now() would red every app
that stamps an id or logs a time - most of the fleet, none of it a picture - and
a gate that reds four hundred apps is a gate people learn to switch off. The
population whose pictures can actually drift is the intersection:

  - the repo has a golden at all: a file under test/ or integration_test/ that
    calls matchesGoldenFile, and
  - something under lib/ calls DateTime.now directly.

Both halves are needed. A repo with no golden has no picture to drift; a repo
with goldens and no direct read has already put its date reads behind something
(package:clock, or a seam of its own) or reads no date at all.

Modes, because the fleet is not migrated yet:

  auto    (default) block for the repos already migrated, warn for everyone else,
          naming the file and line so the warning is a to-do and not noise
  block   fail every repo this rule catches
  audit   warn only, everywhere

The exemption is the seam file itself, the one file whose direct read is the
point: it is where the pinned day is read from. Where a seam is written against
package:clock the string never appears in the tree and the exemption is empty -
lessonplanner is that case and needs no exemption at all. Prefer that shape.

What this does not catch, and why the lessons are written down here anyway:

  - A seam that exists but never fires. seatingplan had one before 22 December
    and it was gated behind CAPTURE_MODE, a define nothing in the repo
    documented, so every plain capture run took the real day and the seam was
    inert. A seam that only fires under an undocumented define is not a seam, it
    is a switch nobody knew to flip. The fix was a pin that a test can set
    (Clock.debugPinNow) plus the guard in the repo's own shot test; no scan of
    source can see the difference between a live seam and a dead one.
  - A screen no shot photographs. examcountdown's dial printed a countdown from
    the real day and had no capture at all, so it is invisible to any check that
    reads the goldens; it is visible here only because this reads lib/.

Step zero of a migration, before any pin is written: run the app's committed
goldens against HEAD's code with the real clock and no pin. If they reproduce,
the pin is documentation - it records the instant the frames already agree on -
and the entry says so. If they do not, the stale goldens are the finding and the
pin is what surfaced them: citation's five frames were recorded against older
code, and pinning was how that came out. One run separates the two cases, and
without it the same four-run proof reads as the same result in every app.

Usage:
    clock_seam.py [ROOT]                    judge an app tree (default: .)
    clock_seam.py [ROOT] --mode=auto|block|audit
    clock_seam.py --selftest                prove the rule still fires
    clock_seam.py --verbose                 name every read, exempt ones included

The self-test never prints an annotation. Its fixtures run the same report() the
real tree does, and a `::error file=lib/features/home/home_page.dart` line printed
from a fixture is an annotation GitHub attaches to that path in the app's own
repository - which is how, on 22 December, a passing guard step put a red
annotation on a file the app does not even have. The self-test captures the
report's output, asserts it carries no annotation, and prints a plain line.
"""
import contextlib
import io
import os
import re
import sys
import tempfile

READ = re.compile(r"\bDateTime\s*\.\s*now\b")
GOLDEN = "matchesGoldenFile"
SEAM = os.path.join("lib", "core", "clock.dart")
TEST_ROOTS = ("test", "integration_test")

# The repos migrated on 21-22 December: seam in place, shots pinned, guard in the
# repo's own tests. They are fatal here; everything else warns until it is.
MIGRATED = ("attendance", "examcountdown", "flashcardmaker", "lessonplanner",
            "seatingplan")


# --- reading source --------------------------------------------------------

def mask_comments(text):
    """Blank out comments, keeping every offset and newline where it was.

    A commented-out read is not a read, and a gate that counts one teaches
    people to delete the comment rather than move the read.
    """
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            j = text.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i))
            i = j
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "*":
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append("".join("\n" if ch == "\n" else " " for ch in text[i:j]))
            i = j
            continue
        if c in ("'", '"'):
            q = c
            j = i + 1
            while j < n:
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == q:
                    j += 1
                    break
                if text[j] == "\n":
                    break
                j += 1
            out.append(text[i:j])
            i = j
            continue
        out.append(c)
        i += 1
    return "".join(out)


def dart_files(root, sub):
    base = os.path.join(root, sub)
    if not os.path.isdir(base):
        return []
    found = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d not in ("build", ".dart_tool"))
        for name in sorted(filenames):
            if name.endswith(".dart"):
                path = os.path.join(dirpath, name)
                found.append(os.path.relpath(path, root))
    return found


def reads(path):
    """(line number, source line) for every direct DateTime.now in one file."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return []
    masked = mask_comments(text).splitlines()
    source = text.splitlines()
    hits = []
    for n, line in enumerate(masked, 1):
        if READ.search(line):
            hits.append((n, source[n - 1].strip() if n <= len(source) else ""))
    return hits


def golden_files(root):
    found = []
    for sub in TEST_ROOTS:
        for rel in dart_files(root, sub):
            try:
                with open(os.path.join(root, rel), encoding="utf-8", errors="replace") as fh:
                    if GOLDEN in fh.read():
                        found.append(rel)
            except OSError:
                continue
    return found


def repo_name(root):
    path = os.path.join(root, "pubspec.yaml")
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                m = re.match(r"\s*name:\s*([A-Za-z0-9_]+)", line)
                if m:
                    return m.group(1)
    except OSError:
        pass
    return os.path.basename(os.path.abspath(root))


# --- the rule --------------------------------------------------------------

# A seam's own plumbing, wherever the seam lives. The exemption used to be the one
# path lib/core/clock.dart, so an app that put its clock in lib/ui/clock.dart - the
# shape the kit documents - was flagged for having adopted the seam at all, and
# migrainediary was: its own `static DateTime Function() _now = DateTime.now` read
# as a violation. A rule that reds the fix cannot reach zero, which is why this is
# a property of the line rather than a path somebody has to know.
SEAM_PLUMBING = re.compile(r"(?:\?\?\s*DateTime\.now\(\)|=+\s*DateTime\.now\s*;)")


def is_seam_plumbing(line):
    """True for the default and fallback of a clock, false for a read."""
    return bool(SEAM_PLUMBING.search(line))


def judge(root, mode="auto", verbose=False):
    """(verdict, live reads, exempt reads, goldens, repo name).

    verdict is one of skip (no goldens, nothing to drift), clean, warn, fail.
    """
    name = repo_name(root)
    goldens = golden_files(root)
    if not goldens:
        return "skip", [], [], [], name
    live, exempt = [], []
    for rel in dart_files(root, "lib"):
        for n, line in reads(os.path.join(root, rel)):
            if rel == SEAM or is_seam_plumbing(line):
                exempt.append((rel, n, line))
            else:
                live.append((rel, n, line))
    if not live:
        return "clean", [], exempt, goldens, name
    if mode == "audit":
        verdict = "warn"
    elif mode == "block":
        verdict = "fail"
    else:
        verdict = "fail" if name in MIGRATED else "warn"
    return verdict, live, exempt, goldens, name


def report(root, mode, verbose=False):
    verdict, live, exempt, goldens, name = judge(root, mode, verbose)
    if verbose:
        for rel, n, line in exempt:
            print("exempt seam %s:%d  %s" % (rel, n, line))
    if verdict == "skip":
        print("clock seam: %s has no golden, so nothing in it can drift with the day" % name)
        return 0
    if verdict == "clean":
        print("clock seam: %s has %d golden file(s) and no direct date read in lib/"
              % (name, len(goldens)))
        return 0
    # GitHub keeps ten annotations of each level per step and drops the rest, so
    # the first ten are annotated and every further read is a plain line: a list
    # that stops at ten without saying so is the silence-as-a-pass shape again.
    for i, (rel, n, line) in enumerate(live):
        if i >= 10:
            print("  also %s:%d  %s" % (rel, n, line))
            continue
        if verdict == "fail":
            print("::error file=%s,line=%d::%s reads DateTime.now directly and %s has %d "
                  "golden file(s): the picture is of the day the test ran. Move the read "
                  "behind a seam (lib/core/clock.dart in the migrated apps) and pin the "
                  "shot." % (rel, n, rel, name, len(goldens)))
        else:
            print("::warning file=%s,line=%d::%s reads DateTime.now directly and %s has %d "
                  "golden file(s), so a capture on another day moves them. To-do: move "
                  "the read behind a seam and pin the shot." % (rel, n, rel, name, len(goldens)))
    if len(live) > 10:
        print("clock seam: %d further read(s) listed above as plain lines, past the ten "
              "annotations a step can carry" % (len(live) - 10))
    print("clock seam: %s has %d golden file(s) and %d direct date read(s) in lib/ - %s"
          % (name, len(goldens), len(live), "failing" if verdict == "fail" else "warning only"))
    return 1 if verdict == "fail" else 0


# --- self-test -------------------------------------------------------------

GOLDEN_TEST = """import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('home', (tester) async {
    await expectLater(find.byType(Object), matchesGoldenFile('goldens/home.png'));
  });
}
"""
SEAM_SRC = """import 'package:flutter/foundation.dart';

DateTime _pinned;

DateTime now() => _pinned ?? DateTime.now();
String uniqueStamp() => DateTime.now().microsecondsSinceEpoch.toString();
"""


def selftest():
    fails = []
    tmp = tempfile.mkdtemp()

    def tree(name, files):
        root = os.path.join(tmp, name)
        for rel, text in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        return root

    def pub(name):
        return "name: %s\nversion: 1.0.0\n" % name

    def expect(label, cond, detail=""):
        if not cond:
            fails.append("%s%s" % (label, ": " + str(detail) if detail else ""))

    def quietly(root, mode):
        """Run the real report against a fixture and keep its annotations out.

        A fixture is a made-up tree with made-up paths, and a printed
        `::error file=...` line is an annotation GitHub attaches to that path in
        the app's own repository - a red mark from a passing step. So the report
        runs with its output captured, and what it would have printed is checked
        in the buffer instead of in the log.
        """
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = report(root, mode)
        return code, buf.getvalue()

    plain = tree("plain", {
        "pubspec.yaml": pub("unmigrated"),
        "lib/features/home/home_page.dart": "DateTime build() => DateTime.now();\n",
        "test/home_test.dart": GOLDEN_TEST,
    })
    v, live, _, goldens, _ = judge(plain, "auto")
    expect("a golden and a direct read in an unmigrated repo warns", v == "warn", v)
    expect("the warning names the file and line", live and live[0][0].endswith("home_page.dart")
           and live[0][1] == 1, live)
    code, out = quietly(plain, "auto")
    expect("reporting a warning does not fail the build", code == 0, code)
    expect("the warning was an annotation, kept out of the log",
           out.splitlines() and out.splitlines()[0].startswith("::warning file="), out[:80])

    v, _, _, _, _ = judge(plain, "block")
    expect("the same tree fails under --mode=block", v == "fail", v)
    code, out = quietly(plain, "block")
    expect("reporting a failure exits non-zero", code == 1, code)
    expect("the failure was an annotation, kept out of the log",
           out.splitlines() and out.splitlines()[0].startswith("::error file="), out[:80])

    v, _, _, _, _ = judge(plain, "audit")
    expect("--mode=audit warns", v == "warn", v)

    migrated = tree("migrated", {
        "pubspec.yaml": pub("attendance"),
        "lib/features/home/home_page.dart": "DateTime build() => DateTime.now();\n",
        "test/home_test.dart": GOLDEN_TEST,
    })
    v, _, _, _, _ = judge(migrated, "auto")
    expect("a migrated repo is fatal in auto", v == "fail", v)
    expect("a migrated repo's failure exits non-zero", quietly(migrated, "auto")[0] == 1)

    clean = tree("clean", {
        "pubspec.yaml": pub("seamed"),
        "lib/core/clock.dart": SEAM_SRC,
        "lib/features/home/home_page.dart": "DateTime build() => now();\n",
        "test/home_test.dart": GOLDEN_TEST,
    })
    v, _, exempt, _, _ = judge(clean, "auto")
    expect("the seam file's own read is exempt", v == "clean", v)
    expect("the exempt read is still reported to a verbose run", len(exempt) == 2, exempt)
    expect("a clean tree exits zero", quietly(clean, "auto")[0] == 0)

    no_shot = tree("noshot", {
        "pubspec.yaml": pub("noshot"),
        "lib/features/home/home_page.dart": "DateTime build() => DateTime.now();\n",
        "test/home_test.dart": "void main() {}\n",
    })
    v, _, _, _, _ = judge(no_shot, "auto")
    expect("a repo with no golden is skipped, not failed", v == "skip", v)
    expect("a skipped repo exits zero", quietly(no_shot, "auto")[0] == 0)

    no_shot_block = judge(no_shot, "block")[0]
    expect("a repo with no golden is skipped even under block", no_shot_block == "skip",
           no_shot_block)

    commented = tree("commented", {
        "pubspec.yaml": pub("commented"),
        "lib/features/home/home_page.dart":
            "// DateTime.now() was here\n/* DateTime.now() */\nDateTime build() => pinned();\n",
        "test/home_test.dart": GOLDEN_TEST,
    })
    v, _, _, _, _ = judge(commented, "auto")
    expect("a commented-out read is not a read", v == "clean", v)

    spaced = tree("spaced", {
        "pubspec.yaml": pub("spaced"),
        "lib/features/home/home_page.dart": "DateTime build() => DateTime . now();\n",
        "test/home_test.dart": GOLDEN_TEST,
    })
    v, _, _, _, _ = judge(spaced, "auto")
    expect("a read written with spaces is caught", v == "warn", v)

    integration = tree("integration", {
        "pubspec.yaml": pub("integration"),
        "lib/features/home/home_page.dart": "DateTime build() => DateTime.now();\n",
        "integration_test/shots_test.dart": GOLDEN_TEST,
    })
    v, _, _, _, _ = judge(integration, "auto")
    expect("a golden under integration_test/ counts", v == "warn", v)

    if fails:
        for x in fails:
            print("::error::clock seam self-test failed: %s" % x)
        return 1
    print("clock seam self-test: 0 annotations printed by any fixture")
    print("clock seam self-test: a golden plus a direct read warns and, once the repo is "
          "migrated or the mode is block, fails; the seam file's own read, a commented-out "
          "read, a repo with no golden and a repo that already reads through a seam all pass")
    return 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    root, mode, verbose = ".", "auto", False
    for arg in argv:
        if arg == "--verbose":
            verbose = True
        elif arg.startswith("--mode="):
            mode = arg.split("=", 1)[1]
        elif arg.startswith("-"):
            print("clock seam: unknown option %s" % arg)
            return 2
        else:
            root = arg
    if mode not in ("auto", "block", "audit"):
        print("clock seam: --mode must be auto, block or audit, not %r" % mode)
        return 2
    if not os.path.isdir(root):
        print("clock seam: %s is not a directory" % root)
        return 2
    return report(root, mode, verbose)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
