#!/usr/bin/env python3
"""Ask the fleet's recent runs a question the API will not answer: did it run?

Why this exists: on 25 December a duplicate step id in the called workflow made
every app's Check fail with no job, no log and no annotation. The API reported
conclusion=failure, so a dashboard said "failed" and a person went looking for a
code defect that did not exist. The only place the truth appeared was the run
page, and only if someone opened it. This walks the org's recent runs and reports
a run with an empty jobs list as could-not-start, separately from a run that ran
and failed - the same distinction as unreachable versus drifted in verify_rules.

    run_audit.py --org RoidNet-Ai --hours 26
    run_audit.py --org RoidNet-Ai --repos mileagetracker,attendance
    run_audit.py --selftest

Needs a token that can read Actions across the org: GITHUB_TOKEN from inside one
repo cannot see another repo's runs, so the scheduled workflow reads
secrets.FLEET_READ_TOKEN and says so plainly when it is absent. A run it could
not read is counted as not-read, never as passed.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

try:
    from check_workflows import classify
except ImportError:  # run from somewhere else
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from check_workflows import classify

QUIET = ("success", "neutral", "skipped", "cancelled", "stale")


def token():
    for name in ("FLEET_READ_TOKEN", "GITHUB_TOKEN", "GH_TOKEN"):
        value = os.environ.get(name)
        if value:
            return value, name
    return None, None


def api(path, tok):
    req = urllib.request.Request("https://api.github.com" + path)
    req.add_header("Authorization", "Bearer " + tok)
    req.add_header("Accept", "application/vnd.github+json")
    try:
        with urllib.request.urlopen(req, timeout=30) as fh:
            return json.load(fh), None
    except urllib.error.HTTPError as e:
        return None, "HTTP %s" % e.code
    except Exception as e:  # network, timeout, JSON
        return None, str(e)


def repos(org, tok, only):
    if only:
        return list(only), []
    found, problems, page = [], [], 1
    while True:
        data, err = api("/orgs/%s/repos?per_page=100&page=%d" % (org, page), tok)
        if err:
            problems.append("%s: %s" % (org, err))
            return found, problems
        batch = data or []
        found.extend(r["name"] for r in batch if not r.get("archived"))
        if len(batch) < 100:
            return found, problems
        page += 1


def one_repo(org, name, since, tok):
    """Every run of one repo in the window, already classified."""
    could_not_start, failed, not_read, passed = [], [], [], 0
    data, err = api("/repos/%s/%s/actions/runs?created=%%3E%%3D%s&per_page=100"
                    % (org, name, since), tok)
    if err:
        return [], [], 0, [(name, err)]
    runs = (data or {}).get("workflow_runs", [])
    for run in runs:
        if run.get("conclusion") in QUIET:
            passed += 1
            continue
        jobs, err = api("/repos/%s/%s/actions/runs/%s/jobs" % (org, name, run["id"]), tok)
        if err:
            not_read.append(("%s#%s" % (name, run["id"]), err))
            continue
        state = classify(run, (jobs or {}).get("jobs") or [])
        label = "%s %s#%s %s %s" % (name, run["run_number"], run["id"],
                                    run["head_sha"][:7], run["conclusion"])
        if state == "could-not-start":
            could_not_start.append(label)
        elif state == "failed":
            failed.append(label)
        elif state == "passed":
            passed += 1
    return could_not_start, failed, passed, not_read


def audit(org, hours, tok, only=None):
    since = (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    names, problems = repos(org, tok, only)
    could_not_start, failed, not_read = [], [], []
    passed = 0
    # Eight at a time: 85 repos one after another is two minutes of waiting for a
    # report that should arrive with the morning, and the API is happy with this.
    with ThreadPoolExecutor(max_workers=8) as pool:
        for cns, bad, ok, missed in pool.map(
                lambda n: one_repo(org, n, since, tok), names):
            could_not_start.extend(cns)
            failed.extend(bad)
            passed += ok
            not_read.extend(missed)
    return {
        "since": since,
        "repos": len(names),
        "could_not_start": could_not_start,
        "failed": failed,
        "passed": passed,
        "not_read": not_read,
        "problems": problems,
    }


def render(result):
    """The report as lines, so the selftest can check it without printing it.

    A selftest that prints a sample report into a CI log is a false reading of the
    very thing this audit exists to stop: a number that looks measured and is not.
    """
    lines = ["runs since %s across %d repo(s)" % (result["since"], result["repos"])]
    for label in result["could_not_start"]:
        lines.append("::warning title=Could not start::%s" % label)
    for label in result["failed"]:
        lines.append("ran and failed: %s" % label)
    for name, why in result["not_read"]:
        lines.append("::notice title=Not read::%s: %s" % (name, why))
    for why in result["problems"]:
        lines.append("::error::%s" % why)
    lines.append("could-not-start %d, failed %d, passed %d, not read %d"
                 % (len(result["could_not_start"]), len(result["failed"]),
                    result["passed"], len(result["not_read"])))
    return lines


def report(result):
    for line in render(result):
        print(line)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write("### Runs\n\n**could-not-start %d**, failed %d, passed %d, not read %d\n\n"
                     % (len(result["could_not_start"]), len(result["failed"]),
                        result["passed"], len(result["not_read"])))
            for label in result["could_not_start"]:
                fh.write("- could not start: `%s`\n" % label)


def selftest():
    empty = {"status": "completed", "conclusion": "failure"}
    assert classify(empty, []) == "could-not-start"
    assert classify(empty, [{"name": "check"}]) == "failed"
    assert classify({"status": "completed", "conclusion": "success"}, []) == "passed"
    assert classify({"status": "in_progress", "conclusion": None}, []) == "running"
    result = {"since": "x", "repos": 2, "could_not_start": ["a#1 51778991235 5d740b8 failure"],
              "failed": [], "passed": 3, "not_read": [("b#2", "HTTP 404")], "problems": []}
    lines = render(result)
    assert lines[1].startswith("::warning title=Could not start::"), lines
    assert lines[-1] == "could-not-start 1, failed 0, passed 3, not read 1", lines
    print("run audit self-test: an empty jobs list is could-not-start and never failed, "
          "a run that ran and failed is separate, and a run that could not be read is "
          "counted as not read rather than as passed")
    return 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    org = argv[argv.index("--org") + 1] if "--org" in argv else "RoidNet-Ai"
    hours = int(argv[argv.index("--hours") + 1]) if "--hours" in argv else 26
    only = None
    if "--repos" in argv:
        only = [r.strip() for r in argv[argv.index("--repos") + 1].split(",") if r.strip()]
    tok, source = token()
    if not tok:
        print("::notice title=Not measurable::no token that can read Actions across the "
              "org (FLEET_READ_TOKEN); this audit read nothing, which is not a pass")
        return 0
    print("reading as %s" % source)
    result = audit(org, hours, tok, only)
    report(result)
    if "--fail-on-could-not-start" in argv and result["could_not_start"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
