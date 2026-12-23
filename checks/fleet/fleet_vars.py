#!/usr/bin/env python3
"""Which repositories set an Actions variable, and which of them set TEST_TRUTH.

The reusable check reads `${{ vars.TEST_TRUTH || 'audit' }}`, so a repo is in
block mode only if that repository (or the org) sets the variable. This asks every
repo for its own variables; org-level ones are not readable with this token, so a
repo that sets nothing here can still inherit one, and that limit is reported
rather than guessed at.

Usage:
    fleet_vars.py
"""
import json
import os
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

OWNER = os.environ.get("OWNER", "RoidNet-Ai")
OUT = os.environ.get("OUT", "/workspace/vars_audit.jsonl")
DEADLINE = time.time() + float(os.environ.get("DEADLINE_SECONDS", "100"))
TOKEN_PATH = os.environ.get(
    "GITHUB_TOKEN_PATH", "/home/sandbox/.vault/github-token-roidnet-ai-bcab37/password")
_TOK = None


def headers():
    global _TOK
    if _TOK is None:
        _TOK = open(TOKEN_PATH).read().strip()
    return {"Authorization": "Bearer " + _TOK, "Accept": "application/vnd.github+json",
            "User-Agent": "vars-audit"}


def api(path):
    req = urllib.request.Request("https://api.github.com" + path, headers=headers())
    with urllib.request.urlopen(req, timeout=25) as f:
        return json.load(f)


def one(repo):
    if time.time() > DEADLINE:
        return None
    rec = {"repo": repo}
    try:
        d = api(f"/repos/{OWNER}/{repo}/actions/variables?per_page=100")
        rec["variables"] = {v["name"]: v.get("value") for v in d.get("variables", [])}
    except urllib.error.HTTPError as e:
        rec.update(error=f"{e.code}")
    except Exception as e:  # noqa: BLE001
        rec.update(error=str(e)[:60])
    return rec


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
    done = set()
    if os.path.exists(OUT):
        for line in open(OUT):
            try:
                done.add(json.loads(line)["repo"])
            except Exception:  # noqa: BLE001
                pass
    todo = [r for r in repos if r not in done]
    if not repos:
        todo = []
    print(f"{len(todo)} repo(s) to ask of {len(repos)}", flush=True)
    lock = threading.Lock()
    with ThreadPoolExecutor(max_workers=int(os.environ.get("WORKERS", "6"))) as ex:
        for rec in ex.map(one, todo):
            if not rec:
                continue
            with lock:
                with open(OUT, "a") as fh:
                    fh.write(json.dumps(rec) + "\n")
    print("pass done at", time.strftime("%H:%M:%S"), flush=True)


if __name__ == "__main__":
    main()
