#!/usr/bin/env python3
"""The same question as fleet_flag_skips.py, answered over git.

Written because the REST API answered 403 for 386 of the fleet's 1,164 repos
after one pass at 24 workers - a secondary rate limit, not a fact about those
apps. A tree call per repo is what spent the quota, and the answer for those
repos would otherwise be "unknown" because of how they were asked, not because
of anything in them.

This asks the git host instead: a depth-1 partial clone with sparse checkout of
test/ and .github/workflows, so only the files the classifier reads are
transferred. No REST call is made. Same classifier, same output rows, same
.jsonl, so a repo scanned here and a repo scanned there are one list.

Usage:
    RETRY_ERRORS=1 fleet_flag_skips_git.py      # only the repos whose last row is error
    fleet_flag_skips_git.py                     # every repo not yet recorded
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fleet_flag_skips as f  # noqa: E402

DEADLINE = time.time() + float(os.environ.get("DEADLINE_SECONDS", "100"))
LOCK = threading.Lock()


def scan(repo):
    if time.time() > DEADLINE:
        return None
    rec = {"repo": repo, "via": "git"}
    tmp = tempfile.mkdtemp(prefix="ffs-")
    try:
        url = f"https://x-access-token:{f.headers()['Authorization'].split(' ', 1)[1]}@github.com/{f.OWNER}/{repo}.git"
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
        r = subprocess.run(
            ["git", "clone", "-q", "--depth", "1", "--filter=blob:none", "--sparse", url, tmp],
            capture_output=True, text=True, timeout=120, env=env)
        if r.returncode:
            msg = (r.stderr or "").strip().splitlines()
            rec.update(verdict="error", error="clone: " + (msg[-1][:100] if msg else "failed"))
            return rec
        subprocess.run(["git", "-C", tmp, "sparse-checkout", "set", "test", ".github/workflows"],
                       capture_output=True, text=True, timeout=120, env=env)
        tests, found = [], []
        tdir = os.path.join(tmp, "test")
        for dirpath, _d, names in os.walk(tdir):
            for n in names:
                if n.endswith(".dart"):
                    tests.append(os.path.relpath(os.path.join(dirpath, n), tmp).replace(os.sep, "/"))
        wdir = os.path.join(tmp, ".github", "workflows")
        calls = False
        if os.path.isdir(wdir):
            for n in sorted(os.listdir(wdir)):
                try:
                    if "flutter-check.yml" in open(os.path.join(wdir, n), encoding="utf-8",
                                                   errors="replace").read():
                        calls = True
                except OSError:
                    pass
        rec["test_files"] = len(tests)
        rec["calls_check_workflow"] = calls
        if not tests:
            rec.update(verdict="no-tests", files=[])
            return rec
        capped = sorted(tests)[: f.MAX_TEST_FILES]
        rec["capped"] = len(tests) > len(capped)
        for p in capped:
            try:
                text = open(os.path.join(tmp, p), encoding="utf-8", errors="replace").read()
            except OSError:
                found.append({"path": p, "verdict": "unreadable"})
                continue
            v, flags, ev = f.classify(p, text)
            if v != "clean":
                found.append({"path": p, "verdict": v, "flags": flags, "evidence": ev})
        rec["files"] = found
        present = {x["verdict"] for x in found}
        rec["verdict"] = next((v for v in f.ORDER if v in present), "clean")
        return rec
    except Exception as e:  # noqa: BLE001 - a fault is a recorded outcome
        rec.update(verdict="error", error=type(e).__name__ + ": " + str(e)[:80])
        return rec
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    repos = []
    page = 1
    while True:
        try:
            batch = f.api(f"/orgs/{f.OWNER}/repos?per_page=100&page={page}&type=all")
        except Exception:  # noqa: BLE001 - fall back to the names already recorded
            break
        if not batch:
            break
        repos += [r["name"] for r in batch]
        page += 1
    last = {}
    if os.path.exists(f.OUT):
        for line in open(f.OUT):
            r = json.loads(line)
            last[r["repo"]] = r["verdict"]
    if os.environ.get("RETRY_ERRORS"):
        todo = [r for r in dict.fromkeys(repos) if last.get(r) == "error"]
    else:
        todo = [r for r in dict.fromkeys(repos) if r not in last]
    if not repos:
        # the org listing itself was refused; take the repos from the .jsonl
        todo = [r for r, v in last.items() if v == "error"] if os.environ.get("RETRY_ERRORS") else []
    print(f"{len(todo)} repo(s) to scan over git", flush=True)
    with ThreadPoolExecutor(max_workers=int(os.environ.get("WORKERS", "8"))) as ex:
        for rec in ex.map(scan, todo):
            if not rec:
                continue
            with LOCK:
                with open(f.OUT, "a") as fh:
                    fh.write(json.dumps(rec) + "\n")
    print("pass done at", time.strftime("%H:%M:%S"), flush=True)


if __name__ == "__main__":
    main()
