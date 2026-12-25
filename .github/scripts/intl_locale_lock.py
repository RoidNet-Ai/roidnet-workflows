"""Fail an app whose lib/ assigns Intl.defaultLocale.

The owner rule is Latin digits in every language, and twenty-five DateFormat calls
across the fleet are correct today only because nothing sets Intl.defaultLocale: the
package defaults to en_US, so a bare DateFormat('yyyy-MM-dd') prints Latin digits
whatever the app's language is.

That holds by accident. One app assigning Intl.defaultLocale for Arabic turns every
one of those calls into Arabic-Indic output in a single commit, with no code change
anywhere near them, and nobody would think to look for the cause in the app that set
it. The digits are checked in the app that prints them; the assignment would be in a
different app entirely.

So this is a red, not a warning and not a count. The day it is assigned, the fleet's
digit behaviour changes silently, and the app that did it is not where the defects
appear.

Intl.systemLocale is reported too, in the same line: it is the same lever under a
different name, and an app that sets it has the same effect on everything downstream.

  intl_locale_lock.py [ROOT]     # defaults to the current directory
  intl_locale_lock.py --selftest
"""
import os
import re
import sys

ASSIGN = re.compile(r"\bIntl\.(defaultLocale|systemLocale)\s*(?:\?\?=|\+=|=)(?!=)")


def code_part(line):
    """The line with its trailing comment removed, and nothing inside a string."""
    out, i, quote = [], 0, None
    while i < len(line):
        ch = line[i]
        if quote:
            out.append(ch)
            if ch == quote and (i == 0 or line[i - 1] != "\\"):
                quote = None
        elif ch in "'\"":
            quote = ch
            out.append(ch)
        elif ch == "/" and i + 1 < len(line) and line[i + 1] == "/":
            break
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def strings_removed(code):
    """Drop string literals: a message about the locale is not an assignment."""
    return re.sub(r"'[^']*'|\"[^\"]*\"", "''", code)


def scan(root):
    hits = []
    lib = os.path.join(root, "lib")
    if not os.path.isdir(lib):
        return hits
    for base, dirs, files in os.walk(lib):
        dirs[:] = [d for d in dirs if d not in (".git", "build", ".dart_tool")]
        for name in sorted(files):
            if not name.endswith(".dart"):
                continue
            path = os.path.join(base, name)
            try:
                lines = open(path, encoding="utf-8", errors="ignore").read().split("\n")
            except OSError:
                continue
            for n, line in enumerate(lines, 1):
                code = strings_removed(code_part(line))
                m = ASSIGN.search(code)
                if m:
                    hits.append((os.path.relpath(path, root), n,
                                 "Intl.%s" % m.group(1), line.strip()))
    return hits


def selftest():
    import tempfile

    ok = True
    with tempfile.TemporaryDirectory() as root:
        os.makedirs(os.path.join(root, "lib", "core"), exist_ok=True)

        def write(name, body):
            with open(os.path.join(root, "lib", name), "w", encoding="utf-8") as fh:
                fh.write(body)

        write("plain.dart", "void f() { final d = DateTime.now(); }\n")
        if scan(root):
            print("FAIL a file with no locale assignment was flagged")
            ok = False

        write("comment.dart", "// Intl.defaultLocale, which nothing sets\nvoid f() {}\n")
        if scan(root):
            print("FAIL a comment about Intl.defaultLocale was flagged")
            ok = False

        write("string.dart", "const s = 'never assign Intl.defaultLocale = x';\n")
        if scan(root):
            print("FAIL a string literal mentioning the assignment was flagged")
            ok = False

        write("compare.dart", "bool f() => Intl.defaultLocale == 'ar';\n")
        if scan(root):
            print("FAIL a comparison against Intl.defaultLocale was flagged")
            ok = False

        write("assign.dart", "void f() {\n  Intl.defaultLocale = 'ar';\n}\n")
        hits = scan(root)
        if len(hits) != 1 or hits[0][1] != 2:
            print("FAIL the assignment was not flagged at its line: %r" % (hits,))
            ok = False

        write("assign.dart", "void f() {\n  Intl.defaultLocale ??= 'ar';\n}\n")
        if not scan(root):
            print("FAIL the ??= form was not flagged")
            ok = False

        write("assign.dart", "void f() {\n  Intl.systemLocale = 'ar';\n}\n")
        if not scan(root):
            print("FAIL Intl.systemLocale was not flagged")
            ok = False
    print("intl_locale_lock selftest: %s" % ("ok" if ok else "FAILED"))
    return 0 if ok else 1


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    if "--selftest" in argv:
        return selftest()
    root = args[0] if args else "."
    hits = scan(root)
    if not hits:
        print("ok: nothing in lib/ assigns Intl.defaultLocale")
        return 0
    for path, line, what, text in hits:
        print("::error file=%s,line=%d::%s is assigned here. The fleet's Latin-digit rule "
              "holds only because nothing sets it: every bare DateFormat call in every app "
              "would change with it. Format with an explicit locale instead."
              % (path, line, what))
    print("intl default locale: %d assignment(s)" % len(hits))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
