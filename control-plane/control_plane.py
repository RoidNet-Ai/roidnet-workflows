"""RoidNet pilot: read-only GitHub inventory, run status and release planning."""
from __future__ import annotations
import argparse, datetime as dt, json, os, sys
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parent
REPO = "RoidNet-Ai/islamicquiz"
API = "https://api.github.com/repos/" + REPO
WORKFLOWS = {
    "ci": "ci.yml", "gates": "gates.yml", "android_build": "android_release.yml",
    "android_upload": "play_upload.yml", "android_review": "play_send_review.yml",
    "ios_build": "ios-build.yml", "ios_upload": "ios_publish.yml",
    "ios_review": "asc_submit.yml", "play_state": "play_state.yml",
    "asc_state": "asc_state.yml", "admob_state": "admob_state.yml",
    "revenuecat": "revenuecat_align.yml",
}
def get_json(path: str):
    # Only fixed same-repository reads; do not forward tokens to other origins.
    if path not in ("", "/contents/.github/workflows", "/actions/runs?per_page=50"):
        raise ValueError("Unapproved API path")
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "roidnet-control-plane-pilot",
               "X-GitHub-Api-Version": "2022-11-28"}
    token = os.environ.get("ROIDNET_GITHUB_READ_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        with urlopen(Request(API + path, headers=headers), timeout=25) as response:
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"GitHub read failed (HTTP {exc.code}); no data fabricated") from None
    except (URLError, TimeoutError):
        raise RuntimeError("GitHub read unavailable; use a dated snapshot, not a false live status") from None

def normalize(repo: dict, files: list, run_payload: dict, observed_at: str | None = None):
    if repo.get("full_name", "").lower() != REPO.lower():
        raise ValueError("Repository outside approved pilot")
    names = {f.get("name") for f in files if f.get("type") == "file"}
    recent = []
    for r in run_payload.get("workflow_runs", []):
        rid = r.get("id")
        if not isinstance(rid, int) or isinstance(rid, bool) or rid <= 0:
            continue
        path = str(r.get("path", "")).split("@", 1)[0]
        recent.append({"id": rid, "name": str(r.get("name", ""))[:200],
                       "path": path, "status": r.get("status"), "conclusion": r.get("conclusion"),
                       "created_at": r.get("created_at"), "url": f"https://github.com/{REPO}/actions/runs/{rid}"})
    recent.sort(key=lambda x: (x.get("created_at") or "", x["id"]), reverse=True)
    capabilities = []
    for key, name in WORKFLOWS.items():
        run = next((r for r in recent if r["path"] == ".github/workflows/" + name), None)
        capabilities.append({"key": key, "workflow": name, "exists": name in names,
                             "last_observed_run": run, "store_effect": "unverified"})
    return {"schema_version": 1, "repo": REPO, "app": "Islamic Quiz",
            "observed_at": observed_at or dt.datetime.now(dt.timezone.utc).isoformat(),
            "source": "GitHub REST repository, workflow directory, recent Actions runs",
            "mode": "read_only_pilot", "workflow_count": len(names),
            "historical_run_count": run_payload.get("total_count"),
            "recent_runs": recent[:50], "capabilities": capabilities,
            "warning": "Actions success is not evidence of store publication; store state requires independent read-back. Recent runs only."}

def collect():
    return normalize(get_json(""), get_json("/contents/.github/workflows"), get_json("/actions/runs?per_page=50"))

def release_plan(platform: str):
    if platform not in ("android", "ios", "both"):
        raise ValueError("platform must be android, ios or both")
    steps = ["ci", "gates"]
    if platform in ("android", "both"):
        steps += ["android_build", "android_upload", "android_review", "play_state"]
    if platform in ("ios", "both"):
        steps += ["ios_build", "ios_upload", "ios_review", "asc_state"]
    return {"repo": REPO, "mode": "plan_only", "platform": platform,
            "steps": [{"key": k, "workflow": WORKFLOWS[k], "execute": False} for k in steps],
            "policy": "Preview only. Dispatch is separate and requires an authorized app workflow."}

def render(snapshot: dict, out: Path):
    if snapshot.get("repo") != REPO or snapshot.get("schema_version") != 1:
        raise ValueError("Invalid pilot snapshot")
    # Script element content uses JSON with HTML-sensitive chars escaped.
    payload = json.dumps(snapshot, ensure_ascii=False).replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    template = (ROOT / "dashboard/index.html").read_text()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(template.replace("__PILOT_SNAPSHOT__", payload))

def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command", required=True)
    c = sub.add_parser("collect"); c.add_argument("--out", type=Path, required=True)
    r = sub.add_parser("render"); r.add_argument("--snapshot", type=Path, required=True); r.add_argument("--out", type=Path, required=True)
    pl = sub.add_parser("plan"); pl.add_argument("--platform", choices=["android","ios","both"], default="both")
    a = p.parse_args()
    try:
        if a.command == "collect":
            data = collect(); a.out.parent.mkdir(parents=True, exist_ok=True)
            a.out.write_text(json.dumps(data, indent=2, ensure_ascii=False)+"\n")
        elif a.command == "render":
            render(json.loads(a.snapshot.read_text()), a.out)
        else:
            print(json.dumps(release_plan(a.platform), indent=2))
    except (ValueError, RuntimeError, OSError) as exc:
        print(str(exc), file=sys.stderr); return 1
    return 0
if __name__ == "__main__":
    raise SystemExit(main())
