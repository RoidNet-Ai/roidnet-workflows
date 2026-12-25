#!/usr/bin/env python3
"""Refuse a workflow file that GitHub cannot parse, before it reaches main.

Why this exists: a duplicate key in flutter-android-release.yml is not a YAML
error. PyYAML keeps the last one and says nothing, GitHub rejects the whole
called workflow, and every caller's dispatch fails with "X is already defined".
That happened on 22 December with ADMOB_APP_ID and blocked 45 apps for four
minutes. A parse check on the pull request is the gate; a habit is not.

    python3 check_workflows.py [paths...]      # defaults to .github/workflows
    python3 check_workflows.py --selftest
    python3 check_workflows.py --runs OWNER/REPO [--limit N]   # reads the API

A second thing this refuses, learned the hard way on 25 December: two steps with
the same `id:` in one job. PyYAML keeps both and the file parses, so this gate
said ok - and GitHub rejects the whole workflow when it is *called*, which means
every app's Check failed to start with no job, no log, and a failure in the API
that looks exactly like a suite that ran and went red. The id was gate-31, held
by tee_pipefail; the format gate took it too and took the fleet down for twelve
minutes. So: every step id in every job of every workflow, and a run with no jobs
is reported as could-not-start rather than as a failure.
"""
import json
import os
import sys
import urllib.request
from pathlib import Path

import yaml


class DupLoader(yaml.SafeLoader):
    pass


def _construct_mapping(loader, node, deep=False):
    seen = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise yaml.constructor.ConstructorError(
                None, None, "duplicate key %r" % (key,), key_node.start_mark
            )
        seen.add(key)
    return yaml.SafeLoader.construct_mapping(loader, node, deep=deep)


DupLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping)


def files(argv):
    if argv:
        for a in argv:
            p = Path(a)
            if p.is_dir():
                yield from sorted(p.rglob("*.yml"))
                yield from sorted(p.rglob("*.yaml"))
            else:
                yield p
        return
    yield from sorted(Path(".github/workflows").rglob("*.yml"))
    yield from sorted(Path(".github/workflows").rglob("*.yaml"))


def check(path):
    text = path.read_text(encoding="utf-8")
    try:
        doc = yaml.load(text, Loader=DupLoader)
    except yaml.YAMLError as e:
        return "does not parse: %s" % e
    if not isinstance(doc, dict):
        return "is not a mapping at the top level"
    if "jobs" not in doc:
        return "has no jobs:"
    if not isinstance(doc["jobs"], dict) or not doc["jobs"]:
        return "has an empty jobs:"
    for name, job in doc["jobs"].items():
        if not isinstance(job, dict):
            return "job %r is not a mapping" % name
        uses = job.get("uses")
        steps = job.get("steps")
        if uses and steps:
            return "job %r has both uses: and steps:" % name
        if not uses and not steps:
            return "job %r has neither uses: nor steps:" % name
        if steps is not None and not isinstance(steps, list):
            return "job %r has steps: that is not a list" % name
        ids = [st.get("id") for st in steps or [] if isinstance(st, dict) and st.get("id")]
        repeated = sorted({i for i in ids if ids.count(i) > 1})
        if repeated:
            return ("job %r uses step id %s more than once - GitHub rejects the whole "
                    "workflow when it is called, and every caller then fails with no job "
                    "and no log" % (name, ", ".join(repr(i) for i in repeated)))
    return ""


def classify(run, jobs):
    """A failure is not always a failure: no jobs means it never started."""
    if run.get("status") != "completed":
        return "running"
    if run.get("conclusion") in (None, "success"):
        return "passed" if run.get("conclusion") == "success" else "running"
    if not jobs:
        return "could-not-start"
    return "failed"


def selftest():
    import tempfile

    def write(text):
        d = tempfile.mkdtemp()
        p = Path(d) / "w.yml"
        p.write_text(text, encoding="utf-8")
        return p

    good = write("on: push\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n"
                 "      - id: one\n        run: true\n      - id: two\n        run: true\n")
    dup = write("on: push\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n"
                "      - id: one\n        run: true\n      - id: one\n        run: true\n")
    across = write("on: push\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n"
                   "      - id: one\n        run: true\n  b:\n    runs-on: ubuntu-latest\n"
                   "    steps:\n      - id: one\n        run: true\n")
    assert check(good) == "", check(good)
    assert "more than once" in check(dup), check(dup)
    assert check(across) == "", "the same id in two jobs is legal: %s" % check(across)

    empty = {"status": "completed", "conclusion": "failure"}
    assert classify(empty, []) == "could-not-start"
    assert classify(empty, [{"name": "check"}]) == "failed"
    assert classify({"status": "completed", "conclusion": "success"}, []) == "passed"
    print("workflow self-test: a duplicate step id in one job is refused, the same id in "
          "two jobs is fine, and a run with no jobs reads as could-not-start rather than "
          "as failed")
    return 0


def api(path):
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        print("::error::no GITHUB_TOKEN, so no run can be read")
        return None
    req = urllib.request.Request("https://api.github.com" + path)
    req.add_header("Authorization", "Bearer " + token)
    req.add_header("Accept", "application/vnd.github+json")
    with urllib.request.urlopen(req, timeout=30) as fh:
        return json.load(fh)


def runs(argv):
    repo = argv[argv.index("--runs") + 1]
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else 20
    data = api("/repos/%s/actions/runs?per_page=%d" % (repo, limit))
    if data is None:
        return 2
    could_not_start = []
    failed = []
    for run in data.get("workflow_runs", []):
        jobs = api("/repos/%s/actions/runs/%s/jobs" % (repo, run["id"])) or {}
        state = classify(run, jobs.get("jobs") or [])
        line = "%s #%s %s %s %s" % (state, run["run_number"], run["name"],
                                    run["head_sha"][:7], run["created_at"])
        print(line)
        if state == "could-not-start":
            could_not_start.append(run["id"])
        elif state == "failed":
            failed.append(run["id"])
    print("%d could not start, %d ran and failed, %d read"
          % (len(could_not_start), len(failed), len(data.get("workflow_runs", []))))
    return 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    if "--runs" in argv:
        return runs(argv)
    bad = 0
    checked = 0
    for path in files(argv):
        if not path.is_file():
            continue
        checked += 1
        problem = check(path)
        if problem:
            bad += 1
            print("::error file=%s::%s %s" % (path, path, problem))
        else:
            print("ok %s" % path)
    if not checked:
        print("::error::No workflow files found to check.")
        return 1
    print("%d checked, %d refused" % (checked, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
