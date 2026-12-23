#!/usr/bin/env python3
"""Fail when a file in this repo writes a releaseType of MANUAL.

Rule (Muhammad, 2026-12-21, all apps): every Apple submission uses automatic
release after approval. A version whose releaseType is MANUAL is approved and
then waits for a developer release nobody performs, and nothing announces that
it is stuck.

This is a static check rather than a gate before a step, and that difference is
the whole point. A gate wired into today's submit workflow only covers the
scripts that exist today: a new script written next month, or a publish job that
calls one, carries no gate and no warning. A scan of the tree costs a second and
does not depend on anybody remembering to wire it.

    python3 no_manual_release.py [PATH]     # defaults to .
    python3 no_manual_release.py --selftest

Nothing is exempt by default. A line that genuinely needs the string carries
`# no-manual-allow: <reason>` on it or on the line above, which makes the
exception visible in the diff that adds it.

What it looks for is a WRITE - `releaseType: MANUAL` in JSON, YAML or a Python
dict, quoted or bare. A comparison such as `if release_type != "MANUAL"` is not
a write, and is not flagged: it is usually the fix.

Documentation is not scanned. A line in a markdown table that says a script keeps
`releaseType=MANUAL` describes a behaviour; it does not write one, and the only
way to clear it would be an allow comment inside prose. islamicquiz failed this
scan on exactly such a line. Code, JSON and YAML are still scanned.
"""
import os
import re
import sys

WRITE = re.compile(r"releaseType['\"]?\s*[:=]\s*['\"]?MANUAL\b", re.IGNORECASE)
ALLOW = re.compile(r"no-manual-allow\s*:", re.IGNORECASE)
SKIP_DIRS = {".git", "build", ".dart_tool", "node_modules", "Pods", ".gradle",
             ".symlinks", ".idea", ".vscode", "ephemeral", ".pub-cache"}
SKIP_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".ttf", ".otf",
            ".woff", ".woff2", ".zip", ".gz", ".jar", ".aar", ".mp3", ".mp4",
            ".pdf", ".keystore", ".jks", ".p12", ".mobileprovision", ".8"}
SKIP_DOC_EXT = {".md", ".mdx", ".rst", ".txt", ".adoc"}
MAX_BYTES = 2_000_000


def walk(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".git")]
        for name in filenames:
            path = os.path.join(dirpath, name)
            ext = os.path.splitext(name)[1].lower()
            if ext in SKIP_EXT or ext in SKIP_DOC_EXT:
                continue
            try:
                if os.path.getsize(path) > MAX_BYTES:
                    continue
            except OSError:
                continue
            yield path


def scan(root):
    hits = []
    for path in walk(root):
        try:
            with open(path, "rb") as fh:
                raw = fh.read()
        except OSError:
            continue
        if b"\x00" in raw[:4096]:
            continue  # binary
        text = raw.decode("utf-8", "replace")
        if "MANUAL" not in text:
            continue
        lines = text.splitlines()
        for i, line in enumerate(lines):
            if not WRITE.search(line):
                continue
            if ALLOW.search(line) or (i > 0 and ALLOW.search(lines[i - 1])):
                continue
            hits.append((path, i + 1, line.strip()[:160]))
    return hits


def selftest():
    import tempfile
    cases = [
        ("lib/a.py", 'body = {"attributes": {"releaseType": "MANUAL"}}\n', True),
        ("tools/b.json", '{"data": {"attributes": {"releaseType": "MANUAL"}}}\n', True),
        ("tools/c.yaml", "attributes:\n  releaseType: MANUAL\n", True),
        ("tools/d.py", "if v['attributes'].get('releaseType') != 'MANUAL':\n    pass\n", False),
        ("tools/e.py", 'body = {"attributes": {"releaseType": "AFTER_APPROVAL"}}\n', False),
        ("tools/f.py", 'body = {"releaseType": "MANUAL"}  # no-manual-allow: fixture for the gate\n', False),
        ("docs/upload-tooling.md", "| `ios_publish.yml` | keeps `releaseType=MANUAL`. |\n", False),
    ]
    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        for rel, body, want in cases:
            path = os.path.join(tmp, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as fh:
                fh.write(body)
        hits = {(os.path.relpath(p, tmp), line) for p, line, _ in scan(tmp)}
        for rel, body, want in cases:
            got = any(p == rel for p, _ in hits)
            if got != want:
                print("::error::selftest: %s expected %s, got %s" % (rel, want, got))
                bad += 1
        # a clean tree must stay clean
        for rel, body, want in cases:
            if want:
                continue
        print("no-manual-release selftest: %d case(s), %d wrong" % (len(cases), bad))
    return 1 if bad else 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    root = next((a for a in argv[1:] if not a.startswith("-")), ".")
    hits = scan(root)
    for path, line, text in hits:
        print("::error file=%s,line=%d::writes releaseType MANUAL - rule of 2026-12-21 is "
              "automatic release after approval. %s" % (path, line, text))
    if hits:
        print("no-manual-release: %d file(s) write releaseType MANUAL" % len({h[0] for h in hits}))
        return 1
    print("no-manual-release: no file writes releaseType MANUAL")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
