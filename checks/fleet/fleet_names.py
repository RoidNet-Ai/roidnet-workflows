#!/usr/bin/env python3
"""Run the name-agreement rule over every Dart repo, without cloning."""
import json, os, sys, threading, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
TOKEN = open("/home/sandbox/.vault/github-token-roidnet-ai-bcab37/password").read().strip()
OWNER = "RoidNet-Ai"; OUT = "/workspace/name_audit.jsonl"
DEADLINE = time.time() + float(os.environ.get("DEADLINE_SECONDS", "65"))
sys.path.insert(0, "/workspace/repos/roidnet-workflows/.github/scripts")
import name_gate as NG
def api(p):
    r = urllib.request.Request("https://api.github.com" + p, headers={"Authorization": "Bearer " + TOKEN, "Accept": "application/vnd.github+json", "User-Agent": "name-audit"})
    with urllib.request.urlopen(r, timeout=25) as f: return json.load(f)
def raw(repo, p):
    r = urllib.request.Request(f"https://raw.githubusercontent.com/{OWNER}/{repo}/HEAD/{p}", headers={"Authorization": "Bearer " + TOKEN, "User-Agent": "name-audit"})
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
        paths = [t["path"] for t in tree.get("tree", []) if t["type"] == "blob"]
        want = ["android/app/src/main/AndroidManifest.xml", "ios/Runner/Info.plist"]
        want += [p for p in paths if p.startswith("android/app/src/main/res/values/strings.xml")][:1]
        want += [p for p in paths if p.startswith("fastlane/metadata/android/") and p.endswith("/title.txt")][:2]
        want += [p for p in paths if p.startswith("fastlane/metadata/") and "/android/" not in p and p.endswith("/name.txt")][:2]
        texts = {}
        for p in want:
            if p in paths:
                t = raw(repo, p)
                if t is not None: texts[p] = t
        if not texts:
            rec.update({"verdict": "no-sources"}); return rec
        # feed the module the same shapes it reads from disk
        import tempfile
        root = tempfile.mkdtemp()
        for p, t in texts.items():
            fp = os.path.join(root, p)
            os.makedirs(os.path.dirname(fp), exist_ok=True)
            open(fp, "w", encoding="utf-8").write(t)
        fails, warns, notes = NG.judge(root)
        rec.update({"verdict": "mismatch" if fails else ("variant" if warns else "agree"),
                    "fails": (fails or warns)[:3],
                    "app": next((n.split(" ", 2)[-1] for n in notes if n.startswith("android label") or n.startswith("ios name")), "")})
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
mm = [r for r in rows if r["verdict"] == "mismatch"]
va = [r for r in rows if r["verdict"] == "variant"]
print("different-app mismatches:", len(mm), "| same-app variants:", len(va))
for r in mm[:10]: print("  ", r["repo"], "|", r["fails"][0][:120] if r["fails"] else "")
