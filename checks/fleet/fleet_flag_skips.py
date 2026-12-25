#!/usr/bin/env python3
"""Count the apps whose store-shot tests are hidden behind an environment flag.

A store-shot test that runs only when a flag is set is a test that never runs in
CI. The suite reports green, the frames it would have drawn are never drawn, and
the app's listing art is whatever was committed the last time somebody ran the
capture by hand. budgetplanner is the case: 175 passed, 11 skipped, and the
eleven are every store frame it has, behind QA_SHOTS=1, STORE_FRAMES=1 and
STORE_SHOTS.

What this measures, per app, over the test files it actually has:

  flag-guarded store shot   a test whose `skip:` is decided by an environment
                            value (Platform.environment, fromEnvironment, or a
                            constant defined from one) and whose file is a store
                            shot harness (name or content: frame, screenshot,
                            capture, golden, toImage). This is the defect.
  flag-guarded other test   the same guard on a test that is not a store shot.
                            Still a test that does not run, but not this question.
  unconditional skip        `skip: true` or a literal reason - a check switched
                            off for good, a different defect with the same result.
  other skip                a skip decided by something that is not the
                            environment (a platform, a missing font, a timeout).
  clean                     test files, no skip of any kind.
  no tests                  no test/ directory.
  error                     the API refused; the reason is recorded.

Every app lands in exactly one of those lists. An app in none of them has been
forgotten, and that is the only state that must not exist.

Usage:
    fleet_flag_skips.py                 # one bounded pass, resumes from its own .jsonl
    DEADLINE_SECONDS=100 fleet_flag_skips.py

Needs a GitHub token at $GITHUB_TOKEN_PATH (default: the vault file the handover
names) with read access to the org. Raw file fetches do not spend API quota; the
one tree call per repo does.
"""
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

OWNER = os.environ.get("OWNER", "RoidNet-Ai")
TOKEN_PATH = os.environ.get(
    "GITHUB_TOKEN_PATH", "/home/sandbox/.vault/github-token-roidnet-ai-bcab37/password")
OUT = os.environ.get("OUT", "/workspace/flag_audit.jsonl")
DEADLINE = time.time() + float(os.environ.get("DEADLINE_SECONDS", "100"))
MAX_TEST_FILES = int(os.environ.get("MAX_TEST_FILES", "60"))

ENV_SOURCE = re.compile(r"Platform\.environment|fromEnvironment\s*\(|String\.fromEnvironment")
ENV_KEY = re.compile(r"environment\s*\[\s*['\"]([A-Za-z0-9_]+)['\"]|fromEnvironment\s*\(\s*['\"]([A-Za-z0-9_]+)['\"]")
SKIP = re.compile(r"skip\s*:\s*([^,\n]+)")
CONST_SKIP = re.compile(r"skip\s*:\s*(?:true|['\"][^'\"]*['\"])\s*[,)]")
MARK_SKIP = re.compile(r"markTestSkipped\s*\(")
HOISTED = re.compile(
    r"(?:final|const|var|late\s+final)\s+(?:bool\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*[^;]*?"
    r"(?:Platform\.environment\s*\[|fromEnvironment\s*\()")
EARLY_RETURN = re.compile(
    r"if\s*\([^)]*(?:Platform\.environment|fromEnvironment)[^)]*\)\s*(?:\{[^{}]{0,200}\})?\s*return")
FLAG_CONST = re.compile(
    r"(?:final|const|var|late\s+final)\s+(?:bool\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*[^;]*"
    r"(?:fromEnvironment|Platform\.environment)")
# The same guard with the flag read once into a variable and tested later:
#   final enabled = Platform.environment['STORE_SHOTS'] == '1';
#   ...  if (!enabled) return;
# EARLY_RETURN requires the environment read inside the if, so this shape was
# invisible to the 23 December pass: nclexrn read clean while its store-shot test
# returned before comparing a frame. Worse than a skip, because it reports as
# passed - see .github/scripts/store_shot_noop.py.
RETURN_ON_NAME = re.compile(
    r"if\s*\(\s*!?\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)\s*(?:\{[^{}]{0,300}\}\s*)?return")
STORE_NAME = re.compile(r"(?:^|/)(?:qa_|store_|shot|frame|screenshot|capture)", re.I)
FLAG_TOKEN = re.compile(r"\b([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)\b")
# The layouts are named in full: a skip in a capture file under the Play layout was
# not recognised as a store shot at all, so its flags were never read.
STORE_CONTENT = re.compile(r"matchesGoldenFile|toImage\s*\(|RepaintBoundary|store/frames"
                           r"|store_shots|phoneScreenshots|fastlane/screenshots")
CALLER = re.compile(r"roidnet-workflows/\.github/workflows/flutter-check\.yml")

_TOKEN = None


def headers():
    """The token, read on first use so the classifier can be imported and tested
    without one."""
    global _TOKEN
    if _TOKEN is None:
        _TOKEN = open(TOKEN_PATH).read().strip()
    return {"Authorization": "Bearer " + _TOKEN,
            "Accept": "application/vnd.github+json",
            "User-Agent": "fleet-flag-skips"}


def api(path):
    req = urllib.request.Request("https://api.github.com" + path, headers=headers())
    with urllib.request.urlopen(req, timeout=30) as f:
        return json.load(f)


def raw(repo, path):
    req = urllib.request.Request(
        f"https://raw.githubusercontent.com/{OWNER}/{repo}/HEAD/{path}", headers=headers())
    try:
        with urllib.request.urlopen(req, timeout=30) as f:
            return f.read().decode("utf-8", "replace")
    except urllib.error.HTTPError:
        return None


