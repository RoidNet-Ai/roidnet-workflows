#!/usr/bin/env python3
"""Audit every repository in a GitHub org for all-zero store-frame seeds.

Requires GITHUB_TOKEN (or GH_TOKEN) with read access to the org. Run from any
location; the gate helper is found beside this script's repo checkout, or pass
--checkout when the script is elsewhere. Seed fetch and tree failures are
reported as unreadable, never treated as clean. There is no time cutoff. Use
--output PATH and --resume to continue an interrupted or rate-limited run.
"""
import argparse
import collections
import json
import os
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"
STOP = threading.Event()
LOCK = threading.Lock()
RATE_REMAINING = [None]

class FetchError(Exception):
    def __init__(self, reason, rate_limited=False):
        super().__init__(reason)
        self.rate_limited = rate_limited


def request(url, token, *, raw=False):
    headers = {
        "Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json",
        "User-Agent": "RoidNet-zero-seed-audit",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=40) as response:
            remaining = response.headers.get("X-RateLimit-Remaining")
            if remaining is not None:
                with LOCK:
                    value = int(remaining)
                    RATE_REMAINING[0] = value if RATE_REMAINING[0] is None else min(RATE_REMAINING[0], value)
            body = response.read()
            return body.decode("utf-8", "replace") if raw else json.loads(body)
    except urllib.error.HTTPError as error:
        remaining = error.headers.get("X-RateLimit-Remaining") if error.headers else None
        if remaining is not None:
            with LOCK:
                value = int(remaining)
                RATE_REMAINING[0] = value if RATE_REMAINING[0] is None else min(RATE_REMAINING[0], value)
        rate_limited = error.code == 403 and (remaining == "0" or "rate limit" in str(error).lower())
        if rate_limited:
            STOP.set()
        raise FetchError(f"http_{error.code}", rate_limited) from None
    except Exception as error:
        raise FetchError(type(error).__name__) from None


def list_repositories(owner, token):
    repos = []
    page = 1
    while True:
        url = f"{API}/orgs/{urllib.parse.quote(owner, safe='')}/repos?per_page=100&page={page}&type=all"
        batch = request(url, token)
        if not isinstance(batch, list):
            raise FetchError("invalid_repo_list_response")
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return repos


