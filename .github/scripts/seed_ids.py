#!/usr/bin/env python3
"""Refuse a store seed that names an id the app's own content does not have.

The defect this exists for: a screenshot seed marks a question, a lesson or a
product as answered that does not exist. The frame renders, the numbers look
plausible, and the id is attached to nothing - so a card meant to name the
weakest area comes out empty and nobody can see why. Found on 22 December in
cdlprep, whose seed marked ab-002 and ab-003 as answered when the bank holds
ab-001 and ab-004 only.

What it reads: the shot harness in test/ (the file whose name mentions shot,
screenshot or seed), the map literals assigned to names about answers, attempts,
correct, missed, seen or done, and the keys of those maps. Each key that looks
like a content id - a separator and a digit, so `gk-020` and `lesson_4` but not
`locale` or `themeCode` - has to appear somewhere in the app's own content:
assets/, lib/ and any other json outside test/.

Usage:
    seed_ids.py [ROOT]                 scan an app tree (default: .)
    seed_ids.py --selftest             prove the rule still fires
    seed_ids.py --mode=audit|block     default block
"""
import glob
import json
import os
import re
import sys
import tempfile

SEED_NAME = re.compile(r"(shot|screenshot|seed)", re.I)
ID_NAME = re.compile(r"(attempt|correct|missed|answer|seen|done|^ids$|_ids$|ids$)", re.I)
# A key that looks like content: a separator and a digit, or a short letter run
# and a two-digit number. The second shape is not decoration: accuplacer, actprep,
# mdcat, tabc, kafaatteacher, polisakademisi and urdugrammar number their banks
# q001 / a001 / e001, and a rule that only knew the dashed shape would have called
# every one of them clean while their seeds named ids none of them hold.
ID_SHAPE = re.compile(
    r"^[a-z][a-z0-9]*(?:[-_][a-z0-9]+)*[-_]\d+[a-z0-9]*$"
    r"|^[a-z]{1,5}-\d+$"
    r"|^[a-z]{1,6}\d{2,}$")

ASSIGN = re.compile(
    r"(?:final|var|const)?\s*(\w+)\s*=\s*(?:<[^>]*>)?\{([^{}]*)\}", re.S)
INLINE_MAP = re.compile(r"'(\w+)'\s*:\s*\{([^{}]*)\}", re.S)
LIST_ASSIGN = re.compile(
    r"(?:final|var|const)?\s*(\w+)\s*=\s*(?:<[^>]*>)?\[([^\[\]]*)\]", re.S)
INLINE_LIST = re.compile(r"'(\w+)'\s*:\s*\[([^\[\]]*)\]", re.S)
QUOTED = re.compile(r"'([^']+)'")

SKIP_DIRS = {".git", "build", ".dart_tool", "Pods", ".gradle", "node_modules",
             ".idea", ".vscode", "test", "integration_test", "tool", "ios", "android"}


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def seed_files(root):
    out = []
    for pat in ("test/**/*.dart",):
        for p in glob.glob(os.path.join(root, pat), recursive=True):
            name = os.path.basename(p)
            if SEED_NAME.search(name):
                out.append(p)
    return sorted(set(out))


def content_blob(root):
    """Everything the app itself declares: assets, lib, and stray json."""
    parts = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            if not name.endswith((".json", ".dart", ".csv", ".yaml", ".yml")):
                continue
            parts.append(read(os.path.join(dirpath, name)))
    return "\n".join(parts)


def seeded_ids(text):
    """The ids a seed names as answered, in a position that means content.

    Interpolations are removed first: a generated key such as
    'gk-${i.toString().padLeft(3, '0')}' is not a literal id, and its braces
    otherwise end the map match early and hide every literal key beside it.
    """
    text = re.sub(r"\$\{[^}]*\}", "", text)
    ids = []
    for name, body in ASSIGN.findall(text):
        if ID_NAME.search(name):
            ids += [k for k in QUOTED.findall(body) if ID_SHAPE.match(k)]
    for name, body in INLINE_MAP.findall(text):
        if ID_NAME.search(name):
            ids += [k for k in QUOTED.findall(body) if ID_SHAPE.match(k)]
    for name, body in LIST_ASSIGN.findall(text):
        if ID_NAME.search(name):
            ids += [k for k in QUOTED.findall(body) if ID_SHAPE.match(k)]
    for name, body in INLINE_LIST.findall(text):
        if ID_NAME.search(name):
            ids += [k for k in QUOTED.findall(body) if ID_SHAPE.match(k)]
    return sorted(set(ids))


