#!/usr/bin/env python3
"""Run the all-zero-seed rule over every Dart repo."""
import json, os, sys, threading, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
TOKEN = open("/home/sandbox/.vault/github-token-roidnet-ai-bcab37/password").read().strip()
OWNER = "RoidNet-Ai"; OUT = "/workspace/zero_audit.jsonl"
DEADLINE = time.time() + float(os.environ.get("DEADLINE_SECONDS", "55"))
sys.path.insert(0, "/workspace/repos/roidnet-workflows/.github/scripts")
import zero_seed as zs
def api(p):
    r = urllib.request.Request("https://api.github.com" + p, headers={"Authorization": "Bearer " + TOKEN, "Accept": "application/vnd.github+json", "User-Agent": "zero-audit"})
    with urllib.request.urlopen(r, timeout=25) as f: return json.load(f)
def raw(repo, p):
    r = urllib.request.Request(f"https://raw.githubusercontent.com/{OWNER}/{repo}/HEAD/{p}", headers={"Authorization": "Bearer " + TOKEN, "User-Agent": "zero-audit"})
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
        seeds = [t["path"] for t in tree.get("tree", []) if t["type"] == "blob"
                 and t["path"].startswith("test/") and t["path"].endswith(".dart")
                 and zs.si.SEED_NAME.search(os.path.basename(t["path"]))]
        if not seeds:
            rec.update({"verdict": "no-seed"}); return rec
        bad = []
        for p in seeds[:4]:
            text = raw(repo, p) or ""
            values, has_entries = zs.signals(text)
            if not values and not has_entries:
                continue
            if not has_entries and values and all(v == 0 for v in values):
                bad.append(p)
        rec.update({"verdict": "zero" if bad else "live", "seeds": bad[:2]})
    except Exception as e:
        rec.update({"verdict": "error", "error": str(e)[:100]})
    return rec
repos = json.load(open("/workspace/dart_repos.json"))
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
z = [r for r in rows if r["verdict"] == "zero"]
print("all-zero seeds:", len(z))
for r in z[:12]: print("  ", r["repo"])
