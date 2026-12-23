#!/usr/bin/env python3
"""Fail when a test comment claims a directory is excluded from git while it is tracked.

The shape this exists for: `/// Output lands in test/goldens/ (excluded from git).` in a
test, with the PNGs committed anyway. The comment is why nobody ever looked at what was in
the tree, so the comment is what this checks.

    python3 .github/scripts/ignored_but_tracked.py .            # exit 1 on a false claim
    python3 .github/scripts/ignored_but_tracked.py . --quiet    # findings only

A claim counts only when one comment line mentions both a path and one of the exclusion
words, and the file is under test/ or integration_test/ - the claim is about capture
output, which lives there. Nothing is compared against .gitignore: a tracked file is
tracked whatever the rule says, which is the whole point.
"""
import os
import pathlib
import re
import subprocess
import sys

CLAIM = re.compile(r"(excluded from git|not committed|gitignored|kept out of git)", re.I)
PATHISH = re.compile(r"((?:[A-Za-z0-9_.-]+/){1,8})")


def tracked(path):
    out = subprocess.run(["git", "ls-files", "--", path], capture_output=True, text=True)
    return [line for line in out.stdout.splitlines() if line.strip()]


def dart_files():
    for root in ("test", "integration_test"):
        base = pathlib.Path(root)
        if not base.is_dir():
            continue
        for path in base.rglob("*.dart"):
            if "/build/" in str(path):
                continue
            yield path


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args and args[0] != ".":
        os.chdir(args[0])
    quiet = "--quiet" in sys.argv
    bad = []
    for path in dart_files():
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if not CLAIM.search(line):
                continue
            for match in PATHISH.finditer(line):
                directory = match.group(1).lstrip("./")
                files = tracked(directory)
                if files:
                    bad.append((str(path), lineno, directory, len(files), files[0]))
    if not bad:
        if not quiet:
            print("ok: no comment claims a directory is excluded from git while it is tracked")
        return 0
    for path, lineno, directory, count, first in bad:
        print(f"{path}:{lineno}: claims '{directory}' is excluded from git, "
              f"but {count} file(s) are tracked (e.g. {first})")
    print(f"\n{len(bad)} false claim(s). Either untrack the directory or fix the comment "
          f"- do not leave the two disagreeing.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
