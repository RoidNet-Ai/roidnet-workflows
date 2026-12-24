#!/usr/bin/env python3
"""Report two-language conditionals in a repo that declares three or more.

`isAr ? arabic : english` in an app that ships two languages is not a defect:
one of the two branches is what everyone gets, and it is the right one for half
of them. The same line in an app that ships five shows a German user English -
and no check we own sees it, because both branches are valid strings in valid
languages.

So the locale count decides, and it is checked first. A repo with two or fewer
declared locales is reported as out of scope, not as clean and not as broken. A
repo whose ARB files cannot be found is reported as not measured: a gate that
cannot read the locale count must say nothing rather than everything, because a
check that reports 181 problems where 7 exist is a check that gets ignored.

Usage:
  python3 checks/locale_ternary_gate.py <repo-dir> [...]
  python3 checks/locale_ternary_gate.py --selftest

Exit 0 when nothing is flagged, 1 when a repo with three or more locales has a
two-language conditional, 2 when nothing could be measured.
"""
from __future__ import annotations

import glob
import os
import re
import sys

PATTERN = re.compile(r"\b(isAr|isArabic|isRtl|is_ar|isArabicLocale)\b\s*\?")
LOCALE = re.compile(r"^(isAr|isArabic|isRtl)\s*$")


def locales(repo: str) -> list[str]:
    arbs = glob.glob(os.path.join(repo, "lib", "**", "app_*.arb"), recursive=True)
    return sorted({os.path.basename(a).replace("app_", "").replace(".arb", "") for a in arbs})


def findings(repo: str) -> list[str]:
    out = []
    for path in glob.glob(os.path.join(repo, "lib", "**", "*.dart"), recursive=True):
        if "/l10n/" in path:
            continue
        try:
            lines = open(path, encoding="utf8", errors="replace").read().splitlines()
        except OSError:
            continue
        for n, line in enumerate(lines, 1):
            if PATTERN.search(line):
                rel = os.path.relpath(path, repo)
                out.append(f"{rel}:{n}: {line.strip()[:110]}")
    return out


def check(repo: str) -> tuple[str, str, list[str]]:
    locs = locales(repo)
    if not locs:
        return "n/a", "no app_*.arb under lib/: locale count unknown, nothing claimed", []
    if len(locs) <= 2:
        return "ok", f"{len(locs)} locale(s) ({','.join(locs)}): out of scope", []
    hits = findings(repo)
    if not hits:
        return "ok", f"{len(locs)} locales ({','.join(locs)}): no two-language conditional", []
    return "fail", f"{len(locs)} locales ({','.join(locs)}): {len(hits)} two-language conditional(s)", hits


def main(argv: list[str]) -> int:
    if argv[:1] == ["--selftest"]:
        # The control: a tree with three locales and one conditional must be
        # flagged, and the same tree with two locales must not be. Both are
        # built here rather than pointed at, so the control cannot drift.
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            for name, locs, body in [
                ("three", ["en", "ar", "es"], "Text(isAr ? 'a' : 'b');"),
                ("two", ["en", "ar"], "Text(isAr ? 'a' : 'b');"),
                ("none", [], "Text(isAr ? 'a' : 'b');"),
            ]:
                repo = os.path.join(tmp, name)
                os.makedirs(os.path.join(repo, "lib", "l10n"))
                for loc in locs:
                    open(os.path.join(repo, "lib", "l10n", f"app_{loc}.arb"), "w").write("{}")
                open(os.path.join(repo, "lib", "page.dart"), "w").write(body)
            three = check(os.path.join(tmp, "three"))
            two = check(os.path.join(tmp, "two"))
            none = check(os.path.join(tmp, "none"))
            print(f"selftest: three locales -> {three[0]} (expected fail)")
            print(f"selftest: two locales   -> {two[0]} (expected ok)")
            print(f"selftest: no ARB files  -> {none[0]} (expected n/a)")
            ok = three[0] == "fail" and two[0] == "ok" and none[0] == "n/a"
            return 0 if ok else 1

    if not argv:
        print("locale_ternary_gate: no repositories given", file=sys.stderr)
        return 2

    flagged = unmeasured = 0
    for repo in argv:
        verdict, why, hits = check(repo)
        print(f"{verdict:4s} {os.path.basename(repo.rstrip('/')):40s} {why}")
        for h in hits:
            print(f"       {h}")
        flagged += verdict == "fail"
        unmeasured += verdict == "n/a"
    print(f"{len(argv)} repo(s), {flagged} flagged, {unmeasured} with no locale count to judge by")
    return 1 if flagged else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