def classify(path, text):
    """(verdict, flags, evidence) for one test file.

    The flags reported are the ones written in the evidence - the guard that
    decides the skip - not every environment variable the file happens to read.
    QA_OUT and FLUTTER_ROOT are paths, not gates, and a list of them hides the
    one name that matters.
    """
    env = bool(ENV_SOURCE.search(text))
    consts = set(FLAG_CONST.findall(text))
    store = bool(STORE_NAME.search(path)) or bool(STORE_CONTENT.search(text))
    flags = {a or b for a, b in ENV_KEY.findall(text)}
    skips = SKIP.findall(text)
    env_skips = []
    for expr in skips:
        if ENV_SOURCE.search(expr) or any(c in expr for c in consts):
            env_skips.append(expr.strip()[:80])
    if env_skips:
        ev = env_skips[:3]
        return ("flag-guarded-store-shot" if store else "flag-guarded-other",
                evidence_flags(ev) or sorted(flags), ev)
    early = EARLY_RETURN.search(text)
    if env and early:
        ev = ["silent early return before the tests: " + early.group(0)[:80]]
        return ("flag-guarded-store-shot" if store else "flag-guarded-other",
                evidence_flags(ev) or sorted(flags), ev)
    hoisted = set(HOISTED.findall(text))
    for m in RETURN_ON_NAME.finditer(text):
        if m.group(1) in hoisted:
            ev = ["silent early return on a hoisted flag: " + m.group(0)[:80]]
            return ("flag-guarded-store-shot" if store else "flag-guarded-other",
                    evidence_flags(ev) or sorted(flags), ev)
    if MARK_SKIP.search(text):
        # markTestSkipped under an environment check is the same defect by
        # another route: the test is declared, and it does not run unless the
        # flag is set. Without the check it is a runtime skip, counted apart.
        if env:
            line = next((l.strip() for l in text.splitlines() if "markTestSkipped" in l), "")
            ev = ["markTestSkipped" + (": " + line[:80] if line else "")]
            return ("flag-guarded-store-shot" if store else "flag-guarded-other",
                    evidence_flags(ev) or sorted(flags), ev)
        return ("runtime-skip", sorted(flags), ["markTestSkipped"])
    if CONST_SKIP.search(text):
        return ("unconditional-skip", sorted(flags), CONST_SKIP.findall(text)[:2])
    if skips:
        return ("other-skip", sorted(flags), [s.strip()[:80] for s in skips[:2]])
    return ("clean", sorted(flags), [])


def evidence_flags(evidence):
    """The flag names written in the guard itself."""
    text = " ".join(evidence)
    return sorted({a or b for a, b in ENV_KEY.findall(text)} |
                  {m for m in FLAG_TOKEN.findall(text)})


ORDER = ["flag-guarded-store-shot", "flag-guarded-other", "runtime-skip",
         "unconditional-skip", "other-skip", "clean"]


def one(repo):
    if time.time() > DEADLINE:
        return None
    rec = {"repo": repo}
    try:
        tree = api(f"/repos/{OWNER}/{repo}/git/trees/HEAD?recursive=1")
    except urllib.error.HTTPError as e:
        rec.update(verdict="error", error=f"tree {e.code}")
        return rec
    except Exception as e:  # noqa: BLE001 - a network fault is a recorded outcome
        rec.update(verdict="error", error=str(e)[:80])
        return rec
    blobs = [t["path"] for t in tree.get("tree", []) if t.get("type") == "blob"]
    tests = [p for p in blobs if p.startswith("test/") and p.endswith(".dart")]
    wfs = [p for p in blobs if re.match(r"\.github/workflows/[^/]+\.ya?ml$", p)]
    rec["test_files"] = len(tests)
    # Whether the app calls the reusable check workflow decides whether any gate
    # in it can see this app at all. A workflow file that could not be read is
    # recorded as unknown, never as "does not call it": the difference is the
    # difference between a fact and a guess.
    texts = [(p, raw(repo, p)) for p in wfs]
    if not wfs:
        rec["calls_check_workflow"] = False
    elif any(t is None for _p, t in texts):
        rec["calls_check_workflow"] = None
    else:
        rec["calls_check_workflow"] = any("flutter-check.yml" in t for _p, t in texts)
    if not tests:
        rec.update(verdict="no-tests", files=[])
        return rec
    capped = tests[:MAX_TEST_FILES]
    rec["capped"] = len(tests) > len(capped)
    found = []
    for p in capped:
        t = raw(repo, p)
        if t is None:
            found.append({"path": p, "verdict": "unreadable"})
            continue
        v, flags, ev = classify(p, t)
        if v != "clean":
            found.append({"path": p, "verdict": v, "flags": flags, "evidence": ev})
    rec["files"] = found
    present = {f["verdict"] for f in found}
    for v in ORDER:
        if v in present:
            rec["verdict"] = v
            break
    else:
        rec["verdict"] = "clean"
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
    page, repos = 1, []
    while True:
        batch = api(f"/orgs/{OWNER}/repos?per_page=100&page={page}&type=all")
        if not batch:
            break
        repos += [r["name"] for r in batch]
        page += 1
    # the org listing shifts while repos are created, so a page can repeat one;
    # without this a pass processes the same app twice and the .jsonl double-counts
    repos = list(dict.fromkeys(repos))
    done = seen()
    todo = [r for r in repos if r not in done]
    if os.environ.get("RETRY_ERRORS"):
        # a 403 is the API refusing a burst, not an answer about the app: those
        # repos are retried at a lower concurrency rather than left unknown
        last = {}
        for line in open(OUT):
            r = json.loads(line)
            last[r["repo"]] = r["verdict"]
        todo = [r for r in repos if last.get(r) == "error"]
    print(f"org {len(repos)} repos, {len(done)} already recorded, {len(todo)} to do", flush=True)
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
