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


def strip_comments(source: str) -> str:
    """Code only: comments removed, string literals kept, line count preserved.

    ad_config documents the rule in a comment - "AdRequest() is a personalised
    request" - and a scan over raw text reads that sentence as an offence. A
    trailing comment on a code line does the same, which is why skipping only
    whole comment lines is not enough.
    """
    out = []
    i, n = 0, len(source)
    while i < n:
        ch = source[i]
        if ch in "\"'":
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                c = source[i]
                out.append(c)
                if c == "\\" and i + 1 < n:
                    out.append(source[i + 1])
                    i += 2
                    continue
                i += 1
                if c == quote:
                    break
            continue
        if source.startswith("//", i):
            j = source.find("\n", i)
            i = n if j < 0 else j
            continue
        if source.startswith("/*", i):
            j = source.find("*/", i + 2)
            stop = n if j < 0 else j + 2
            out.append("\n" * source.count("\n", i, stop))
            i = stop
            continue
        out.append(ch)
        i += 1
    return "".join(out)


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
        for n, line in enumerate(strip_comments(f.read_text(encoding="utf-8")).splitlines(), 1):
            if not AD_REQUEST.search(line):
                continue
            if NPA in line:
                definitions.append((f, n))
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