NO_HARNESS = "no seed or catalog file in test/"


def scan_report(root):
    """(offenders, notes, coverage) for one app tree.

    coverage is (measured, seed_files, ids_checked, reason). A repo with no seed
    file, or with seed files that name no content id, has not exercised this
    rule: the gate says so and counts it separately rather than printing a green
    that reads as a pass. The distinction is the whole point - 84 clean lines
    must not add up to a fleet that was checked when two of them were.

    Offender is (file, id, message).
    """
    offenders, notes = [], []
    seeds = seed_files(root)
    if not seeds:
        notes.append("no shot harness in test/, nothing to check")
        return offenders, notes, (False, 0, 0, NO_HARNESS)
    content = content_blob(root)
    checked = 0
    for path in seeds:
        ids = seeded_ids(read(path))
        checked += len(ids)
        for i in ids:
            if i not in content:
                offenders.append((
                    os.path.relpath(path, root), i,
                    f"the seed names {i!r}, which is in no content file of this app"))
    notes.append(f"{len(seeds)} seed file(s), {checked} seeded id(s) checked")
    if not checked:
        return offenders, notes, (
            False, len(seeds), 0,
            f"{len(seeds)} seed file(s) in test/ name no content id, "
            f"so there is no id to check")
    return offenders, notes, (True, len(seeds), checked, None)


def scan(root):
    """Return (offenders, notes). Kept for callers that only want the findings."""
    offenders, notes, _coverage = scan_report(root)
    return offenders, notes


# --- self-test -------------------------------------------------------------

CLEAN = {
    "pubspec.yaml": "name: demo\n",
    "assets/questions/bank.json": '{"questions": [{"id": "gk-001"}, {"id": "gk-020"}]}',
    "lib/app.dart": "void main() {}\n",
    "test/screenshot_test.dart": (
        "void main() {\n"
        "  final demoAttempts = <String, int>{'gk-001': 1, 'gk-020': 2};\n"
        "  SharedPreferences.setMockInitialValues({'attempts': demoAttempts});\n"
        "}\n"),
}

OFFENCE = {
    "test/screenshot_test.dart": (
        "void main() {\n"
        "  final demoAttempts = <String, int>{'gk-001': 1, 'ab-002': 1};\n"
        "  SharedPreferences.setMockInitialValues({'attempts': demoAttempts});\n"
        "}\n"),
}

# Shapes that must keep passing: a prefs key with a digit, a frame name, a
# locale code, and a field key that is not an id at all.
UNDASHED = {
    "test/screenshot_test.dart": (
        "void main() {\n"
        "  final demoAttempts = <String, int>{'q001': 1, 'q900': 1};\n"
        "  SharedPreferences.setMockInitialValues({'attempts': demoAttempts});\n"
        "}\n"),
}

PASSING = {
    "a prefs key with a digit is not a content id": {
        "test/store_shots_test.dart": (
            "void main() {\n"
            "  SharedPreferences.setMockInitialValues({'progress_v1': '{}'});\n"
            "}\n"),
    },
    "frame names in a list are not content ids": {
        "test/store_shots_test.dart": (
            "void main() {\n"
            "  final frames = ['store-01-home', 'store-02-plan'];\n"
            "}\n"),
    },
    "an undashed id that exists passes": {
        "assets/questions/bank.json": (
            '{"questions": [{"id": "gk-001"}, {"id": "gk-020"}, '
            '{"id": "q001"}, {"id": "q002"}]}'),
        "test/store_shots_test.dart": (
            "void main() {\n"
            "  final demoAttempts = <String, int>{'q001': 1};\n"
            "}\n"),
    },
    "a seeded id that exists passes": {
        "test/store_shots_test.dart": (
            "void main() {\n"
            "  final seen = <String>['gk-001'];\n"
            "}\n"),
    },
}


