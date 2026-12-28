# Golden-comparator census, 28 December

The first pass of the `golden-comparator` job in `flutter-check.yml`, run by hand
over the whole org before the job landed. The question: which apps carry a test
that installs its own `GoldenFileComparator`, so its golden assertions cannot
fail.

## Answer

**0 files in 1,163 repos.** No app in this org installs a comparator today. The
seven that did - in the pregnancy app - were cleaned on 28 December, before this
census ran.

That zero is the useful part of the number, and it is not a reason to skip the
check. The comparator came back the same day it was deleted, in two brand-new
shots tests written from the same template as the seven. A census is a
photograph; the check is what stops the next drop. The zero is what makes the
check's first pass quiet, and it is the baseline a future non-zero is measured
against.

## What was read

| | |
|---|---|
| Repos in `RoidNet-Ai`, not archived | 1,163 |
| Repos with a `pubspec.yaml` | 1,148 |
| Dart files read | 9,208 |
| Repos that call `matchesGoldenFile` | 339 |
| `matchesGoldenFile` calls | 719 |
| Files that define or install a comparator | 0 |
| Repos that call `flutter-check.yml` | 1,149 of 1,163 |

Coverage: every `.dart` file under `test/` and `integration_test/`, plus every
`.dart` file anywhere whose name carries golden, comparator, shot, capture,
frame or screenshot. The CI check itself reads every `.dart` in the app, so the
job is strictly wider than this census: a comparator defined in a file with an
unremarkable name would be missed here and caught there.

Scope: this org only. A repo outside `RoidNet-Ai` is not measured by this
number, and the two shots tests that came back on 28 December were not in it.

## What the check reports

Two shapes, by file and line:

- a class that extends, implements or mixes in `GoldenFileComparator`;
- an assignment to `goldenFileComparator` whose right-hand side is neither a
  restore (`= defaultComparator`) nor a plain `LocalFileComparator(...)`.

Both are the same defect in two spellings: the comparator decides whether the
frame matched, so a comparator that writes the image and returns true makes every
`matchesGoldenFile` in that file pass without comparing anything, and rewrites
the frame on every run whether or not `--update-goldens` was passed.

A restore and a `LocalFileComparator` are named as notes and never failed. They
compare, and they are the documented way to point goldens at another directory.

## How it was run

`checks/fleet/`-style pass: the tree API for each repo, then each candidate file
fetched and grepped, resuming from a JSONL. Two passes - one over `test/` only,
one over `test/` plus name-matched files - both returned zero, and the second is
the number above. 0 API errors, 0 repos unread.

The callers column comes from reading every workflow file in each repo for
`flutter-check.yml`, because the job reaches an app only if that app calls the
workflow. 14 of the 1,163 repos call it from no workflow at all: their pushes run
no check of any kind, which is the caller question `gate_wiring.py` fails on and
this job inherits.
