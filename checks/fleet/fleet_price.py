#!/usr/bin/env python3
"""Static scan: which apps' store-set copy carries a price or free claim."""
import ast, json, os, re, sys, threading, time, urllib.request, urllib.error

_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (os.path.join(_HERE, '..', '..', '.github', 'scripts'),
              os.path.join(_HERE, '..', '.github', 'scripts')):
    if os.path.isfile(os.path.join(_cand, 'frame_paths.py')):
        sys.path.insert(0, os.path.abspath(_cand))
        break
import frame_paths  # noqa: E402  (states where the frames live)
from concurrent.futures import ThreadPoolExecutor
TOKEN = open("/home/sandbox/.vault/github-token-roidnet-ai-bcab37/password").read().strip()
OWNER = "RoidNet-Ai"; OUT = "/workspace/price_audit.jsonl"
DEADLINE = time.time() + float(os.environ.get("DEADLINE_SECONDS", "70"))
CLAIM = re.compile(r"\bfree\b|\bfor free\b|\bno cost\b|\bat no cost\b|\bcost-free\b"
                   r"|مجاني|خصم|عرض خاص|عروض|مجانا|بلا مقابل"
                   r"|(\$|£|€|SAR|AED|USD|ريال|درهم)\s?\d|(\d+[.,]\d{2})(?!\d)", re.I)
def api(p):
    r = urllib.request.Request("https://api.github.com" + p, headers={"Authorization": "Bearer " + TOKEN, "Accept": "application/vnd.github+json", "User-Agent": "price-audit"})
    with urllib.request.urlopen(r, timeout=25) as f: return json.load(f)
def raw(repo, p):
    r = urllib.request.Request(f"https://raw.githubusercontent.com/{OWNER}/{repo}/HEAD/{p}", headers={"Authorization": "Bearer " + TOKEN, "User-Agent": "price-audit"})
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
def strings(text):
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
def one(repo):
    if time.time() > DEADLINE: return None
    rec = {"repo": repo}
    try:
        tree = api(f"/repos/{OWNER}/{repo}/git/trees/HEAD?recursive=1")
        paths = [t["path"] for t in tree.get("tree", []) if t["type"] == "blob"]
        cfg = "store/sheet_config.py" in paths
        # Every layout, not just store/: the old test was p.startswith("store/"),
        # which made every fastlane frame in the fleet invisible to this count.
        frames = len(frame_paths.match_paths(paths))
        if not cfg and not frames:
            rec.update({"verdict": "no-store-set"}); return rec
        if not cfg:
            rec.update({"verdict": "unverified", "frames": frames}); return rec
        text = raw(repo, "store/sheet_config.py") or ""
        lit = "\n".join(strings(text))
        hits = sorted({m.group(0) for m in CLAIM.finditer(lit)})
        rec.update({"verdict": "claim" if hits else "clean", "frames": frames, "hits": hits[:6]})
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
cl = [r for r in rows if r["verdict"] == "claim"]
print("apps with a claim in copy:", len(cl))
for r in cl[:12]: print("  ", r["repo"], r["hits"])
