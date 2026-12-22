#!/usr/bin/env python3
"""Count the apps whose test suite reports skipped tests."""
import json, os, re, sys, threading, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
TOKEN = open("/home/sandbox/.vault/github-token-roidnet-ai-bcab37/password").read().strip()
OWNER = "RoidNet-Ai"; OUT = "/workspace/skip_audit.jsonl"
DEADLINE = time.time() + float(os.environ.get("DEADLINE_SECONDS", "70"))
SKIP = re.compile(r"\bskip:\s*([^,\n\)]+)")
def api(p):
    r = urllib.request.Request("https://api.github.com" + p, headers={"Authorization": "Bearer " + TOKEN, "Accept": "application/vnd.github+json", "User-Agent": "skip-audit"})
    with urllib.request.urlopen(r, timeout=25) as f: return json.load(f)
def raw(repo, p):
    r = urllib.request.Request(f"https://raw.githubusercontent.com/{OWNER}/{repo}/HEAD/{p}", headers={"Authorization": "Bearer " + TOKEN, "User-Agent": "skip-audit"})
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
        tests = [t["path"] for t in tree.get("tree", []) if t["type"] == "blob" and t["path"].startswith("test/") and t["path"].endswith(".dart")]
        if not tests:
            rec["verdict"] = "no-tests"; return rec
        hits, files = 0, 0
        for p in tests[:40]:
            t = raw(repo, p) or ""
            m = SKIP.findall(t)
            if m:
                files += 1
                hits += len(m)
        rec.update({"verdict": "skips" if hits else "clean", "skip_uses": hits, "files": files, "test_files": len(tests)})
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
sk = [r for r in rows if r["verdict"] == "skips"]
print("apps with skip:", len(sk), "skip uses:", sum(r["skip_uses"] for r in sk))
for r in sorted(sk, key=lambda r: -r["skip_uses"])[:12]: print(" ", r["repo"], r["skip_uses"], f'({r["files"]}/{r["test_files"]} files)')
