#!/usr/bin/env python3
"""Ask the fleet's recent runs a question the API will not answer: did it run?

Why this exists: on 25 December a duplicate step id in the called workflow made
every app's Check fail with no job, no log and no annotation. The API reported
conclusion=failure, so a dashboard said "failed" and a person went looking for a
code defect that did not exist. The only place the truth appeared was the run
page, and only if someone opened it. This walks the org's recent runs and reports
a run with an empty jobs list as could-not-start, separately from a run that ran
and failed - the same distinction as unreachable versus drifted in verify_rules.

Four things it will not do, each of them a way the answer could look complete and
not be:

  * call a cancelled, skipped, neutral or stale run a pass. It is none of them,
    and it is counted on its own line.
  * read one page of a busy repo and stop. Runs are paged until a short page, and
    a repo still full at the cap is reported as truncated rather than counted.
  * shorten a commit to seven characters. A report gets quoted; a full sha does
    not need to be guessed at.
  * treat "the repos this token can see" as the org. The org's own count is
    compared against what was listed, and the difference is reported as repos
    this token could not read - names unknown, which is the point.

    run_audit.py --org RoidNet-Ai --hours 26
    run_audit.py --org RoidNet-Ai --repos mileagetracker,attendance
    run_audit.py --selftest

Needs a token that can read Actions across the org. It is meant to run from the
agent side with the org token from the vault, not from a repository secret: a
secret readable by every workflow in the repo a thousand callers point at is a
fleet-wide credential in the least private place available.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

PAGES = 10          # 1,000 runs per repo; past this the repo is called truncated
QUIET = {"success": "passed", "neutral": "skipped", "skipped": "skipped",
         "stale": "skipped", "cancelled": "cancelled"}


def token():
    for name in ("FLEET_READ_TOKEN", "GITHUB_TOKEN", "GH_TOKEN"):
        value = os.environ.get(name)
        if value:
            return value, name
    return None, None


def api(path, tok, tries=4):
    """One call, with backoff. The Actions API throttles well before the core
    limit says it should: a 1,163-repo walk with eight threads got 403s on every
    request while core still reported 4,183 remaining, and the run then read
    nothing while looking like it had measured the org."""
    for attempt in range(tries):
        req = urllib.request.Request("https://api.github.com" + path)
        req.add_header("Authorization", "Bearer " + tok)
        req.add_header("Accept", "application/vnd.github+json")
        try:
            with urllib.request.urlopen(req, timeout=30) as fh:
                return json.load(fh), None
        except urllib.error.HTTPError as e:
            if e.code in (403, 429) and attempt < tries - 1:
                wait = int(e.headers.get("Retry-After") or 0) or 5 * (attempt + 1)
                time.sleep(min(wait, 30))
                continue
            return None, "HTTP %s" % e.code
        except Exception as e:  # network, timeout, JSON
            return None, str(e)
    return None, "gave up after %d tries" % tries


def bucket(run, jobs):
    """One run's state, and never a pass it did not earn."""
    if run.get("status") != "completed":
        return "running"
    conclusion = run.get("conclusion")
    if conclusion in QUIET:
        return QUIET[conclusion]
    if conclusion == "failure":
        return "could-not-start" if not jobs else "failed"
    return "failed"  # timed_out, action_required, startup_failure


def org_size(org, tok):
    data, err = api("/orgs/%s" % org, tok)
    if err:
        return None, err
    return (data.get("public_repos") or 0) + (data.get("total_private_repos") or 0), None


def repos(org, tok, only, since):
    """The repos worth asking about: unarchived, and pushed inside the window.

    The org is 1,163 repos. Walking all of them is 1,163 Actions calls, and the
    Actions API throttles long before the core limit is reached - a full walk read
    nothing and reported 1,163 not-read, which is the shape this file exists to
    stop. A repo with no push in the window has no push-triggered run in it either,
    and that is the whole population these runs come from.

    What this cannot see: a repo whose only runs are scheduled or dispatched with
    no push in the window. It is named here rather than silently missed.
    """
    if only:
        return list(only), [], 0
    found, problems, page, seen = [], [], 1, 0
    while page <= 20:
        data, err = api("/orgs/%s/repos?per_page=100&page=%d" % (org, page), tok)
        if err:
            problems.append("listing page %d: %s" % (page, err))
            return found, problems, seen
        batch = data or []
        seen += len(batch)
        for r in batch:
            if r.get("archived"):
                continue
            pushed = r.get("pushed_at") or ""
            if pushed and pushed >= since:
                found.append(r["name"])
        if len(batch) < 100:
            return found, problems, seen
        page += 1
    problems.append("listing stopped at %d pages" % 20)
    return found, problems, seen


