#!/usr/bin/env python3
"""Run the undeclared-bank rule over every Dart repo in RoidNet-Ai."""
import json, os, re, sys, threading, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

TOKEN = open("/home/sandbox/.vault/github-token-roidnet-ai-bcab37/password").read().strip() if os.path.exists("/home/sandbox/.vault/github-token-roidnet-ai-bcab37/password") else ""
OWNER = "RoidNet-Ai"
OUT = "/workspace/bank_audit.jsonl"
DEADLINE = time.time() + float(os.environ.get("DEADLINE_SECONDS", "85"))
sys.path.insert(0, "/workspace/repos/roidnet-workflows/.github/scripts")
import bank_manifest as bm
LIB_HINT = re.compile(r"(content|question|bank|exam|repository|data|loader|assets)", re.I)

def api(path):
    req = urllib.request.Request("https://api.github.com" + path, headers={
        "Authorization": "Bearer " + TOKEN, "Accept": "application/vnd.github+json",
        "User-Agent": "bank-audit"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)

def raw(repo, path):
    req = urllib.request.Request(
        f"https://raw.githubusercontent.com/{OWNER}/{repo}/HEAD/{path}",
        headers={"Authorization": "Bearer " + TOKEN, "User-Agent": "bank-audit"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError:
        return None

def seen():
    done = set()
    if os.path.exists(OUT):
        for line in open(OUT):
            try: done.add(json.loads(line)["repo"])
            except Exception: pass
    return done

def one(repo):
    if time.time() > DEADLINE:
        return None
    rec = {"repo": repo}
    try:
        tree = api(f"/repos/{OWNER}/{repo}/git/trees/HEAD?recursive=1")
        blobs = [(t["path"], t.get("size") or 0) for t in tree.get("tree", []) if t["type"] == "blob"]
        manifests = [p for p, _ in blobs if p.startswith("assets/") and p.endswith("manifest.json")]
        if not manifests:
            rec["verdict"] = "no-manifest"; return rec
        declared = set()
        mtext = raw(repo, manifests[0]) or "{}"
        try:
            data = json.loads(mtext)
        except Exception:
            data = {}
        for c in (data.get("categories") or data.get("files") or []):
            cid = c.get("id") if isinstance(c, dict) else c
            if isinstance(cid, str): declared.add(cid)
        jsons = [p for p, _ in blobs if p.startswith("assets/") and p.endswith(".json")]
        libs = [p for p, _ in blobs if p.startswith("lib/") and p.endswith(".dart") and LIB_HINT.search(p)][:14]
        code = "\n".join(filter(None, (raw(repo, p) for p in libs)))
        present, flagged = 0, []
        for p in jsons:
            stem = os.path.splitext(os.path.basename(p))[0]
            if stem == "manifest" or "/i18n/" in p or "/l10n/" in p:
                continue
            text = raw(repo, p)
            if not text:
                continue
            try:
                items = json.loads(text)
            except Exception:
                continue
            items = items if isinstance(items, list) else next((v for v in items.values() if isinstance(v, list)), None)
            if not isinstance(items, list) or len(items) < 3:
                continue
            hits = sum(1 for q in items if isinstance(q, dict) and isinstance(q.get("id"), str)
                       and any(k in q for k in ("question", "prompt", "text", "choices", "answerIndex")))
            if hits < 3:
                continue
            present += 1
            if stem in declared or stem in code or os.path.basename(p) in code:
                continue
            flagged.append(stem)
        rec.update({"verdict": "offence" if flagged else "clean", "banks": present,
                    "declared": len(declared), "flagged": sorted(flagged)})
    except Exception as e:
        rec["verdict"] = "error"; rec["error"] = str(e)[:120]
    return rec

def main():
    repos = json.load(open("/workspace/dart_repos.json")) if os.path.exists("/workspace/dart_repos.json") else None
    if repos is None:
        page, repos = 1, []
        while True:
            batch = api(f"/orgs/{OWNER}/repos?per_page=100&page={page}")
            if not batch: break
            repos += [r["name"] for r in batch if not r.get("archived")]
            page += 1
            if page > 12: break
        json.dump(repos, open("/workspace/dart_repos.json", "w"))
    done = seen()
    todo = [r for r in repos if r not in done]
    print(f"queue {len(repos)}, already {len(done)}", flush=True)
    lock = threading.Lock()
    with ThreadPoolExecutor(max_workers=8) as ex:
        for rec in ex.map(one, todo):
            if not rec: continue
            with lock:
                with open(OUT, "a") as fh:
                    fh.write(json.dumps(rec) + "\n")
    import collections
    rows = [json.loads(l) for l in open(OUT)]
    print("recorded", len(rows), collections.Counter(r["verdict"] for r in rows).most_common())
    off = [r for r in rows if r["verdict"] == "offence"]
    print("offence repos", len(off), "flagged files", sum(len(r["flagged"]) for r in off))
    for r in off[:15]:
        print(" ", r["repo"], r["flagged"])

main()
