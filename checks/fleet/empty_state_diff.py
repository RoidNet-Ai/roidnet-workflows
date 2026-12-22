#!/usr/bin/env python3
"""Compare this week's empty-state sweep with last week's, and say what moved.

A table of counts is a thing nobody reads. The number that matters is not how
many apps are in each bucket: it is which apps moved, because the reader that
finds an app's home is a set of shapes taken from real trees, and an app that
changes its home shape drops out of the walk without anyone deciding that. The
only symptom is a no-home count that went up, and a count that went up is a fact
about the fleet until somebody looks at the names.

So this prints the diff, names every app that entered or left the walk, every new
failure, and exits non-zero when the fleet got worse - a new failure, or a repo
that was walked last week and is not walked this week.

    empty_state_diff.py --audit /tmp/empty_audit.jsonl \
        --snapshot checks/fleet/empty-state-snapshot.json [--write]
"""
import collections
import json
import os
import sys

VERDICTS = ("clean", "fail", "unresolved", "no-list-page", "no-home",
            "not-dart", "timeout", "error")


def load_audit(path):
    rows = {}
    for line in open(path):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        rows[r["repo"]] = r
    return rows


def load_snapshot(path):
    if not os.path.exists(path):
        return None
    try:
        return json.load(open(path))
    except ValueError:
        return None


def counts(rows):
    return collections.Counter(r["verdict"] for r in rows.values())


def main(argv):
    audit_path = "/tmp/empty_audit.jsonl"
    snapshot_path = "checks/fleet/empty-state-snapshot.json"
    write = "--write" in argv
    for i, a in enumerate(argv):
        if a == "--audit" and i + 1 < len(argv):
            audit_path = argv[i + 1]
        if a == "--snapshot" and i + 1 < len(argv):
            snapshot_path = argv[i + 1]

    rows = load_audit(audit_path)
    now = counts(rows)
    old_snap = load_snapshot(snapshot_path)
    old = collections.Counter(old_snap["counts"]) if old_snap else collections.Counter()
    old_repos = old_snap["repos"] if old_snap and "repos" in old_snap else {}

    print("empty state: %d repo(s) this run" % len(rows))
    for v in VERDICTS:
        if now.get(v) or old.get(v):
            print("  %-14s %5d  (%+d)" % (v, now.get(v, 0), now.get(v, 0) - old.get(v, 0)))

    problems = []
    if old_snap:
        left = [name for name, v in old_repos.items()
                if v != "no-home" and name in rows and rows[name]["verdict"] == "no-home"]
        joined = [name for name, v in old_repos.items()
                  if v == "no-home" and name in rows
                  and rows[name]["verdict"] in ("clean", "fail", "unresolved",
                                                "no-list-page")]
        gone = [name for name in old_repos if name not in rows]
        new_fails = [name for name, r in rows.items()
                     if r["verdict"] == "fail" and old_repos.get(name) != "fail"]
        fixed = [name for name, r in rows.items()
                 if r["verdict"] != "fail" and old_repos.get(name) == "fail"]
        for label, names in (("left the walk", left), ("joined the walk", joined),
                             ("no longer in the fleet", gone),
                             ("new failure", new_fails),
                             ("no longer failing", fixed)):
            if names:
                print("  %s: %d - %s" % (label, len(names), ", ".join(sorted(names)[:20])))
        if left:
            problems.append("%d app(s) left the walk: %s" % (len(left), ", ".join(sorted(left)[:20])))
        if new_fails:
            problems.append("%d new failure(s): %s" % (len(new_fails), ", ".join(sorted(new_fails)[:20])))
        if not (left or joined or gone or new_fails or fixed):
            print("  no repo changed verdict since %s" % old_snap.get("date", "the last run"))
    else:
        print("  first run: no snapshot to compare against")

    for name, r in sorted(rows.items()):
        if r["verdict"] == "fail":
            for f in r.get("findings", []):
                print('  FAIL %s | %s | %s | "%s"' % (name, f.get("route", ""),
                                                      f.get("page", ""), f.get("says", "")))

    if write:
        import datetime
        snap = {
            "date": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"),
            "counts": dict(now),
            "repos": {name: r["verdict"] for name, r in rows.items()},
        }
        with open(snapshot_path, "w") as fh:
            json.dump(snap, fh, indent=0, sort_keys=True)
            fh.write("\n")
        print("snapshot written to %s" % snapshot_path)

    if problems:
        for p in problems:
            print("::error::empty state: %s" % p)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