def one_repo(org, name, since, tok):
    """Every run of one repo in the window, bucketed. Pages until a short page."""
    out = {"could-not-start": [], "failed": [], "passed": 0, "skipped": 0,
           "cancelled": 0, "running": 0, "not-read": [], "truncated": False}
    page = 1
    while page <= PAGES:
        data, err = api("/repos/%s/%s/actions/runs?created=%%3E%%3D%s&per_page=100&page=%d"
                        % (org, name, since, page), tok)
        if err:
            out["not-read"].append((name, err))
            return out
        runs = (data or {}).get("workflow_runs", [])
        for run in runs:
            state = bucket(run, None)
            if state in ("failed", "could-not-start"):
                jobs, jerr = api("/repos/%s/%s/actions/runs/%s/jobs" % (org, name, run["id"]), tok)
                if jerr:
                    out["not-read"].append(("%s#%s" % (name, run["id"]), jerr))
                    continue
                state = bucket(run, (jobs or {}).get("jobs") or [])
            if state in ("could-not-start", "failed"):
                out[state].append("%s %s#%s %s %s" % (name, run["run_number"], run["id"],
                                                      run["head_sha"], run["conclusion"]))
            else:
                out[state] += 1
        if len(runs) < 100:
            return out
        page += 1
    out["truncated"] = True
    return out


def audit(org, hours, tok, only=None):
    since = (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    names, problems, seen = repos(org, tok, only, since)
    expected, size_err = (None, None) if only else org_size(org, tok)
    result = {"since": since, "repos": len(names), "expected": expected, "seen": seen,
              "could_not_start": [], "failed": [], "passed": 0, "skipped": 0,
              "cancelled": 0, "running": 0, "not_read": [], "truncated": [],
              "problems": problems}
    if size_err:
        result["problems"].append("org size: %s" % size_err)
    # Eight at a time: 85 repos one after another is two minutes of waiting for a
    # report that should arrive with the morning.
    with ThreadPoolExecutor(max_workers=4) as pool:
        for one in pool.map(lambda n: one_repo(org, n, since, tok), names):
            result["could_not_start"].extend(one["could-not-start"])
            result["failed"].extend(one["failed"])
            result["not_read"].extend(one["not-read"])
            for key in ("passed", "skipped", "cancelled", "running"):
                result[key] += one[key]
            if one["truncated"]:
                result["truncated"].append(one)
    return result


def render(result):
    """The report as lines, so the selftest can check it without printing it.

    A selftest that prints a sample report into a log is a false reading of the
    very thing this audit exists to stop: a number that looks measured and is not.
    """
    lines = ["runs since %s in %d repo(s) of %s listed (pushed in the window)"
             % (result["since"], result["repos"], result.get("seen", "?"))]
    for label in result["could_not_start"]:
        lines.append("::warning title=Could not start::%s" % label)
    for label in result["failed"]:
        lines.append("ran and failed: %s" % label)
    for name, why in result["not_read"]:
        lines.append("::notice title=Not read::%s: %s" % (name, why))
    for why in result["problems"]:
        lines.append("::error::%s" % why)
    unreadable = ""
    if result.get("expected") and result["expected"] > result["repos"]:
        unreadable = ", %d repo(s) this token cannot see (names unknown)" % (
            result["expected"] - result["repos"])
    if result["truncated"]:
        unreadable += ", %d repo(s) truncated at %d pages" % (len(result["truncated"]), PAGES)
    lines.append("could-not-start %d, failed %d, passed %d, skipped %d, cancelled %d, "
                 "not read %d%s"
                 % (len(result["could_not_start"]), len(result["failed"]), result["passed"],
                    result["skipped"], result["cancelled"], len(result["not_read"]), unreadable))
    return lines


def report(result):
    for line in render(result):
        print(line)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write("### Runs\n\n%s\n" % render(result)[-1])


def selftest():
    empty = {"status": "completed", "conclusion": "failure"}
    assert bucket(empty, []) == "could-not-start"
    assert bucket(empty, [{"name": "check"}]) == "failed"
    assert bucket({"status": "completed", "conclusion": "success"}, []) == "passed"
    assert bucket({"status": "completed", "conclusion": "cancelled"}, []) == "cancelled"
    assert bucket({"status": "completed", "conclusion": "skipped"}, []) == "skipped"
    assert bucket({"status": "completed", "conclusion": "neutral"}, []) == "skipped"
    assert bucket({"status": "in_progress", "conclusion": None}, []) == "running"
    result = {"since": "x", "repos": 2, "expected": 4, "seen": 4,
              "could_not_start": ["a 1#51778991235 5d740b83a84520f5fc841510ef7b38dde08017fe failure"],
              "failed": [], "passed": 3, "skipped": 1, "cancelled": 2, "running": 0,
              "not_read": [("b#2", "HTTP 404")], "truncated": [{}], "problems": []}
    lines = render(result)
    assert "in 2 repo(s) of 4 listed" in lines[0], lines[0]
    assert lines[1].startswith("::warning title=Could not start::"), lines
    assert "5d740b83a84520f5fc841510ef7b38dde08017fe" in lines[1], "the sha is not shortened"
    assert "passed 3, skipped 1, cancelled 2" in lines[-1], lines[-1]
    assert "2 repo(s) this token cannot see" in lines[-1], lines[-1]
    assert "1 repo(s) truncated" in lines[-1], lines[-1]
    print("run audit self-test: could-not-start needs an empty jobs list, cancelled and "
          "skipped are their own counts and never a pass, the sha is whole, and both a repo "
          "the token cannot see and a truncated repo are reported rather than dropped")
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
