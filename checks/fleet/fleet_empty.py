#!/usr/bin/env python3
"""Run the empty-state rule over every Dart repo in the organisation.

The gate is empty_state.py; this is the sweep that says what it finds across the
fleet. Each repo is fetched as a tarball, analysed in a throwaway directory and
deleted, and one line per repo is appended to /workspace/empty_audit.jsonl. The
script resumes from that file, so a pass that does not fit one command window
continues where it stopped.

    DEADLINE_SECONDS=100 python3 fleet_empty.py

Rows: {"repo", "verdict": clean|fail|unresolved|error, "walked": n,
"findings": [{page, route, set, verdict, says, frame}], "error": str}
"""
import collections
import io
import json
import os
import sys
import socket
import tarfile
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

socket.setdefaulttimeout(25)
TOKEN = open("/home/sandbox/.vault/github-token-roidnet-ai-bcab37/password").read().strip()
OWNER = "RoidNet-Ai"
OUT = "/workspace/empty_audit.jsonl"
WORK = "/tmp/fleet_apps"
DEADLINE = time.time() + float(os.environ.get("DEADLINE_SECONDS", "100"))
sys.path.insert(0, "/workspace/wf/.github/scripts")
import empty_state as es  # noqa: E402

LOCK = threading.Lock()


def api(path):
    req = urllib.request.Request(
        "https://api.github.com" + path,
        headers={"Authorization": "Bearer " + TOKEN,
                 "Accept": "application/vnd.github+json",
                 "User-Agent": "empty-audit"})
    with urllib.request.urlopen(req, timeout=40) as fh:
        return json.load(fh)


def repos():
    out = []
    page = 1
    while True:
        batch = api("/orgs/%s/repos?per_page=100&page=%d" % (OWNER, page))
        if not batch:
            break
        for r in batch:
            if r.get("archived"):
                continue
            out.append(r["name"])
        if len(batch) < 100:
            break
        page += 1
    return out


def tarball(repo, dest):
    req = urllib.request.Request(
        "https://api.github.com/repos/%s/%s/tarball/HEAD" % (OWNER, repo),
        headers={"Authorization": "Bearer " + TOKEN, "User-Agent": "empty-audit"})
    with urllib.request.urlopen(req, timeout=25) as fh:
        data = fh.read()
    tf = tarfile.open(fileobj=io.BytesIO(data))
    os.makedirs(dest, exist_ok=True)
    for m in tf.getmembers():
        parts = m.name.split("/", 1)
        if len(parts) < 2 or m.isdir():
            continue
        m.name = parts[1]
        tf.extract(m, dest)


def has_dart(repo):
    """Only repos with a Dart tree are walked; a repo of PNGs is not an app."""
    try:
        tree = api("/repos/%s/%s/git/trees/HEAD?recursive=1" % (OWNER, repo))
    except urllib.error.HTTPError:
        return False
    return any(t["path"].endswith(".dart") and t["path"].startswith("lib/")
               for t in tree.get("tree", []))


def one(repo):
    if time.time() > DEADLINE:
        return None
    rec = {"repo": repo}
    dest = os.path.join(WORK, repo)
    try:
        tarball(repo, dest)
        findings, notes = es.analyse(dest)
        stats = {"walked": 0, "resolved": 0, "drawn": 0}
        for n in notes:
            if n.startswith("stats: "):
                for part in n[7:].split():
                    k, _, v = part.partition("=")
                    if v.isdigit():
                        stats[k] = int(v)
        fails = [f for f in findings if f["route"] in ("home", "store-frame")]
        rec.update(stats)
        if fails:
            rec["verdict"] = "fail"
        elif stats["walked"] == 0:
            rec["verdict"] = "no-home"
        elif stats["drawn"] == 0:
            rec["verdict"] = "no-list-page"
        elif stats["resolved"] == 0:
            rec["verdict"] = "unresolved"
        else:
            rec["verdict"] = "clean"
        rec["findings"] = [{k: f.get(k, "") for k in
                            ("page", "file", "route", "set", "verdict", "says", "frame")}
                           for f in fails]
        if not fails and findings:
            rec["audit"] = len(findings)
        if any("no lib/" in n for n in notes):
            rec["verdict"] = "not-dart"
    except Exception as exc:  # a repo that will not fetch is named, not skipped
        rec["verdict"] = "error"
        rec["error"] = str(exc)[:200]
    finally:
        if os.path.isdir(dest):
            import shutil
            shutil.rmtree(dest, ignore_errors=True)
    return rec


def seen():
    done = set()
    if os.path.exists(OUT):
        for line in open(OUT):
            try:
                done.add(json.loads(line)["repo"])
            except Exception:
                pass
    return done


def main():
    all_repos = repos()
    done = seen()
    todo = [r for r in all_repos if r not in done]
    print("queue %d, already %d" % (len(todo), len(done)), flush=True)
    os.makedirs(WORK, exist_ok=True)
    with ThreadPoolExecutor(max_workers=8) as ex:
        for rec in ex.map(one, todo):
            if not rec:
                continue
            with LOCK:
                with open(OUT, "a") as fh:
                    fh.write(json.dumps(rec) + "\n")
    rows = [json.loads(line) for line in open(OUT)]
    print("recorded", len(rows),
          collections.Counter(r["verdict"] for r in rows).most_common())
    for r in rows:
        if r["verdict"] == "fail":
            for f in r["findings"]:
                print("  %s | %s | %s | %s" % (r["repo"], f["route"], f["page"], f["says"][:90]))


if __name__ == "__main__":
    main()
