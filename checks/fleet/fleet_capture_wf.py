#!/usr/bin/env python3
"""Of the apps with committed frames, which have a workflow that captures them."""
import json, os, re, sys, threading, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
TOKEN = open("/home/sandbox/.vault/github-token-roidnet-ai-bcab37/password").read().strip()
OWNER = "RoidNet-Ai"; OUT = "/workspace/capture_wf_audit.jsonl"
DEADLINE = time.time() + float(os.environ.get("DEADLINE_SECONDS", "55"))
HINT = re.compile(r"(screenshot|image|store|shot|capture|art)", re.I)
MARK = re.compile(r"(--update-goldens|screenshot_test|store_shots|shots_test|make_art|make_frames|make_screens|goldens)", re.I)
def api(p):
    r = urllib.request.Request("https://api.github.com" + p, headers={"Authorization": "Bearer " + TOKEN, "Accept": "application/vnd.github+json", "User-Agent": "cap-audit"})
    with urllib.request.urlopen(r, timeout=25) as f: return json.load(f)
def raw(repo, p):
    r = urllib.request.Request(f"https://raw.githubusercontent.com/{OWNER}/{repo}/HEAD/{p}", headers={"Authorization": "Bearer " + TOKEN, "User-Agent": "cap-audit"})
    try:
        with urllib.request.urlopen(r, timeout=25) as f: return f.read().decode("utf-8", "replace")
    except urllib.error.HTTPError: return None
def seen():
    s = set()
    if os.path.exists(OUT):
        for l in open(OUT):
            try: s.add(json.loads(l)["repo"])
            except Exception: pass
    return s
def one(repo):
    if time.time() > DEADLINE: return None
    rec = {"repo": repo}
    try:
        tree = api(f"/repos/{OWNER}/{repo}/git/trees/HEAD?recursive=1")
        wfs = [t["path"] for t in tree.get("tree", []) if t["type"] == "blob" and t["path"].startswith(".github/workflows/") and t["path"].endswith((".yml", ".yaml"))]
        if not wfs:
            rec.update({"verdict": "no-workflows"}); return rec
        cand = [p for p in wfs if HINT.search(os.path.basename(p))] or wfs[:8]
        hit = []
        for p in cand[:10]:
            t = raw(repo, p) or ""
            if MARK.search(t):
                hit.append(os.path.basename(p))
        rec.update({"verdict": "captures" if hit else "no-capture", "workflows": hit[:3], "total": len(wfs)})
    except Exception as e:
        rec.update({"verdict": "error", "error": str(e)[:100]})
    return rec
repos = [l.strip() for l in open("/tmp/withframes.txt") if l.strip()]
done = seen(); todo = [r for r in repos if r not in done]
print(f"queue {len(repos)}, already {len(done)}", flush=True)
lock = threading.Lock()
with ThreadPoolExecutor(max_workers=8) as ex:
    for rec in ex.map(one, todo):
        if not rec: continue
        with lock:
            open(OUT, "a").write(json.dumps(rec) + "\n")
import collections
rows = [json.loads(l) for l in open(OUT)]
print("recorded", len(rows), collections.Counter(r["verdict"] for r in rows).most_common())
