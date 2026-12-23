#!/usr/bin/env python3
"""Fail when a test comment claims a directory is excluded from git while it is tracked.

The shape this exists for: `/// Output lands in test/goldens/ (excluded from git).` in a
test, with the PNGs committed anyway. The comment is why nobody ever looked at what was
in the tree, so the comment is what this checks. Run inside a repo:

    python3 checks/ignored_but_tracked.py            # exit 1 on any claim that is false
    python3 checks/ignored_but_tracked.py --quiet    # names only

A claim counts only when the same comment mentions a path AND one of the exclusion words.
Nothing is compared against .gitignore: a tracked file is tracked whatever the rule says,
which is the whole point.
"""
import os, re, subprocess, sys, pathlib

CLAIM = re.compile(r"(excluded from git|not committed|gitignored|kept out of git)", re.I)
PATHISH = re.compile(r"([A-Za-z0-9_./-]+/)")

def tracked(path):
    out = subprocess.run(["git", "ls-files", "--", path], capture_output=True, text=True)
    return [l for l in out.stdout.splitlines() if l.strip()]

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    root = args[0] if args else "."
    if root != ".":
        os.chdir(root)
    quiet = "--quiet" in sys.argv
    bad = []
    for p in pathlib.Path(".").rglob("*.dart"):
        if "/.git/" in str(p) or "/build/" in str(p):
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            if not CLAIM.search(line):
                continue
            for m in PATHISH.finditer(line):
                d = m.group(1).lstrip("./")
                files = tracked(d)
                if files:
                    bad.append((str(p), i, d, len(files), files[0]))
    if not bad:
        print("ok: no comment claims a directory is excluded from git while it is tracked")
        return 0
    for f, i, d, n, first in bad:
        print(f"{f}:{i}: claims '{d}' is excluded from git, but {n} file(s) are tracked (e.g. {first})")
    print(f"\n{len(bad)} false claim(s). Either untrack the directory or fix the comment - do not leave the two disagreeing.")
    return 1

if __name__ == "__main__":
    sys.exit(main())
