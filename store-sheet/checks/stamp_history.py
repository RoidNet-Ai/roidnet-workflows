# -*- coding: utf-8 -*-
"""Is the captures stamp an ancestor of the head - or is it just not in this clone?

A depth-1 clone has no history. Asking it `merge-base --is-ancestor` for a commit
that predates the clone answers "no", and every lane that read that as a verdict
reported "captures_commit is not an ancestor of the head" about captures that
were perfectly current. On 2026-12-24 that refusal landed on movingday, whose
stamp 91c0ae4 is an ancestor of the head in the full repository.

The rule, the same one a witness gets: an absent object is not evidence about
the captures. Deepen, look again, and if it is still absent say UNVERIFIED - the
history is absent, not the stamp wrong. Only a commit that IS in the clone and
IS not an ancestor is a verdict about the set.

    from stamp_history import require_ancestor
    require_ancestor(repo_root, "91c0ae4", head="92af65c")

Selftest builds a real repository with a real shallow clone and proves all three
outcomes on this machine:

    python3 stamp_history.py --selftest
"""
import os
import shutil
import subprocess
import sys
import tempfile


class Unverified(SystemExit):
    pass


def _git(root, *args, **kw):
    return subprocess.run(["git", "-C", root] + list(args),
                          capture_output=True, text=True, **kw)


def present(root, sha):
    """True when this clone actually holds the object."""
    return _git(root, "cat-file", "-e", sha + "^{commit}").returncode == 0


def deepen(root, sha, log=None):
    """Fetch enough history to hold `sha`, if the remote will give it."""
    if present(root, sha):
        return True
    for fetch in (["fetch", "--deepen=200", "--quiet"],
                  ["fetch", "--unshallow", "--quiet"]):
        if log:
            log("note: %s is not in this clone; trying git %s"
                % (sha[:7], " ".join(fetch)))
        _git(root, *fetch)
        if present(root, sha):
            return True
    return False


def require_ancestor(root, stamped, head=None, log=None):
    """Raise unless `stamped` is an ancestor of the head in this clone.

    Absent from the clone -> deepen, then UNVERIFIED. Present and not an
    ancestor -> the real refusal. Returns True when it is an ancestor.
    """
    head = head or _git(root, "rev-parse", "HEAD").stdout.strip()
    if not deepen(root, stamped, log=log):
        raise Unverified(
            "UNVERIFIED: the stamped commit %s is not in this clone, so the "
            "captures cannot be dated. That is not a finding about the frames - "
            "the history is absent, not the stamp wrong. Deepen the clone "
            "(git fetch --unshallow) or re-shoot at the head %s."
            % (stamped[:7], head[:7]))
    if _git(root, "merge-base", "--is-ancestor", stamped, head).returncode != 0:
        raise SystemExit(
            "captures_commit %s is not an ancestor of the head %s. Delete the "
            "captures, re-shoot them at this head, and update the stamp - a frame "
            "whose stamp is not the current app is not a frame."
            % (stamped, head[:7]))
    return True


def _selftest():
    env = dict(os.environ, GIT_AUTHOR_NAME="selftest", GIT_AUTHOR_EMAIL="s@t",
               GIT_COMMITTER_NAME="selftest", GIT_COMMITTER_EMAIL="s@t")
    td = tempfile.mkdtemp(prefix="stamp-selftest-")
    src = os.path.join(td, "src")
    os.makedirs(src)
    subprocess.run(["git", "init", "-q", src], check=True, env=env)
    shas = []
    for i in range(5):
        with open(os.path.join(src, "f.txt"), "w") as f:
            f.write("line %d\n" % i)
        subprocess.run(["git", "-C", src, "add", "-A"], check=True, env=env)
        subprocess.run(["git", "-C", src, "commit", "-q", "-m", "c%d" % i],
                       check=True, env=env)
        shas.append(subprocess.run(["git", "-C", src, "rev-parse", "HEAD"],
                                   capture_output=True, text=True).stdout.strip())
    clone = os.path.join(td, "clone")
    subprocess.run(["git", "clone", "-q", "--depth", "1", "file://" + src, clone],
                   check=True, env=env)
    head = subprocess.run(["git", "-C", clone, "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()

    ok = True
    # 1. absent object: deepen finds it, and it IS an ancestor -> passes.
    assert not present(clone, shas[0]), "the shallow clone should not hold c0"
    try:
        require_ancestor(clone, shas[0], head=head, log=lambda m: None)
        print("1 PASS absent object deepened and proved an ancestor")
    except SystemExit as e:
        ok = False
        print("1 FAIL %s" % e)

    # 2. a commit that does not exist at all -> UNVERIFIED, not a verdict.
    try:
        require_ancestor(clone, "0" * 40, head=head, log=lambda m: None)
        ok = False
        print("2 FAIL a missing object was accepted")
    except Unverified as e:
        print("2 PASS missing object -> %s" % str(e)[:40])
    except SystemExit as e:
        ok = False
        print("2 FAIL a missing object was reported as a verdict: %s" % e)

    # 3. a real commit on another branch, not an ancestor -> the refusal.
    subprocess.run(["git", "-C", clone, "checkout", "-q", "-b", "side"], check=True, env=env)
    with open(os.path.join(clone, "g.txt"), "w") as f:
        f.write("side\n")
    subprocess.run(["git", "-C", clone, "add", "-A"], check=True, env=env)
    subprocess.run(["git", "-C", clone, "commit", "-q", "-m", "side"], check=True, env=env)
    side = subprocess.run(["git", "-C", clone, "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    try:
        require_ancestor(clone, side, head=head, log=lambda m: None)
        ok = False
        print("3 FAIL a non-ancestor was accepted")
    except Unverified as e:
        ok = False
        print("3 FAIL a non-ancestor was called UNVERIFIED: %s" % e)
    except SystemExit as e:
        print("3 PASS non-ancestor -> %s" % str(e)[:40])

    shutil.rmtree(td, ignore_errors=True)
    print("selftest: %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    print(__doc__)
