#!/usr/bin/env python3
"""Which apps call the reusable check workflow, asked of every workflow file.

fleet_flag_skips.py answered this from the first twenty workflow files it found,
and yds - twenty-eight files, the caller in shared-check.yml - came back "does
not call it" while its own Check run proves it does. A cap on the search is the
same defect as a gate that reads one log: the answer was about how the question
was asked. This reads every workflow file, over git, for the repos that need it.

Usage:
    REPOS_FROM=flag-guarded fleet_callers.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fleet_flag_skips as f  # noqa: E402

OUT = os.environ.get("CALLERS_OUT", "/workspace/callers.jsonl")
DEADLINE = time.time() + float(os.environ.get("DEADLINE_SECONDS", "100"))
LOCK = threading.Lock()


def one(repo):
    if time.time() > DEADLINE:
        return None
    tmp = tempfile.mkdtemp(prefix="callers-")
    try:
        tok = f.headers()["Authorization"].split(" ", 1)[1]
        url = f"https://x-access-token:{tok}@github.com/{f.OWNER}/{repo}.git"
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
        r = subprocess.run(["git", "clone", "-q", "--depth", "1", "--filter=blob:none",
                            "--sparse", url, tmp], capture_output=True, text=True,
                           timeout=90, env=env)
        if r.returncode:
            return {"repo": repo, "calls_check_workflow": None}
        subprocess.run(["git", "-C", tmp, "sparse-checkout", "set", ".github/workflows"],
                       capture_output=True, text=True, timeout=90, env=env)
        wdir = os.path.join(tmp, ".github", "workflows")
        calls = False
        if os.path.isdir(wdir):
            for n in sorted(os.listdir(wdir)):
                try:
                    if "flutter-check.yml" in open(os.path.join(wdir, n),
                                                   encoding="utf-8", errors="replace").read():
                        calls = True
                except OSError:
                    pass
        return {"repo": repo, "calls_check_workflow": calls}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    last = {}
    for line in open(f.OUT):
        r = json.loads(line)
        last[r["repo"]] = r
    want = os.environ.get("REPOS_FROM", "flag-guarded")
    repos = [r for r, v in last.items()
             if want == "all" or v["verdict"].startswith(want)]
    done = set()
    if os.path.exists(OUT):
        for line in open(OUT):
            try:
                done.add(json.loads(line)["repo"])
            except Exception:  # noqa: BLE001
                pass
    todo = [r for r in repos if r not in done]
    print(f"{len(todo)} repo(s) to ask", flush=True)
    with ThreadPoolExecutor(max_workers=int(os.environ.get("WORKERS", "12"))) as ex:
        for rec in ex.map(one, todo):
            if not rec:
                continue
            with LOCK:
                with open(OUT, "a") as fh:
                    fh.write(json.dumps(rec) + "\n")
    print("pass done at", time.strftime("%H:%M:%S"), flush=True)


if __name__ == "__main__":
    main()
