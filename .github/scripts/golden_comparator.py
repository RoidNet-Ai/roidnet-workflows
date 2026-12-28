#!/usr/bin/env python3
"""Report a test that installs its own golden comparator, so its goldens cannot fail.

The finding, 28 December
------------------------
Twelve test files in the pregnancy app call `matchesGoldenFile`. Seven of them
installed a `GoldenFileComparator` subclass whose `compare()` wrote the image to
disk and returned `true`. Every golden assertion in those seven files therefore
passed unconditionally, and rewrote the frame on every run whether or not
`--update-goldens` was passed. Their green was a statement that the code ran, not
that any frame matched. The comparator was deleted from those seven, two of the
resulting assert runs went red, and that is how the drift was found at all.

It came back the same day. After the comparator was deleted from four files, the
same lane wrote two brand-new shots tests with the comparator in them again. The
habit lives in the template the harnesses are copied from, so a cleanup does not
hold; a check in the workflow every app already runs does.

Why it is here and not in the app
---------------------------------
For the reason the store-compliance scan is here: a rule enforced by a file the
work can delete is a suggestion. This script is fetched from the commit of the
reusable workflow (`.shared-guard/.github/scripts/`), runs over the app's own
tree, and no app can remove it.

What it looks for
-----------------
  class      a class in the app's tree that extends, implements or mixes in
             `GoldenFileComparator`. That is the shape: a comparator the test
             hands to the framework decides for itself whether a frame matched.
  install    an assignment to `goldenFileComparator` whose right-hand side is
             not a restore and not a plain `LocalFileComparator(...)`.

Not offences, and named as notes when they are seen:
  restore    `goldenFileComparator = defaultComparator;` - the documented way to
             put the real comparator back after a test that needed a different
             one. The identifier has to be one the same file read out of
             `goldenFileComparator` first, or read as a default/original/saved
             name.
  local      `goldenFileComparator = LocalFileComparator(Uri.parse(...));` - the
             framework's own comparator, pointed at a different directory. It
             compares; it does not always pass.

A frame count is printed beside the finding count, because "0 comparators" and
"0 files that compare a frame at all" look identical in a log and are not the
same statement.

Modes
-----
`--mode=report` (the default, and what GOLDEN_COMPARATOR sets) prints a warning
annotation per file and exits 0. It is the first pass over a fleet of about 1,160
repos: a hard failure would turn every app that carries the shape red on the same
morning, and a red that appears for everyone at once is a red everyone learns to
ignore. `--mode=block` makes it an error, and is the later change, made once the
fleet is clean and a red would mean a regression rather than a census.

A tree this gate cannot read is fatal in every mode: a gate that cannot see its
input must not report clean.

Usage
-----
    golden_comparator.py [ROOT]           # defaults to the current directory
    golden_comparator.py ROOT --mode=block
    golden_comparator.py --selftest
"""
import os
import re
import sys

# Directories that are not the app's own source. `.shared-guard` is this
# repository checked out beside the app, and its own selftest fixtures carry a
# comparator on purpose; scanning it would report the guard for testing itself.
SKIP_DIRS = {
    ".git", ".dart_tool", ".gradle", ".shared-guard", ".symlinks", ".idea",
    ".vscode", "build", "node_modules", "Pods", ".pub-cache",
}

# A class that decides whether a golden matched. `[^{;]*` rather than `.*` so a
# declaration on one line is read and a `GoldenFileComparator` mentioned in a
# comment after a class body is not.
CLASS = re.compile(
    r"\bclass\s+([A-Za-z_][A-Za-z0-9_]*)"
    r"[^{;]*?\b(?:extends|implements|with)\b[^{;]*\bGoldenFileComparator\b")

# `goldenFileComparator = ...`, but not `==`, and not a field of something else
# (`foo.goldenFileComparator`), which is not the framework's slot.
ASSIGN = re.compile(r"(?<![A-Za-z0-9_.$])goldenFileComparator\s*=(?!=)")

# The identifier a file read the real comparator into before replacing it.
SAVED = re.compile(
    r"\b(?:final|var|const|late\s+final)\s+(?:[A-Za-z_][A-Za-z0-9_<>, ?]*\s+)?"
    r"([A-Za-z_][A-Za-z0-9_]*)\s*=\s*goldenFileComparator\s*;")

