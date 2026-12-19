#!/usr/bin/env python3
"""Fail when an app asks for personalized ads.

The stores declare no tracking and no ATT prompt, so every AdRequest in the app
must carry nonPersonalizedAds: true. A rebuild that regenerates lib/ from the
engine reverted this in ten apps on 2026-12-19 and the commit stayed in history
while the fix left the tree, so this check exists as a guard rather than a rule
someone remembers.

Usage, from an app repo root:

    python3 checks/ads_non_personalized.py

Exits 0 when every ad request is non-personalized, 1 otherwise, naming each
offending file and line. An app with no google_mobile_ads dependency passes:
it makes no ad request at all.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(".").resolve()
AD_REQUEST = re.compile(r"AdRequest\s*\(")
NPA = "nonPersonalizedAds"


def dart_files():
    for d in ("lib", "test"):
        p = ROOT / d
        if p.is_dir():
            yield from p.rglob("*.dart")


def main() -> int:
    pubspec = ROOT / "pubspec.yaml"
    text = pubspec.read_text(encoding="utf-8") if pubspec.is_file() else ""
    if "google_mobile_ads" not in text:
        print("ads: no google_mobile_ads dependency, nothing to check")
        return 0

    # One definition may set the flag; every other construction must be a
    # reference to that definition, never a fresh default AdRequest.
    definitions = []
    offenders = []
    for f in dart_files():
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if not AD_REQUEST.search(line):
                continue
            if NPA in line:
                definitions.append((f, n))
            elif line.strip().startswith("//") or line.strip().startswith("///"):
                continue
            else:
                offenders.append((f, n, line.strip()))

    if offenders:
        print("ads: personalized ad request found (must set nonPersonalizedAds: true)")
        for f, n, line in offenders:
            print(f"  {f.relative_to(ROOT)}:{n}: {line}")
        return 1
    if not definitions:
        print("ads: WARNING no AdRequest with nonPersonalizedAds found; if this app shows ads, the flag is missing")
        return 1
    for f, n in definitions:
        print(f"ads: ok {f.relative_to(ROOT)}:{n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
