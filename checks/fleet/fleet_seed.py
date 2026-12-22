#!/usr/bin/env python3
"""Run the seed-id rule over every Dart repo in RoidNet-Ai.

Per repo: one tree call, fetch the shot harness in test/ and the app's content
files (assets json, plus lib files whose path says content/bank/spec/data), then
apply the same rule as .github/scripts/seed_ids.py.
"""
import json, os, re, sys, threading, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

TOKEN = open("/home/sandbox/.vault/github-token-roidnet-ai-bcab37/password").read().strip()
OWNER = "RoidNet-Ai"
OUT = os.environ.get("OUT", "/workspace/seed_audit2.jsonl")
DEADLINE = time.time() + float(os.environ.get("DEADLINE_SECONDS", "95"))
LOCK = threading.Lock()

sys.path.insert(0, "/workspace/repos/roidnet-workflows/.github/scripts")
import seed_ids as si  # noqa: E402

CONTENT_HINT = re.compile(r"(content|bank|spec|data|catalog|product|lesson|question)", re.I)


def api(path):
    req = urllib.request.Request("https://api.github.com" + path, headers={
        "Authorization": "Bearer " + TOKEN, "Accept": "application/vnd.github+json",
        "User-Agent": "seed-audit"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)


def raw(repo, path):
    req = urllib.request.Request(
        f"https://raw.githubusercontent.com/{OWNER}/{repo}/HEAD/{path}",
        headers={"Authorization": "Bearer " + TOKEN, "User-Agent": "seed-audit"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError:
        return None


def seen():
    done = set()
    if os.path.exists(OUT):
        for line in open(OUT):
            try:
                done.add(json.loads(line)["repo"])
            except Exception:
                pass
    return done


def one(repo):
    if time.time() > DEADLINE:
        return None
    rec = {"repo": repo}
    try:
        tree = api(f"/repos/{OWNER}/{repo}/git/trees/HEAD?recursive=1")
        blobs = [(t["path"], t.get("size") or 0) for t in tree.get("tree", []) if t["type"] == "blob"]
        seeds = [p for p, s in blobs if p.startswith("test/") and p.endswith(".dart")
                 and si.SEED_NAME.search(os.path.basename(p))]
        if not seeds:
            rec["verdict"] = "no-seed"
            return rec
        # Every asset file, because a cap of twenty-five once made three real
        # offences look like a fetch gap and nearly turned a true count into a
        # false one. Bounded by bytes instead: the biggest bank in the fleet is
        # under 4 MB.
        assets = [p for p, s in blobs
                  if p.startswith("assets/") and p.endswith((".json", ".csv", ".yaml"))]
        assets.sort(key=lambda p: dict(blobs).get(p) or 0)
        picked, total = [], 0
        for p in assets:
            sz = dict(blobs).get(p) or 0
            if total + sz > 8_000_000:
                continue
            picked.append(p)
            total += sz
        if not picked:
            picked = [p for p, s in blobs
                      if p.startswith("lib/") and p.endswith(".dart") and CONTENT_HINT.search(p)][:25]
        content = "\n".join(filter(None, (raw(repo, p) for p in picked)))
        checked = 0
        missing = []
        for p in seeds[:4]:
            text = raw(repo, p)
            if not text:
                continue
            ids = si.seeded_ids(text)
            checked += len(ids)
            for i in ids:
                if i not in content:
                    missing.append((p, i))
        rec["seeds"] = len(seeds)
        rec["ids_checked"] = checked
        rec["missing"] = missing
        rec["verdict"] = "offence" if missing else "clean"
    except urllib.error.HTTPError as e:
        rec["error"] = f"http {e.code}"
    except Exception as e:  # noqa: BLE001
        rec["error"] = f"{type(e).__name__}: {e}"
    return rec


def main():
    repos = [json.loads(l) for l in open("/tmp/allrepos.jsonl")]
    todo = [r["name"] for r in repos if r["lang"] == "Dart" and not r["archived"]]
    done = seen()
    todo = [r for r in todo if r not in done]
    print(f"queue {len(todo)}, already {len(done)}", flush=True)
    with ThreadPoolExecutor(max_workers=24) as pool:
        for rec in pool.map(one, todo):
            if rec is None:
                continue
            with LOCK, open(OUT, "a") as fh:
                fh.write(json.dumps(rec) + "\n")
    rows = [json.loads(l) for l in open(OUT)]
    import collections
    print("recorded", len(rows), collections.Counter(r.get("verdict", r.get("error")) for r in rows).most_common(6))
    off = [r for r in rows if r.get("verdict") == "offence"]
    print("offence repos", len(off))
    for r in off[:40]:
        print(" ", r["repo"], r["missing"][:4])


if __name__ == "__main__":
    main()
