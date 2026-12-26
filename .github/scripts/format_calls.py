#!/usr/bin/env python3
"""Fail when an app formats a date or a number anywhere but the format module.

The owner rule is Latin digits in every language, with only the currency symbol
and the month name localized. That rule is only kept if every formatter goes
through one place: intl hands Arabic month names AND Arabic-Indic digits
together, MaterialLocalizations formats a time before any code of ours sees the
string, and a helper that exists but is not called keeps nothing. Measured on
25 December: 28 of 1,143 repos formatted somewhere outside a helper, 77 call
sites between them, and the ones that reached a screen did so because a call was
made on a page's path - not because a helper existed.

So: a DateFormat(...), NumberFormat(...) or MaterialLocalizations.formatX(...)
call in lib/ that is not in the format module is red. The module is
lib/core/format.dart, which basics-template renders into every new app.

The allowlist is the fleet as it stood when the gate landed, one line per repo
with its count, and it is a ratchet: the count must EQUAL the entry. More calls
than the entry is a new direct formatter; fewer is a conversion that did not
lower the entry, which would quietly hand the repo free calls back. Both fail,
so converting a call forces the entry down in the same commit and the list can
only reach zero. A repo with no entry may not format at all, and adding one is a
decision that needs a reason in the commit.

Usage:
    format_calls.py <repo-root> [<repo-root> ...]
    format_calls.py --fleet <dir of app repos> [--allowlist PATH]
    format_calls.py --selftest
"""
import json
import os
import re
import sys
import tempfile

MODULE = os.path.join("lib", "core", "format.dart")
HERE = os.path.dirname(os.path.abspath(__file__))
ALLOWLIST = os.path.join(HERE, "format_calls_allowlist.txt")

# A named constructor formats as surely as a literal one: DateFormat.yMMMd()
# builds a formatter and formats, and the first version of this detector could
# not see it. Named constructors are counted now, and the count they produce is
# a finding about the fleet rather than a regression in the repos.
FORMAT = re.compile(r"\b(DateFormat|NumberFormat)\s*(\(|\.\w+\s*\()")
MATERIAL = re.compile(
    r"\.(formatTimeOfDay|formatDate|formatMonthYear|formatCompactDate|"
    r"formatFullDate|formatMediumDate|formatShortDate|formatYear|"
    r"formatHour|formatMinute)\s*\(")


def strip_comments(text):
    out = []
    for line in text.splitlines():
        # a // inside a string literal would truncate the line, which can only
        # ever hide a call, never invent one; the calls this looks for are code.
        out.append(line.split("//")[0])
    return "\n".join(out)


def calls_in(root):
    """[(relpath, line, text)] for every direct formatter call outside the module."""
    hits = []
    lib = os.path.join(root, "lib")
    for dirpath, _dirs, files in os.walk(lib):
        for name in sorted(files):
            if not name.endswith(".dart"):
                continue
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root)
            if rel == MODULE:
                continue
            try:
                text = open(path, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            for i, line in enumerate(strip_comments(text).splitlines(), 1):
                # count occurrences, not lines: two calls on one line are two
                # call sites, and a gate that counts lines can be satisfied by
                # reformatting the file.
                for _ in range(len(FORMAT.findall(line)) + len(MATERIAL.findall(line))):
                    hits.append((rel, i, line.strip()[:100]))
    return hits


def load_allowlist(path):
    allowed = {}
    if not os.path.exists(path):
        return allowed
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 2:
            raise SystemExit("allowlist line is not '<repo> <count>': %r" % line)
        allowed[parts[0]] = int(parts[1])
    return allowed


FIX = ("move it into %s - tools/format_module.py --write creates the module - "
       "and lower this repo's line in format_calls_allowlist.txt" % MODULE)


def check(root, allowed):
    name = os.path.basename(os.path.abspath(root))
    hits = calls_in(root)
    limit = allowed.get(name, 0)
    if len(hits) > limit:
        for rel, line, text in hits:
            print("::error file=%s,line=%d::%s formats outside %s; %s"
                  % (rel, line, text, MODULE, FIX))
        print("%s: %d direct format call(s), allowlist %d" % (name, len(hits), limit))
        return 1
    if len(hits) < limit:
        # The ratchet. A repo that converts a call and leaves its entry alone has
        # bought itself free direct calls, and the list would never reach zero.
        print("::error::%s has %d direct format call(s) and the allowlist says %d; "
              "lower the entry to %d in this commit - the list only shrinks"
              % (name, len(hits), limit, len(hits)))
        return 1
    print("%s: %d direct call(s), allowlist %d" % (name, len(hits), limit))
    return 0


def selftest():
    tmp = tempfile.mkdtemp()
    ok = True

    def app(name, body, module=False):
        d = os.path.join(tmp, name)
        os.makedirs(os.path.join(d, "lib", "core"), exist_ok=True)
        open(os.path.join(d, "lib", "page.dart"), "w").write(body)
        if module:
            open(os.path.join(d, "lib", "core", "format.dart"), "w").write(
                "String d(DateTime x) => DateFormat('d MMM').format(x);\n")
        return d

    def expect(label, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print("::error::selftest: %s: expected %s, got %s" % (label, want, got))

    allowed = {"allowed": 2}
    expect("a clean app passes", check(app("clean", "void f() {}\n"), allowed), 0)
    expect("a call outside the module fails",
           check(app("dirty", "var x = DateFormat('d MMM');\n"), allowed), 1)
    expect("the module's own calls are not counted",
           check(app("mod", "void f() {}\n", module=True), allowed), 0)
    expect("a Material time formatter counts",
           check(app("time", "var t = l.formatTimeOfDay(TimeOfDay.now());\n"), allowed), 1)
    expect("a commented-out call does not count",
           check(app("commented", "// var x = DateFormat('d');\nvoid f() {}\n"), allowed), 0)
    expect("a repo at its allowlist passes",
           check(app("allowed", "var a = DateFormat('d'); var b = NumberFormat('#0');\n"),
                 allowed), 0)
    expect("a repo over its allowlist fails",
           check(app("allowed", "var a = DateFormat('d'); var b = NumberFormat('#0');"
                               " var c = DateFormat('M');\n"), allowed), 1)
    expect("a repo under its allowlist fails, so a conversion has to lower the entry",
           check(app("allowed", "var a = DateFormat('d');\n"), allowed), 1)
    if not ok:
        return 1
    print("format calls self-test: a call outside the module fails, the module's own "
          "calls pass, a Material time formatter counts, a comment does not, an "
          "allowlist entry is a ceiling rather than a licence, and a repo that converts "
          "a call without lowering its entry fails too")
    return 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    allowed = load_allowlist(ALLOWLIST)
    if "--allowlist" in argv:
        i = argv.index("--allowlist")
        allowed = load_allowlist(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    if not argv:
        print(__doc__)
        return 2
    repos = []
    if argv[0] == "--fleet":
        base = argv[1]
        for name in sorted(os.listdir(base)):
            p = os.path.join(base, name)
            if os.path.isdir(os.path.join(p, "lib")):
                repos.append(p)
    else:
        repos = argv
    bad = 0
    for r in repos:
        bad += check(r, allowed)
    print("format calls: %d repo(s), %d over their allowlist" % (len(repos), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