RESTORE_NAME = re.compile(r"(?i)default|original|previous|saved|real")

GOLDEN_CALL = re.compile(r"matchesGoldenFile\s*\(")


def dart_files(root):
    out = []
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            if name.endswith(".dart"):
                out.append(os.path.join(base, name))
    return sorted(out)


def judge(root):
    """Return (fatal, findings, notes, files_read, golden_files)."""
    fatal, findings, notes = [], [], []
    if not os.path.isdir(root):
        return [f"golden comparator: {root} is not a directory, so nothing was read"], \
            findings, notes, 0, 0
    files = dart_files(root)
    if not files:
        return fatal, findings, [
            "golden comparator: no Dart file in this tree - a scan of nothing is not a "
            "clean scan, and a repo with no test sources has nothing to install a "
            "comparator in"], 0, 0
    golden_files = 0
    for path in files:
        rel = os.path.relpath(path, root).replace(os.sep, "/")
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError as e:
            fatal.append(f"golden comparator: {rel} could not be read ({e}), so this tree "
                         f"was not judged")
            continue
        if GOLDEN_CALL.search(text):
            golden_files += 1
        saved = set(SAVED.findall(text))
        for m in CLASS.finditer(text):
            line = text[:m.start()].count("\n") + 1
            findings.append((rel, line,
                             f"defines {m.group(1)}, which extends GoldenFileComparator - "
                             f"a comparator a test installs decides for itself whether its "
                             f"own frames matched, and one that returns true makes every "
                             f"matchesGoldenFile in that file pass without comparing "
                             f"anything"))
        for m in ASSIGN.finditer(text):
            line = text[:m.start()].count("\n") + 1
            start = text.rfind("\n", 0, m.start()) + 1
            end = text.find("\n", m.end())
            rhs = text[m.end():end if end != -1 else len(text)].strip().rstrip(";").strip()
            name = re.match(r"([A-Za-z_][A-Za-z0-9_]*)", rhs)
            if rhs.startswith("LocalFileComparator"):
                notes.append(f"{rel}:{line} points goldenFileComparator at a "
                             f"LocalFileComparator - the framework's own comparator, "
                             f"which compares")
                continue
            if name and (name.group(1) in saved or RESTORE_NAME.search(name.group(1))):
                notes.append(f"{rel}:{line} puts the real comparator back "
                             f"(goldenFileComparator = {name.group(1)})")
                continue
            findings.append((rel, line,
                             f"assigns goldenFileComparator = {rhs[:60] or '(empty)'} - a "
                             f"comparator installed by a test decides whether its own "
                             f"frames matched"))
    return fatal, findings, notes, len(files), golden_files


