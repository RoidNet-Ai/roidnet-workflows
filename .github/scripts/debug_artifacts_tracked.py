#!/usr/bin/env python3
"""Report debug artifacts committed under test/failures/.

A failed golden comparison writes four PNGs per failure into test/failures/:
isolatedDiff, maskedDiff, masterImage and testImage. Nothing in an app reads them
and they are not small. pregnancytrackerdaybydaycalculator committed 16 of them in
e8bfe5b on 27 December, 2.7 MB, and the only thing saying not to was a paragraph in
that repo's own docs/capture-notes.md.

Two guards exist for the half of this that is a lie: `ignored_but_tracked.py` fails
when a comment claims a directory is excluded while it is tracked. Neither helps a
repo that never wrote the rule down, which is most of them - no repo in this fleet
is created from a template, so a new app's .gitignore is whatever the block in
store-sheet/README.md said the day it was cut.

This reports the count. It is report-only on purpose: repos that already track these
files would go red the day it lands, and a gate that reds the fleet on its first run
is removed by whoever is on call, which protects nothing. --mode block is the flip,
once the receipt shows what it costs.

    python3 .github/scripts/debug_artifacts_tracked.py .               # report, exit 0
    python3 .github/scripts/debug_artifacts_tracked.py . --mode block  # exit 1 if any
    python3 .github/scripts/debug_artifacts_tracked.py --selftest      # prove both modes
"""
import contextlib
import io
import os
import subprocess
import sys
import tempfile

DIR = "test/failures"
SHOW = 5


def tracked(root):
    """Paths tracked under DIR, or None when root is not a work tree."""
    out = subprocess.run(["git", "ls-files", "-z", "--", DIR], cwd=root,
                         capture_output=True, text=True)
    if out.returncode != 0:
        return None
    return [p for p in out.stdout.split("\0") if p.strip()]


def report(root, mode):
    paths = tracked(root)
    if paths is None:
        print("not a git work tree: nothing measured")
        return 0
    if not paths:
        print("ok: nothing tracked under %s/" % DIR)
        return 0
    total = 0
    for path in paths:
        try:
            total += os.path.getsize(os.path.join(root, path))
        except OSError:
            pass
    print("%d file(s) tracked under %s/, %s bytes: debug output from failed golden "
          "comparisons, not source." % (len(paths), DIR, format(total, ",")))
    for path in paths[:SHOW]:
        print("  " + path)
    if len(paths) > SHOW:
        print("  ... and %d more" % (len(paths) - SHOW))
    if mode == "block":
        print("\nuntrack them and ignore the directory: "
              "git rm -r --cached %s && printf '\\n%s/\\n' >> .gitignore" % (DIR, DIR))
        return 1
    print("\nreport only, this does not fail the job yet: untrack them and add "
          "%s/ to .gitignore." % DIR)
    return 0


def selftest():
    """A repo that tracks one failure PNG reports it; a clean one reports none."""
    problems = []
    with tempfile.TemporaryDirectory() as tmp:
        dirty = os.path.join(tmp, "dirty")
        clean = os.path.join(tmp, "clean")
        for repo in (dirty, clean):
            os.makedirs(repo)
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        os.makedirs(os.path.join(dirty, DIR))
        with open(os.path.join(dirty, DIR, "home_en_isolatedDiff.png"), "wb") as fh:
            fh.write(b"x" * 1024)
        subprocess.run(["git", "add", "-f", os.path.join(DIR, "home_en_isolatedDiff.png")],
                       cwd=dirty, check=True)
        subprocess.run(["git", "-c", "user.email=a@b", "-c", "user.name=a",
                        "commit", "-qm", "a failure image"], cwd=dirty, check=True)

        def run(root, mode):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = report(root, mode)
            return code, buf.getvalue()

        code, text = run(dirty, "report")
        if code != 0 or "1 file(s) tracked" not in text:
            problems.append("report mode did not report a tracked failure image "
                            "(exit %s)" % code)
        code, text = run(dirty, "block")
        if code != 1:
            problems.append("block mode did not fail on a tracked failure image "
                            "(exit %s)" % code)
        code, text = run(clean, "report")
        if code != 0 or "ok: nothing tracked" not in text:
            problems.append("a clean repo was not reported clean (exit %s)" % code)
        code, text = run(tmp, "report")
        if code != 0 or "not a git work tree" not in text:
            problems.append("a non-work-tree was not reported as unmeasurable "
                            "(exit %s)" % code)
    if problems:
        for problem in problems:
            print("FAIL " + problem)
        return 1
    print("selftest ok: reports a tracked failure image, fails in block mode, "
          "passes a clean repo, and says so when there is no work tree")
    return 0


def main():
    argv = sys.argv[1:]
    if "--selftest" in argv:
        return selftest()
    mode = "report"
    if "--mode" in argv:
        try:
            mode = argv[argv.index("--mode") + 1]
        except IndexError:
            print("--mode needs a value: report or block")
            return 2
        if mode not in ("report", "block"):
            print("--mode must be report or block, not %r" % mode)
            return 2
    roots = [a for a in argv if not a.startswith("--") and a not in ("report", "block")]
    root = roots[0] if roots else "."
    if not os.path.isdir(root):
        print("no such directory: %s" % root)
        return 2
    return report(root, mode)


if __name__ == "__main__":
    sys.exit(main())
