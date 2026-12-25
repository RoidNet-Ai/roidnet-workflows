#!/usr/bin/env python3
"""Write the canonical store-art rules into every repo that carries a copy.

The rules live in checks/store-art-rules.md here and are copied byte for byte
into each app repo, so the person cropping a frame finds them beside that app's
own geometry notes. Copies drift by construction: the canonical gained section 9
on 24 December and every repo that was not re-copied since still carries the old
file. On 25 December that was four repos, and it would have been more with the
next rule change.

So a rule change is one command:

    refresh_rules.py --fleet ~/apps            # say what would change
    refresh_rules.py --fleet ~/apps --apply    # write it
    refresh_rules.py --fleet ~/apps --apply --push

Two properties, both of which the four hand-copies did not have:

  * the repos are discovered, not listed. A list of repos goes stale exactly the
    way the copies did, and the next repo to carry a copy would never be in it.
  * it is safe to run twice. A copy that already matches is not written, and a
    run with nothing to write makes no commit, so it can run after every rule
    change without anyone deciding whether it is needed.

It never creates a copy in a repo that has none: whether an app carries the rules
at all is a decision, not a refresh.

verify_rules.py stays the check that the refresh happened.
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CANONICAL = os.path.join(HERE, "store-art-rules.md")
# Every directory a set has lived in, in the order verify_rules.py reads them.
SET_DIRS = ("store/screenshots", "store/art", "store/artwork",
            "fastlane/screenshots", "store")


def canonical_bytes():
    with open(CANONICAL, "rb") as fh:
        return fh.read()


def copy_path(repo):
    """The RULES.md this repo carries, or None."""
    for d in SET_DIRS:
        p = os.path.join(repo, d, "RULES.md")
        if os.path.isfile(p):
            return p
    return None


def discover(fleet):
    """(repo, copy_path) for every repo under `fleet` that carries a copy."""
    out = []
    for name in sorted(os.listdir(fleet)):
        repo = os.path.join(fleet, name)
        if not os.path.isdir(os.path.join(repo, ".git")):
            continue
        p = copy_path(repo)
        if p:
            out.append((repo, p))
    return out


def git(repo, *args, check=False):
    return subprocess.run(["git", "-C", repo] + list(args),
                          capture_output=True, text=True, check=check)


def refresh(repo, path, want, apply, push, message):
    """Return (state, detail) for one repo: 'stale', 'identical' or 'failed'."""
    try:
        with open(path, "rb") as fh:
            have = fh.read()
    except OSError as exc:
        return "failed", str(exc)
    if have == want:
        return "identical", ""
    if not apply:
        return "stale", "%d bytes differ" % abs(len(want) - len(have))
    with open(path, "wb") as fh:
        fh.write(want)
    if not push:
        return "stale", "written, not committed"
    rel = os.path.relpath(path, repo)
    if git(repo, "add", rel).returncode != 0:
        return "failed", "git add failed"
    if git(repo, "diff", "--cached", "--quiet").returncode == 0:
        # Nothing staged: the file was already right in the index.
        return "identical", ""
    commit = git(repo, "commit", "-m", message)
    if commit.returncode != 0:
        return "failed", (commit.stderr or "").strip().splitlines()[:1] or "commit failed"
    sent = git(repo, "push", "origin", "HEAD")
    if sent.returncode != 0:
        return "failed", "committed, push refused: " + \
            (sent.stderr or "").strip().splitlines()[0]
    return "stale", "written, committed and pushed"


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fleet", required=True,
                    help="directory holding the app checkouts")
    ap.add_argument("--apply", action="store_true",
                    help="write the canonical file into stale copies")
    ap.add_argument("--push", action="store_true",
                    help="commit and push each write (implies --apply)")
    ap.add_argument("--message", default=None)
    a = ap.parse_args(argv)
    apply = a.apply or a.push
    want = canonical_bytes()
    msg = a.message or (
        "store art: the rules refresh to the canonical checks/store-art-rules.md")
    repos = discover(a.fleet)
    if not repos:
        print("refresh rules: no repo under %s carries a copy, nothing to do"
              % a.fleet)
        return 0
    counts = {"identical": 0, "stale": 0, "failed": 0}
    for repo, path in repos:
        state, detail = refresh(repo, path, want, apply, a.push, msg)
        counts[state] += 1
        if state != "identical":
            print("%-9s %s%s" % (state.upper(), repo, ": " + detail if detail else ""))
    note = "" if apply else " (not written, no --apply)"
    print("refresh rules: %d repo(s) carry a copy, %d identical, %d stale%s, %d failed"
          % (len(repos), counts["identical"], counts["stale"], note,
             counts["failed"]))
    return 1 if counts["failed"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
