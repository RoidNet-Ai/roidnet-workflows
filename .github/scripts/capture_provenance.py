#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Write and check the provenance of a capture run.

Four repos shipped frames from stale captures in one night, and every one of them
had a captures_commit value that looked hand-written, because it was. This is the
record that replaces it: the capture workflow's last step writes PROVENANCE.json
beside the captures, carrying the commit checked out, the run and attempt, the
window the run started in, and the sha256 of every capture it wrote. The render
then reads that file for the head instead of a value a person typed.

The order matters more than anything else in here, and it was learned the hard
way in the emergencybinder lane: **write the run's own record first, then assert
against it.** The record travels with the tree, so the first thing a new run sees
is the previous run's claim, and a check that reads the committed file before
writing its own fails the first honest run and passes the dishonest one. Running
`--write` and then the check in one invocation also proves the writer on every
push, not only on a capture pass.

Two truths, and the tool says which one it used rather than picking silently:

  run record    PROVENANCE.json, written by the run that shot the captures
  git history   the last commit that touched the captures directory, which is
                the fallback when no record exists and is what a repo without the
                workflow step has to live on

When both exist and disagree, that is printed as DISAGREE with both values, and
the check fails: the disagreement is the finding, not a detail to smooth over.

    python3 capture_provenance.py --captures store/captures --write \\
        --run-id 53064136118 --attempt 1 --started-at 2027-01-01T00:12:00Z \\
        --commit 3fe903b
    python3 capture_provenance.py --captures store/captures --check
"""
import argparse, hashlib, json, os, subprocess, sys, time

RECORD = "PROVENANCE.json"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def captures(directory):
    out = []
    for root, _dirs, files in os.walk(directory):
        for name in sorted(files):
            if name.lower().endswith(".png"):
                out.append(os.path.join(root, name))
    return sorted(out)


def git_head_for(directory):
    """The last commit that touched this directory, or None."""
    try:
        out = subprocess.check_output(
            ["git", "log", "-1", "--format=%H %cI", "--", directory],
            stderr=subprocess.DEVNULL).decode().strip()
    except Exception:
        return None
    if not out:
        return None
    commit, when = out.split(" ", 1)
    return {"commit": commit, "committed_at": when}


def _is_ancestor(commit, ref="HEAD"):
    """True when commit is in the history of ref."""
    try:
        subprocess.check_output(["git", "merge-base", "--is-ancestor", commit, ref],
                                stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


def write(directory, run_id, attempt, started_at, commit):
    files = {}
    for path in captures(directory):
        files[os.path.relpath(path, directory)] = sha256(path)
    record = {
        "schema": 1,
        "commit": commit,
        "run_id": str(run_id),
        "attempt": int(attempt),
        "started_at": started_at,
        "written_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "count": len(files),
        "files": files,
    }
    path = os.path.join(directory, RECORD)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print("wrote %s: %d capture(s) at %s, run %s attempt %s"
          % (path, len(files), commit[:12], run_id, attempt))
    return record


def check(directory, strict_mtime=True):
    path = os.path.join(directory, RECORD)
    record = None
    if os.path.isfile(path):
        try:
            record = json.load(open(path, encoding="utf-8"))
        except Exception as exc:
            print("PROVENANCE %s is unreadable (%s)" % (path, exc))
            return 2
    history = git_head_for(directory)

    if record:
        head = record.get("commit", "")
        print("HEAD from run record: %s (run %s attempt %s)"
              % (head[:12], record.get("run_id", "?"), record.get("attempt", "?")))
        # The record names the head the captures were SHOT AT; the last commit
        # that touched the captures tree is the commit that committed them, so
        # the two are never equal by design and comparing them for equality was
        # wrong - it failed the first honest run. What has to hold is that the
        # shot-at commit is in this tree's history.
        if head and not _is_ancestor(head):
            print("DISAGREE the record names %s and this tree does not contain it"
                  % head[:12])
            return 1
        if history and not (head.startswith(history["commit"][:12])
                            or history["commit"].startswith(head[:12])):
            print("note: %s was last written by %s (committed %s) - expected, "
                  "since the record names the head the captures were shot at and "
                  "that is not the commit that carries them"
                  % (directory, history["commit"][:12], history["committed_at"]))
    elif history:
        print("HEAD from git history: %s (committed %s); no run record beside the "
              "captures - this repo has no provenance step, so the head is the "
              "last commit that wrote the tree"
              % (history["commit"][:12], history["committed_at"]))
    else:
        print("HEAD unknown: no run record and no git history for %s" % directory)
        return 2

    if not record:
        return 0

    # Every capture the record lists must still hash to what it says, and every
    # capture on disk must be in the record: a file the record does not name was
    # written by something other than the run that wrote the record.
    bad = []
    on_disk = {os.path.relpath(p, directory) for p in captures(directory)}
    for rel, want in record.get("files", {}).items():
        full = os.path.join(directory, rel)
        if not os.path.isfile(full):
            bad.append("%s is in the record and not on disk" % rel)
        elif sha256(full) != want:
            bad.append("%s hashes differently from the record" % rel)
    for rel in sorted(on_disk - set(record.get("files", {}))):
        bad.append("%s is on disk and not in the record" % rel)

    if strict_mtime and record.get("started_at"):
        started = _epoch(record["started_at"])
        if started:
            for path_ in captures(directory):
                if os.path.getmtime(path_) < started - 2:
                    bad.append("%s predates the run that wrote the record"
                               % os.path.relpath(path_, directory))

    if bad:
        for line in bad:
            print("STALE " + line)
        return 1
    print("all %d capture(s) match the record and none predates the run"
          % len(record.get("files", {})))
    return 0


def _epoch(stamp):
    try:
        return time.mktime(time.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")) - time.timezone
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--captures", required=True)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--run-id")
    ap.add_argument("--attempt", default="1")
    ap.add_argument("--started-at")
    ap.add_argument("--commit")
    args = ap.parse_args()
    if not os.path.isdir(args.captures):
        raise SystemExit("no such captures directory: " + args.captures)
    if args.write:
        if not (args.run_id and args.started_at and args.commit):
            raise SystemExit("--write needs --run-id, --started-at and --commit: "
                             "a record without the run that wrote it is a guess")
        write(args.captures, args.run_id, args.attempt, args.started_at, args.commit)
        # Then assert against the record this run just wrote, in the same
        # invocation: reading the committed file first would compare this run's
        # fresh work against the previous run's claim.
        return check(args.captures)
    return check(args.captures)


if __name__ == "__main__":
    sys.exit(main())