def build_tree(base, files):
    for rel, text in files.items():
        path = os.path.join(base, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)


def selftest():
    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, "clean")
        build_tree(root, CLEAN)
        off, _ = scan(root)
        if off:
            failures.append(f"a clean tree was flagged: {off}")

    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, "bad")
        files = dict(CLEAN)
        files.update(OFFENCE)
        build_tree(root, files)
        off, _ = scan(root)
        if not off:
            failures.append("NOT CAUGHT: a seed naming an id the app does not have")

    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, "undashed")
        files = dict(CLEAN)
        files["assets/questions/bank.json"] = '{"questions": [{"id": "q001"}, {"id": "q002"}]}'
        files.update(UNDASHED)
        build_tree(root, files)
        off, _ = scan(root)
        if not off:
            failures.append("NOT CAUGHT: an undashed invented id (q900)")

    # A repo with no seed file has not been checked, and must not read as clean.
    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, "bare")
        build_tree(root, {"lib/app.dart": "void main() {}\n"})
        off, notes, coverage = scan_report(root)
        measured, seed_count, ids_checked, reason = coverage
        if off:
            failures.append(f"a tree with no seed file was flagged: {off}")
        if measured:
            failures.append("a tree with no seed file counted as measured")
        if reason != NO_HARNESS:
            failures.append(f"a tree with no seed file gave the wrong reason: {reason!r}")

    # A seed file that names no content id exercises nothing.
    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, "noids")
        build_tree(root, {
            "lib/app.dart": "void main() {}\n",
            "test/store_shots_test.dart": (
                "void main() {\n"
                "  SharedPreferences.setMockInitialValues({'theme': 'dark'});\n"
                "}\n"),
        })
        off, notes, coverage = scan_report(root)
        measured = coverage[0]
        if off:
            failures.append(f"a seed naming no id was flagged: {off}")
        if measured:
            failures.append("a seed naming no content id counted as measured")

    for name, extra in PASSING.items():
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "ok")
            files = dict(CLEAN)
            files.update(extra)
            build_tree(root, files)
            off, _notes, coverage = scan_report(root)
            if off:
                failures.append(f"a permitted shape was flagged ({name}): {off}")
            if not coverage[0]:
                failures.append(f"a permitted shape was not measurable ({name}): {coverage[3]}")

    if failures:
        for f in failures:
            print(f"::error::seed id check self-test failed: {f}")
        return 1
    print("seed id check self-test: the invented id is caught, the permitted shapes pass")
    return 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    mode = "block"
    for a in argv:
        if a.startswith("--mode="):
            mode = a.split("=", 1)[1]
    args = [a for a in argv if not a.startswith("-")]
    root = args[0] if args else "."
    if not os.path.isdir(root):
        print(f"::error::seed id check: {root} is not a directory")
        return 1
    offenders, notes, coverage = scan_report(root)
    measured, seed_count, ids_checked, reason = coverage
    for n in notes:
        print(f"note: {n}")
    if not measured:
        print(f"not measurable here: {reason}")
    for rel, i, msg in offenders:
        line = f"::{'error' if mode == 'block' else 'warning'} file={rel}::{msg}"
        print(line)
    if not measured:
        # Not a pass and not a failure: nothing was checked. The three counts sit
        # on every run so no reader can total the greens into a checked fleet.
        print(f"seed ids: {len(offenders)} failed, 0 measured, 1 not measurable ({reason})")
        return 0
    print(f"seed ids: {len(offenders)} failed, 1 measured, 0 not measurable "
          f"({ids_checked} id(s) in {seed_count} seed file(s))")
    if not offenders:
        return 0
    if mode != "block":
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
