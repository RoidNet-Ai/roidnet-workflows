#!/usr/bin/env python3
"""Is the capture guard where the harnesses are?

checks/capture_guard.py refuses a capture harness that returns early when the
frame it wants already exists - the line that made a capture run write nothing
and report success in nine repos. Its self-test proves it goes red when the block
is deleted, and prepush_gate.sh runs it as step 3c.

The question this answers: does it run anywhere near the harnesses? App repos are
not clones of the gate repo, so the file is either copied into them or it is not
there at all. Per repo: is checks/capture_guard.py present, is checks/prepush_gate.sh
present, does a capture harness exist (a test file that draws with toImage and
finds it through a RepaintBoundary), and does any of those harnesses still carry
the early return the guard refuses.

Usage:
    fleet_capture_guard.py
    DEADLINE_SECONDS=100 fleet_capture_guard.py
"""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

OWNER = os.environ.get("OWNER", "RoidNet-Ai")
OUT = os.environ.get("OUT", "/workspace/capture_guard_audit.jsonl")
DEADLINE = time.time() + float(os.environ.get("DEADLINE_SECONDS", "100"))
TOKEN_PATH = os.environ.get(
    "GITHUB_TOKEN_PATH", "/home/sandbox/.vault/github-token-roidnet-ai-bcab37/password")
EARLY_RETURN = re.compile(
    r"if\s*\(\s*(?:await\s+)?(?:File|Directory)\s*\([^)]*\)\s*\.existsSync\(\)\s*\)\s*\{?\s*return\s*;")
TOIMAGE = re.compile(r"toImage\s*\(")
BOUNDARY = re.compile(r"RepaintBoundary")
_TOK = None


def headers():
    global _TOK
    if _TOK is None:
        _TOK = open(TOKEN_PATH).read().strip()
    return {"Authorization": "Bearer " + _TOK, "Accept": "application/vnd.github+json",
            "User-Agent": "capture-guard-audit"}


def api(path):
    req = urllib.request.Request("https://api.github.com" + path, headers=headers())
    with urllib.request.urlopen(req, timeout=30) as f:
        return json.load(f)


def raw(repo, path):
    req = urllib.request.Request(
        f"https://raw.githubusercontent.com/{OWNER}/{repo}/HEAD/{path}", headers=headers())
    try:
        with urllib.request.urlopen(req, timeout=25) as f:
            return f.read().decode("utf-8", "replace")
    except urllib.error.HTTPError:
        return None


def one(repo):
    if time.time() > DEADLINE:
        return None
    rec = {"repo": repo}
    rec["has_capture_guard"] = raw(repo, "checks/capture_guard.py") is not None
    rec["has_prepush_gate"] = raw(repo, "checks/prepush_gate.sh") is not None
    try:
        tree = api(f"/repos/{OWNER}/{repo}/git/trees/HEAD?recursive=1")
    except urllib.error.HTTPError as e:
        rec.update(verdict="error", error=f"tree {e.code}")
        return rec
    except Exception as e:  # noqa: BLE001
        rec.update(verdict="error", error=str(e)[:60])
        return rec
    tests = [t["path"] for t in tree.get("tree", [])
             if t.get("type") == "blob" and t["path"].startswith("test/")
             and t["path"].endswith(".dart")]
    harnesses, offenders = [], []
    for p in tests:
        text = raw(repo, p)
        if text is None:
            continue
        if TOIMAGE.search(text) and BOUNDARY.search(text):
            harnesses.append(p)
            if EARLY_RETURN.search(text):
                offenders.append(p)
    rec["harnesses"] = len(harnesses)
    rec["harness_files"] = harnesses[:8]
    rec["early_return"] = offenders[:8]
    rec["guarded"] = rec["has_capture_guard"]
    if not harnesses:
        rec["verdict"] = "no-harness"
    elif rec["has_capture_guard"]:
        rec["verdict"] = "harness+guard"
    else:
        rec["verdict"] = "harness-no-guard"
    return rec


def seen():
    s = set()
    if os.path.exists(OUT):
        for line in open(OUT):
            try:
                s.add(json.loads(line)["repo"])
            except Exception:  # noqa: BLE001
                pass
    return s


def main():
    repos, page = [], 1
    while True:
        try:
            batch = api(f"/orgs/{OWNER}/repos?per_page=100&page={page}&type=all")
        except Exception:  # noqa: BLE001
            break
        if not batch:
            break
        repos += [r["name"] for r in batch]
        page += 1
    repos = list(dict.fromkeys(repos))
    done = seen()
    todo = [r for r in repos if r not in done]
    print(f"org {len(repos)} repos, {len(done)} recorded, {len(todo)} to do", flush=True)
    lock = threading.Lock()
    with ThreadPoolExecutor(max_workers=int(os.environ.get("WORKERS", "8"))) as ex:
        for rec in ex.map(one, todo):
            if not rec:
                continue
            with lock:
                with open(OUT, "a") as fh:
                    fh.write(json.dumps(rec) + "\n")
    print("pass done at", time.strftime("%H:%M:%S"), flush=True)


if __name__ == "__main__":
    main()