def evaluate(repo, owner, token, zs):
    name = repo["name"]
    if STOP.is_set():
        return {"repo": name, "status": "not_scanned", "reason": "api_rate_limit"}
    base = {"repo": name, "status": "unreadable", "is_app": None, "seed_count": 0, "files_read": 0, "flagged": []}
    try:
        tree = request(f"{API}/repos/{urllib.parse.quote(owner, safe='')}/{urllib.parse.quote(name, safe='')}/git/trees/HEAD?recursive=1", token)
        if tree.get("truncated"):
            base["reason"] = "tree_truncated"
            return base
        paths = [entry.get("path", "") for entry in tree.get("tree", []) if entry.get("type") == "blob"]
        base["is_app"] = "pubspec.yaml" in paths or "lib/main.dart" in paths
        seeds = [path for path in paths if path.startswith("test/") and path.endswith(".dart") and zs.si.SEED_NAME.search(Path(path).name)]
        base["seed_count"] = len(seeds)
        if not seeds:
            base["status"] = "no_seed"
            base.pop("reason", None)
            return base
        for path in seeds:
            encoded = urllib.parse.quote(path, safe="/")
            url = f"{RAW}/{urllib.parse.quote(owner, safe='')}/{urllib.parse.quote(name, safe='')}/HEAD/{encoded}"
            try:
                text = request(url, token, raw=True)
            except FetchError as error:
                base["reason"] = f"seed_fetch_{error}"
                base["failed_file"] = path
                base["status"] = "unreadable"
                return base
            base["files_read"] += 1
            values, has_entries = zs.signals(text)
            if not values and not has_entries:
                continue
            if not has_entries and values and all(value == 0 for value in values):
                zero_fields = sorted({field for field, _value in zs.SCALAR.findall(text)})
                base["flagged"].append({"file": path, "zero_fields": zero_fields})
        base["status"] = "zero" if base["flagged"] else "live"
        base.pop("reason", None)
        return base
    except FetchError as error:
        base["reason"] = f"tree_fetch_{error}"
        return base
    except Exception as error:
        base["reason"] = f"scan_{type(error).__name__}"
        return base


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner", default="RoidNet-Ai", help="GitHub organization (default: RoidNet-Ai)")
    parser.add_argument("--checkout", help="repo checkout containing .github/scripts/zero_seed.py; defaults to this script's repo root")
    parser.add_argument("--workers", type=int, default=8, help="parallel repo scans (default: 8)")
    parser.add_argument("--output", default="/tmp/fleet_zero_results.jsonl", help="JSONL results file (default: /tmp/fleet_zero_results.jsonl)")
    parser.add_argument("--resume", action="store_true", help="resume from --output; successful prior results are skipped")
    args = parser.parse_args()
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        parser.error("set GITHUB_TOKEN or GH_TOKEN; the token is never accepted as a command-line argument")
    checkout = Path(args.checkout).resolve() if args.checkout else Path(__file__).resolve().parents[2]
    helper_dir = checkout / ".github" / "scripts"
    if not (helper_dir / "zero_seed.py").is_file():
        parser.error(f"cannot find {helper_dir / 'zero_seed.py'}, pass --checkout")
    sys.path.insert(0, str(helper_dir))
    import zero_seed as zs

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    prior = {}
    if args.resume and output.exists():
        for line in output.read_text(encoding="utf-8").splitlines():
            try:
                record = json.loads(line)
                prior[record["repo"]] = record
            except (ValueError, KeyError):
                continue
    else:
        output.write_text("", encoding="utf-8")

    try:
        repos = list_repositories(args.owner, token)
    except FetchError as error:
        print(f"FAILED listing repositories: {error}; no fleet count produced", file=sys.stderr)
        return 2
    repo_by_name = {repo["name"]: repo for repo in repos}
    done = {name for name, record in prior.items() if record.get("status") in {"zero", "live", "no_seed"} and name in repo_by_name}
    todo = [repo for repo in repos if repo["name"] not in done]
    print(f"listed {len(repos)} repos; already complete {len(done)}; scanning {len(todo)}", flush=True)

    count = 0
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {pool.submit(evaluate, repo, args.owner, token, zs): repo["name"] for repo in todo}
        for future in as_completed(futures):
            try:
                result = future.result()
            except Exception as error:
                result = {"repo": futures[future], "status": "unreadable", "reason": f"worker_{type(error).__name__}"}
            if result.get("status") == "not_scanned":
                continue
            with output.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(result, sort_keys=True) + "\n")
            prior[result["repo"]] = result
            count += 1
            if count % 100 == 0:
                print(f"progress {count}/{len(todo)}; lowest API remaining {RATE_REMAINING[0]}", flush=True)

    rows = [prior[name] for name in repo_by_name if name in prior]
    statuses = collections.Counter(row.get("status") for row in rows)
    unreadable = [row for row in rows if row.get("status") == "unreadable"]
    flagged = []
    for row in rows:
        for issue in row.get("flagged", []):
            flagged.append({"repo": row["repo"], **issue})
    app_candidates = [row for row in rows if row.get("is_app") is True]
    app_no_seed = [row for row in rows if row.get("is_app") is True and row.get("status") == "no_seed"]
    other_no_seed = [row for row in rows if row.get("is_app") is False and row.get("status") == "no_seed"]
    with_seeds = [row for row in rows if row.get("seed_count", 0) > 0]
    not_attempted = max(0, len(repos) - len(rows))
    complete = not unreadable and not not_attempted
    summary = {
        "complete": complete,
        "listed_repos": len(repos),
        "covered_repos": len(rows),
        "not_attempted": not_attempted,
        "app_candidates_identified": len(app_candidates),
        "app_repos_with_seeds": sum(1 for row in with_seeds if row.get("is_app")),
        "flagged_repos": len({item["repo"] for item in flagged}),
        "flagged_seeds": len(flagged),
        "app_no_seed": len(app_no_seed),
        "other_no_seed": len(other_no_seed),
        "unreadable_repos": len(unreadable),
        "statuses": dict(statuses),
        "lowest_api_remaining": RATE_REMAINING[0],
        "unreadable": unreadable,
        "flagged": sorted(flagged, key=lambda item: (item["repo"], item["file"])),
    }
    print("SUMMARY " + json.dumps(summary, sort_keys=True), flush=True)
    if not complete:
        return 2
    return 1 if flagged else 0

if __name__ == "__main__":
    raise SystemExit(main())
