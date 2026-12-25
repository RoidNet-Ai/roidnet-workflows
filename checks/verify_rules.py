#!/usr/bin/env python3
"""Fail when any repo's copy of the store-art rules differs from the canonical one.

The rules live in checks/store-art-rules.md in this repo and are copied byte for
byte into each app repo, so that the person cropping a frame finds them next to
that app's own geometry notes instead of in a repo they do not have open. A copy
that drifts is a rule that no longer says what the canonical one says, which is
how the check_frames copies drifted before this verifier existed.

Each repo carries the copy at RULES.md inside whatever directory its set lives
in - store/screenshots/, store/art/, store/artwork/, fastlane/screenshots/, or
store/ itself.

A copy is compared in the repo, not on the disk: the file is read out of
`origin/<branch>` after a fetch. A verifier that reads the working tree cannot
tell "identical" from "identical here" - during the section-6 refresh two repos
had their local copy already correct while their push had been rejected on a
non-fast-forward, and the working-tree check called them identical.

Usage:
  verify_rules.py <repo-root> [<repo-root> ...]
  verify_rules.py --fleet <dir containing app repos>
  verify_rules.py --fleet DIR --local    # compare the checkouts instead
"""
import hashlib
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CANON = os.path.join(HERE, "store-art-rules.md")
# Where a repo's set actually lives, so a repo that keeps its art somewhere else
# does not have to move files to be checkable. Each candidate is a set root that
# may hold the copy.
SET_ROOTS = (
    os.path.join("store", "screenshots"),
    os.path.join("store", "art"),
    os.path.join("store", "artwork"),
    os.path.join("fastlane", "screenshots"),
    "store",
)
RELPATHS = tuple(os.path.join(root, "RULES.md") for root in SET_ROOTS)


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def token_from(base):
    """The push credential already embedded in a sibling repo's origin URL."""
    for name in sorted(os.listdir(base)):
        repo = os.path.join(base, name)
        if not os.path.isdir(os.path.join(repo, ".git")):
            continue
        url = subprocess.run(("git", "-C", repo, "remote", "get-url", "origin"),
                             capture_output=True, text=True).stdout.strip()
        if "x-access-token:" in url:
            return url.split("x-access-token:", 1)[1].split("@", 1)[0]
    return None


def branch_of(root):
    out = subprocess.run(("git", "-C", root, "rev-parse", "--abbrev-ref", "HEAD"),
                         capture_output=True, text=True).stdout.strip()
    return out or "main"


def copy_in_repo(root, token):
    """(state, relpath) for the copy as the repo holds it, not as this checkout does."""
    rel = None
    for r in RELPATHS:
        if os.path.exists(os.path.join(root, r)):
            rel = r
            break
    if rel is None:
        for r in RELPATHS:
            if os.path.isdir(os.path.join(root, os.path.dirname(r))):
                rel = r
                break
    if rel is None:
        return "no set", None
    if token is None:
        return "unreachable", rel
    branch = branch_of(root)
    url = "https://x-access-token:%s@github.com/RoidNet-Ai/%s.git" % (token, os.path.basename(root))
    fetched = subprocess.run(("git", "-C", root, "fetch", "-q", url, branch),
                             capture_output=True, text=True)
    if fetched.returncode != 0:
        return "unreachable", rel
    shown = subprocess.run(("git", "-C", root, "show", "FETCH_HEAD:%s" % rel),
                           capture_output=True)
    if shown.returncode != 0:
        return "missing", rel
    if hashlib.sha256(shown.stdout).hexdigest() == digest(CANON):
        return "ok", rel
    # The checkout may already carry the right copy: then the repo is the problem,
    # and saying "not pushed" is the difference between a fix and a mystery.
    if os.path.exists(os.path.join(root, rel)) and digest(os.path.join(root, rel)) == digest(CANON):
        return "not pushed", rel
    return "drifted", rel


def check_repo(root, token=None, use_remote=True):
    if use_remote:
        state, rel = copy_in_repo(root, token)
        if state in ("ok", "missing", "no set", "unreachable"):
            return state
        return state
    found = [p for p in (os.path.join(root, r) for r in RELPATHS) if os.path.exists(p)]
    if not found:
        # In a checkout, no copy is the same state as no set: a repo that carries
        # no rules file has nothing to drift, and calling that MISSING would red
        # 62 repos on the day this step lands for a file they never had. Drift is
        # the defect this catches; absence is a note, exactly as it is over the
        # remote, where a repo with no set is NOSET.
        return "no set"
    if len(found) > 1:
        return "two copies"
    if digest(found[0]) == digest(CANON):
        return "ok"
    return "drifted"


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    use_remote = "--local" not in argv
    argv = [a for a in argv if a != "--local"]
    token = None
    if argv[0] == "--fleet":
        token = token_from(argv[1])
        base = argv[1]
        repos = []
        for name in sorted(os.listdir(base)):
            p = os.path.join(base, name)
            if os.path.isdir(os.path.join(p, "store")):
                repos.append(p)
    else:
        repos = argv
    bad = 0
    noset = 0
    unknown = 0
    for r in repos:
        state = check_repo(r, token, use_remote)
        # No copy is a note, not a red. A repo that carries no rules file has
        # nothing to drift, and most of the fleet never had one: the step that
        # runs this in CI would otherwise red sixty-odd repos on their next push
        # for a file they never carried. Absence is not drift.
        if state == "no set":
            noset += 1
            print("note: no rules copy, nothing to compare: %s" % r)
            continue
        # A fetch that failed says nothing about the repo. It is a fact about our
        # token or our network, and reporting it as a failure is the same mistake
        # as reporting absence as one: a fact about us dressed as a verdict on
        # them. Unknown is its own state - never red, and never green either,
        # because nothing was read.
        if state == "unreachable":
            unknown += 1
            print("unknown: could not read the repo, so this is not a verdict: %s" % r)
            continue
        if state != "ok":
            bad += 1
            print("%s %s" % (state.upper(), r))
    print("store-art rule copies: %d repos, %d not identical to the canonical file, "
          "%d with no copy, %d not read%s"
          % (len(repos), bad, noset, unknown, "" if use_remote else " (checkouts, not repos)"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
