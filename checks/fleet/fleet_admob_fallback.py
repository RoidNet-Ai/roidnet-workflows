#!/usr/bin/env python3
"""Count the apps that fall back to Google's sample AdMob app id in a release.

The sample app id `ca-app-pub-3940256099942544~3347511713` is a test id. A release
built with it serves test ads to real users and is invalid traffic under AdMob's
policy - the kind that gets an account limited. auscitizenshiptest's own
compliance test refuses it unless the fallback is guarded so it cannot reach a
release build, and its build.gradle.kts does not guard it.

The question is how far the template reached. For every repo, the Android gradle
file is read raw (no API quota) and put in exactly one list:

  release-guarded   the sample id is present and the file tests the gradle task
                    names for a release build (gradle.startParameter.taskNames and
                    a Release check), so a release cannot take it
  unguarded         the sample id is present with no release check: a release
                    built without ADMob_APP_ID_ANDROID ships it
  conditional       the sample id is only chosen when the id is absent AND the
                    file fails the build for a missing id (isEmpty -> throw), so
                    the fallback is unreachable in practice
  none              no sample id in the Android gradle file
  no-gradle         no android/app/build.gradle(.kts)

Usage:
    fleet_admob_fallback.py
    DEADLINE_SECONDS=100 fleet_admob_fallback.py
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
OUT = os.environ.get("OUT", "/workspace/admob_audit.jsonl")
DEADLINE = time.time() + float(os.environ.get("DEADLINE_SECONDS", "100"))
SAMPLE = "ca-app-pub-3940256099942544"
RELEASE_GUARD = re.compile(r"gradle\.startParameter\.taskNames|contains\(\"Release\"|contains\('Release'")
FAIL_ON_MISSING = re.compile(r"isEmpty\(\)\s*\)?\s*\{?[^}]{0,200}(throw|error\()", re.S)
TOKEN_PATH = os.environ.get(
    "GITHUB_TOKEN_PATH", "/home/sandbox/.vault/github-token-roidnet-ai-bcab37/password")
_TOK = None


def headers():
    global _TOK
    if _TOK is None:
        _TOK = open(TOKEN_PATH).read().strip()
    return {"Authorization": "Bearer " + _TOK, "Accept": "application/vnd.github+json",
            "User-Agent": "fleet-admob"}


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
    text = None
    for p in ("android/app/build.gradle.kts", "android/app/build.gradle"):
        text = raw(repo, p)
        if text is not None:
            rec["path"] = p
            break
    if text is None:
        rec["verdict"] = "no-gradle"
        return rec
    rec["sample_id"] = SAMPLE in text
    if SAMPLE not in text:
        rec["verdict"] = "none"
        return rec
    guarded = bool(RELEASE_GUARD.search(text))
    fails_missing = bool(FAIL_ON_MISSING.search(text))
    rec["release_guard"] = guarded
    rec["fails_on_missing"] = fails_missing
    if guarded:
        rec["verdict"] = "release-guarded"
    elif fails_missing:
        rec["verdict"] = "conditional"
    else:
        rec["verdict"] = "unguarded"
    m = re.search(r"^.*" + re.escape(SAMPLE) + r".*$", text, re.M)
    rec["line"] = m.group(0).strip()[:160] if m else ""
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
    if not repos:
        todo = []
    print(f"org {len(repos)} repos, {len(done)} recorded, {len(todo)} to do", flush=True)
    lock = threading.Lock()
    with ThreadPoolExecutor(max_workers=int(os.environ.get("WORKERS", "12"))) as ex:
        for rec in ex.map(one, todo):
            if not rec:
                continue
            with lock:
                with open(OUT, "a") as fh:
                    fh.write(json.dumps(rec) + "\n")
    print("pass done at", time.strftime("%H:%M:%S"), flush=True)


if __name__ == "__main__":
    main()