def selftest():
    import tempfile

    fails = []

    def expect(what, ok, detail=""):
        if not ok:
            fails.append(f"{what} ({detail})")

    # The shape from 28 December: writes the image out and returns true.
    COMPARATOR = """import 'dart:io';
import 'dart:typed_data';
import 'package:flutter_test/flutter_test.dart';

class _AlwaysTrue extends GoldenFileComparator {
  @override
  Future<bool> compare(Uint8List imageBytes, Uri golden) async {
    final file = File('build/shots/${golden.pathSegments.last}');
    await file.create(recursive: true);
    await file.writeAsBytes(imageBytes);
    return true;
  }

  @override
  Future<void> update(Uri golden, Uint8List imageBytes) async {}
}

void main() {
  testWidgets('today in English', (tester) async {
    goldenFileComparator = _AlwaysTrue(Uri.parse('test/'));
    await expectLater(find.byType(Text), matchesGoldenFile('goldens/today_en.png'));
  });
}
"""

    RESTORE = """import 'package:flutter_test/flutter_test.dart';

void main() {
  final defaultComparator = goldenFileComparator;
  setUpAll(() {
    goldenFileComparator = LocalFileComparator(Uri.parse('test/'));
  });
  tearDownAll(() {
    goldenFileComparator = defaultComparator;
  });
  testWidgets('today in English', (tester) async {
    await expectLater(find.byType(Text), matchesGoldenFile('goldens/today_en.png'));
  });
}
"""

    ORDINARY = """import 'package:flutter_test/flutter_test.dart';

void main() {
  test('two and two', () {
    expect(2 + 2, 4);
  });
}
"""

    def tree(files):
        root = tempfile.mkdtemp()
        for rel, body in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(body)
        return root

    root = tree({"test/shots_test.dart": COMPARATOR})
    fatal, found, notes, read, golden = judge(root)
    expect("a comparator class is found", any("_AlwaysTrue" in x[2] for x in found), str(found))
    expect("the finding names the file and the line",
           any(x[0] == "test/shots_test.dart" and x[1] == 5 for x in found), str(found))
    expect("the file is counted as comparing a frame", golden == 1, str(golden))
    expect("a comparator tree is not fatal", not fatal, str(fatal))

    root = tree({"tool/shots/comparator.dart": COMPARATOR})
    fatal, found, notes, read, golden = judge(root)
    expect("a comparator outside test/ is found too",
           any(x[0] == "tool/shots/comparator.dart" for x in found), str(found))

    root = tree({"test/shots_test.dart": RESTORE})
    fatal, found, notes, read, golden = judge(root)
    expect("a restore and a LocalFileComparator are not offences", not found, str(found))
    expect("they are named as notes", len(notes) == 2, str(notes))

    root = tree({"test/smoke_test.dart": ORDINARY, "lib/main.dart": "void main() {}\n"})
    fatal, found, notes, read, golden = judge(root)
    expect("an ordinary tree passes", not fatal and not found, str(fatal + found))
    expect("it says how many files it read", read == 2, str(read))

    root = tree({})
    fatal, found, notes, read, golden = judge(root)
    expect("a tree with no Dart files is not an offence", not fatal and not found,
           str(fatal + found))
    expect("and it says so instead of reporting clean", bool(notes), str(notes))

    fatal, found, notes, read, golden = judge("/nonexistent-golden-comparator-selftest")
    expect("a tree that does not exist is fatal", bool(fatal), str(fatal))

    if fails:
        for x in fails:
            print(f"::error::golden comparator self-test failed: {x}")
        return 1
    print("golden comparator self-test: a comparator class is found by file and line, in "
          "test/ and outside it; an assignment of a custom comparator is found; a restore "
          "and a LocalFileComparator are named and not failed; ordinary code is left "
          "alone; a tree with no Dart files says so; a tree that does not exist is fatal")
    return 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    mode = os.environ.get("GOLDEN_COMPARATOR", "report").strip().lower()
    root = "."
    for a in argv:
        if a.startswith("--mode="):
            mode = a.split("=", 1)[1].strip().lower()
        elif not a.startswith("--"):
            root = a
    blocking = mode == "block"
    fatal, findings, notes, read, golden_files = judge(root)
    for n in notes:
        print(f"note: {n}")
    for x in fatal:
        print(f"::error::{x}")
    for rel, line, msg in findings:
        print(f"::{'error' if blocking else 'warning'} file={rel},line={line}::{rel}:{line} "
              f"{msg}")

    hit_files = sorted({rel for rel, _, _ in findings})
    summary = f"golden comparator: {read} Dart file(s) read, {golden_files} call " \
              f"matchesGoldenFile, {len(hit_files)} install a comparator " \
              f"({len(findings)} finding(s))"
    print(summary)
    if summary_path := os.environ.get("GITHUB_STEP_SUMMARY"):
        try:
            with open(summary_path, "a", encoding="utf-8") as fh:
                fh.write(f"### Golden comparator\n\n{summary}\n\n")
                for rel, line, msg in findings:
                    fh.write(f"- `{rel}:{line}` {msg}\n")
        except OSError:
            pass

    if fatal:
        return 1
    if findings:
        if blocking:
            print(f"golden comparator: {len(hit_files)} file(s) install their own comparator")
            return 1
        print(f"golden comparator: {len(hit_files)} file(s) with {len(findings)} finding(s); "
              f"not failing because "
              f"GOLDEN_COMPARATOR={mode}. Flip this check to a failure once the fleet is "
              f"clean - that is a separate change, made with the count in hand.")
        return 0
    print("golden comparator: no file in this tree installs its own golden comparator")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
