#!/usr/bin/env python3
"""Read the artifact name or path out of an app's own upload-artifact step.

    python3 upload_spec.py <workflow-file> name|path

The release workflow used to assume the artifact was called
"store-screenshots". No app in the fleet calls it that: kpssales uploads
"kpssales-screenshots", and the release stopped on it. The app's own workflow
is the only source that cannot go stale, because it is the file that uploads.

Prints the value and exits 0. Prints the fleet's commonest default when the
file has no upload step or no such key, so a caller never gets an empty string.
"""
import re
import sys

DEFAULTS = {"name": "store-screenshots", "path": "store-shots"}


def find(text, key):
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if "upload-artifact" not in line:
            continue
        indent = len(line) - len(line.lstrip())
        for nxt in lines[i + 1 : i + 30]:
            if not nxt.strip():
                continue
            if (len(nxt) - len(nxt.lstrip())) <= indent and not nxt.lstrip().startswith("-"):
                break
            m = re.match(r"\s+%s:\s*(\S+)" % key, nxt)
            if m:
                return m.group(1).strip("'\"")
        break
    return ""


def main():
    if len(sys.argv) != 3 or sys.argv[2] not in DEFAULTS:
        print("usage: upload_spec.py <workflow-file> name|path", file=sys.stderr)
        return 2
    try:
        text = open(sys.argv[1], encoding="utf-8", errors="replace").read()
    except OSError:
        print(DEFAULTS[sys.argv[2]])
        return 0
    print(find(text, sys.argv[2]) or DEFAULTS[sys.argv[2]])
    return 0


if __name__ == "__main__":
    sys.exit(main())
