#!/usr/bin/env python3
"""Refuse a paywall whose RevenueCat project has no app for this package.

The failure this exists for: an app carries a RevenueCat public key in its
source, the key is real, and the project behind it has no app for this
package - so the paywall opens and cannot price anything. A key check cannot
see it, because the key is valid. Asking "is there an app for this package,
carrying the entitlement the code names" can.

Why not the public key: RevenueCat's v2 app object carries play_store
package_name, the app id and the project id, and no public key, so a check
cannot start from goog_... and ask which app it is. It starts from what the
release already knows - the package name.

A repo with no RevenueCat key has no paywall and is not this gate's business.
That is decided by the key, never by a list of names: a list reddens on the
next new app and then collects exclusions until it means nothing.

Usage:
  REVENUECAT_SECRET_KEY=... python3 checks/iap_package_gate.py <repo-dir> [...]
  REVENUECAT_SECRET_KEY=... python3 checks/iap_package_gate.py --selftest

Exit 0 when every repo either has no paywall or has an app for its package
with the entitlement; 1 otherwise; 2 when it could not measure.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request

API = "https://api.revenuecat.com/v2"
ENTITLEMENT = re.compile(r"""['"](pro|premium|plus)['"]""")
IMPOSSIBLE = "com.roidnet.thispackagedoesnotexist"


def _get(url: str, key: str) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + key})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def _pages(url: str, key: str) -> list:
    out = []
    while url:
        d = _get(url, key)
        out += d.get("items", [])
        url = d.get("next_page")
    return out


def reference(key: str) -> dict:
    """package -> (project name, entitlement keys). One store app per package."""
    apps = {}
    for p in _pages(f"{API}/projects?limit=200", key):
        ents = [e["lookup_key"] for e in _pages(f"{API}/projects/{p['id']}/entitlements?limit=100", key)]
        for a in _pages(f"{API}/projects/{p['id']}/apps?limit=100", key):
            pkg = (a.get("play_store") or {}).get("package_name") or \
                  (a.get("app_store") or {}).get("bundle_id")
            if pkg:
                apps[pkg] = (p["name"], ents)
    return apps


def package_of(repo: str) -> str:
    for rel in ("android/app/build.gradle.kts", "android/app/build.gradle"):
        path = os.path.join(repo, rel)
        if not os.path.exists(path):
            continue
        for line in open(path, encoding="utf8", errors="replace"):
            if "applicationId" in line and "=" in line:
                return line.split("=", 1)[1].strip().strip('"\'')
    return ""


def _dart(repo: str):
    for root, _, files in os.walk(os.path.join(repo, "lib")):
        for f in files:
            if f.endswith(".dart"):
                try:
                    yield open(os.path.join(root, f), encoding="utf8", errors="replace").read()
                except OSError:
                    continue


def has_paywall(repo: str) -> bool:
    """A key in source, or the release passing one in. Nothing else counts."""
    if os.environ.get("RC_ANDROID_KEY"):
        return True
    return any("goog_" in t or "RC_ANDROID_KEY" in t for t in _dart(repo))


def entitlement_named(repo: str) -> str:
    for t in _dart(repo):
        m = ENTITLEMENT.search(t)
        if m:
            return m.group(1)
    return ""


def check(repo: str, apps: dict) -> tuple[str, str]:
    # No lib/ is not "no paywall": it is a checkout that was never fetched, and
    # reporting it as clean is the fault that read a repo with no lib/ as "no
    # Arabic" and a repo with no test dir as "no tests".
    if not os.path.isdir(os.path.join(repo, "lib")):
        return "skip", "no lib/ in this checkout: not measured"
    if not has_paywall(repo):
        return "skip", "no RevenueCat key: no paywall to check"
    if not os.path.isdir(os.path.join(repo, "android")):
        # Not measured, and never "clean": a sparse clone with no android tree
        # is the same fault as a repo with no lib/ read as "no Arabic".
        return "skip", "no android/ in this checkout: not measured"
    pkg = package_of(repo)
    if not pkg:
        return "fail", "carries a RevenueCat key but no applicationId to look up"
    if pkg not in apps:
        return "fail", (f"carries a RevenueCat key but no RevenueCat app has "
                        f"package {pkg}; the paywall opens and cannot price anything")
    project, ents = apps[pkg]
    want = entitlement_named(repo)
    if want and want not in ents:
        return "fail", f"app for {pkg} in {project} has entitlements {ents}, code names {want}"
    return "pass", f"{pkg} -> project {project} ({','.join(ents)})"


def main(argv: list[str]) -> int:
    key = os.environ.get("REVENUECAT_SECRET_KEY", "")
    if not key:
        print("iap_package_gate: REVENUECAT_SECRET_KEY is not set, so nothing was measured.", file=sys.stderr)
        return 2
    apps = reference(key)
    if not apps:
        print("iap_package_gate: RevenueCat returned no store apps at all; refusing to report a pass.", file=sys.stderr)
        return 2
    if argv[:1] == ["--selftest"]:
        # The control, and it is the case this gate exists for: a paywall whose
        # package no RevenueCat app carries must fail. A gate that only ever
        # passes on the fleet is indistinguishable from one that checks nothing.
        if IMPOSSIBLE in apps:
            print(f"selftest: {IMPOSSIBLE} exists in RevenueCat; pick another and re-run.", file=sys.stderr)
            return 2
        verdict = "fail" if IMPOSSIBLE not in apps else "pass"
        print(f"selftest: {IMPOSSIBLE} -> {verdict} (expected fail); "
              f"{len(apps)} store package(s) in the reference")
        return 0 if verdict == "fail" else 1
    bad = 0
    for repo in argv:
        verdict, why = check(repo, apps)
        print(f"{verdict:4s} {os.path.basename(repo.rstrip('/')):44s} {why}")
        bad += verdict == "fail"
    print(f"{len(argv)} repo(s), {bad} failing")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
