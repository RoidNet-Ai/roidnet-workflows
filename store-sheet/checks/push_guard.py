#!/usr/bin/env python3
"""Refuse a push whose commit removes paths the job never meant to remove.

A partial or sparse clone that never checked out part of the tree stages every
one of those paths as a deletion. `git add -- the-two-files-i-meant` still
commits the rest, and the commit reads like a tidy two-file change while it
deletes the repo. Nothing about the push notices: on a quiet repo it lands and
reports success, and the tree is gone.

This is the check that notices. Run it against the branch you are about to
push to, before pushing:

  python3 store-sheet/checks/push_guard.py --target origin/main

A deletion is legitimate only when the job says it meant to delete. Declare it
in the commit message, one trailer line per pattern:

  Deletes: tool/old_generator.py
  Deletes: store/legacy/*

Exit 1 when the commit removes anything undeclared, and print the paths, the
sparse-checkout cause and what to do about it. Renames are moves, not losses,
and are reported without blocking.

  --range A..B     check an explicit range instead of <target>..HEAD
  --allow-delete P declare a pattern on the command line instead of a trailer
  --selftest       prove the guard on throwaway repos, then exit

Exit 0 when every removal is declared.
"""
import fnmatch
import os
import subprocess
import sys
import tempfile

TRAILER = "deletes:"


def git(root, *args):
    out = subprocess.run(("git",) + args, cwd=root, capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError("git %s: %s" % (" ".join(args), out.stderr.strip()))
    return out.stdout


def declared_patterns(root, rev_range):
    """Patterns from `Deletes:` trailer lines in the commits being pushed."""
    patterns = []
    try:
        log = git(root, "log", "--format=%B%x00", rev_range)
    except RuntimeError:
        return patterns
    for body in log.split("\x00"):
        for line in body.splitlines():
            stripped = line.strip()
            if stripped.lower().startswith(TRAILER):
                for item in stripped[len(TRAILER):].replace(",", " ").split():
                    patterns.append(item.strip().strip("`'\""))
    return [p for p in patterns if p]


def changes(root, rev_range):
    """(added, modified, removed, renamed) from a name-status diff."""
    added, modified, removed, renamed = [], [], [], []
    for line in git(root, "diff", "--name-status", "--find-renames", rev_range).splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        status, path = parts[0][:1], parts[-1]
        if status == "A":
            added.append(path)
        elif status == "D":
            removed.append(path)
        elif status == "R":
            renamed.append((parts[1], parts[2]))
        else:
            modified.append(path)
    return added, modified, removed, renamed


def sparse(root):
    """True when this clone is a sparse checkout, the usual cause."""
    try:
        if git(root, "config", "--bool", "core.sparseCheckout").strip() == "true":
            return True
    except RuntimeError:
        pass
    return os.path.exists(os.path.join(root, ".git", "info", "sparse-checkout"))


def matches(path, patterns):
    return any(fnmatch.fnmatch(path, p) or fnmatch.fnmatch(path, p.rstrip("/") + "/*")
               for p in patterns)


def check(root, rev_range, allow):
    added, modified, removed, renamed = changes(root, rev_range)
    patterns = list(allow) + declared_patterns(root, rev_range)
    undeclared = [p for p in removed if not matches(p, patterns)]

    print("range %s: %d added, %d modified, %d removed, %d renamed"
          % (rev_range, len(added), len(modified), len(removed), len(renamed)))
    for old, new in renamed[:10]:
        print("  renamed %s -> %s" % (old, new))
    if patterns:
        print("declared deletions: %s" % ", ".join(patterns))

    if not undeclared:
        if removed:
            print("ok: every removal is declared")
        return 0

    print("REFUSED: %d path(s) removed that this job never declared:" % len(undeclared))
    for path in undeclared[:20]:
        print("  D %s" % path)
    if len(undeclared) > 20:
        print("  ... and %d more" % (len(undeclared) - 20))
    if sparse(root):
        print("This clone is a sparse checkout, so paths it never materialised stage as deletions.")
        print("Run `git sparse-checkout disable`, re-check the staged list, and commit again.")
    else:
        print("If the removals are meant, declare them: add a `Deletes: <pattern>` line")
        print("to the commit message, or pass --allow-delete <pattern>.")
    return 1


def selftest():
    """Prove the guard on throwaway repos: undeclared removal refused, declared
    removal allowed, and a sparse-style mass removal refused."""
    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, "repo")
        os.makedirs(root)
        git(root, "init", "-q", "-b", "main")
        git(root, "config", "user.email", "t@example.com")
        git(root, "config", "user.name", "t")
        for name in ("a.py", "b.py", "c.py"):
            with open(os.path.join(root, name), "w") as fh:
                fh.write("x\n")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "base")
        git(root, "checkout", "-q", "-b", "work")

        # 1. an undeclared removal is refused
        os.remove(os.path.join(root, "b.py"))
        git(root, "add", "-A")
        git(root, "commit", "-qm", "add a thing")
        if check(root, "main..HEAD", []) != 1:
            failures.append("an undeclared removal was allowed")

        # 2. the same removal, declared, passes
        git(root, "commit", "-q", "--amend", "-m", "add a thing\n\nDeletes: b.py")
        if check(root, "main..HEAD", []) != 0:
            failures.append("a declared removal was refused")

        # 3. a sparse-style mass removal is refused even with one path declared
        for name in ("a.py", "c.py"):
            os.remove(os.path.join(root, name))
        git(root, "add", "-A")
        git(root, "commit", "-qm", "tidy up\n\nDeletes: a.py")
        if check(root, "main..HEAD", []) != 1:
            failures.append("a mass removal passed on one declared path")

        # 4. --allow-delete covers a pattern
        if check(root, "main..HEAD", ["*.py"]) != 0:
            failures.append("--allow-delete did not cover the patterns")

    if failures:
        for line in failures:
            print("FAIL: " + line)
        return 1
    print("selftest ok: 4 cases")
    return 0


def main(argv):
    root = os.getcwd()
    target, rev_range, allow = None, None, []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--selftest":
            return selftest()
        if arg == "--target":
            i += 1
            target = argv[i]
        elif arg == "--range":
            i += 1
            rev_range = argv[i]
        elif arg == "--allow-delete":
            i += 1
            allow.append(argv[i])
        elif arg == "--root":
            i += 1
            root = argv[i]
        elif arg in ("-h", "--help"):
            print(__doc__)
            return 0
        else:
            print("unknown argument: %s" % arg)
            return 2
        i += 1

    if rev_range is None:
        target = target or "origin/main"
        try:
            git(root, "rev-parse", "--verify", "--quiet", target + "^{commit}")
        except RuntimeError:
            print("cannot resolve %s; pass --target or --range" % target)
            return 2
        rev_range = target + "..HEAD"
    return check(root, rev_range, allow)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
