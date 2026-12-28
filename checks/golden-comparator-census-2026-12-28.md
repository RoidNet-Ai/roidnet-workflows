# Golden-comparator census, 28 December

The first pass of the `golden-comparator` job in `flutter-check.yml`, run by hand
over the whole org before the job landed. The question: which apps carry a test
that installs its own `GoldenFileComparator`, so its golden assertions cannot
fail.

## Answer

**0 files in 1,163 repos, and the zero is after the seven were cleaned.** Seven
files in the pregnancy app installed one; they were cleaned on 28 December,
before this census ran, and two of the resulting assert runs went red. This is a
count taken after that cleanup, not evidence that the fleet was always clean. A
reader in a month must not take it as proof that nothing ever installed a
comparator here.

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

Scope: this org, and **default branches only**. Two gaps follow from that, both
worth knowing before anyone quotes the number:

- A branch that has not merged is not in the 9,208 files. On 28 December
  `pregnancytrackerdaybydaycalculator` carried `claude/redesign-v1` with 66 test
  files and 207 Dart files, 40 commits that day, none of it in this census. Read
  by hand at its tip (f0852d9b, 11:19) it holds no comparator either - commit
  25b32b79, "Seven frame checks stop reporting a pass they could not fail", is
  where they went - but that is one branch checked by hand, not a measurement.
- A repo outside `RoidNet-Ai` is not measured at all. This number says nothing
  about any other org or account.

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

The callers column comes from reading every workflow file on each repo's default
branch for `flutter-check.yml`, because the job reaches an app only if that app
calls the workflow. 14 of the 1,163 repos call it from no workflow at all. None of
the 14 is an app: none carries a `pubspec.yaml` or a test file, and they are the
rules, dashboard, audit-board and tooling repos. That is a different defect from a
dark app - there are no tests there to be wrongly green about - but their pushes
are still unjudged.

Calling the workflow is also not the same as running it. `pregnancytrackerdaybydaycalculator`
calls it from `shared-check.yml` on push, pull request and dispatch, and on 28
December its open pull request was conflicted with main (`mergeable: false`), so
GitHub created no pull_request runs for it: the day's 40 commits each carry one
check-run, `Analyze and test`, from the app's own `ci.yml`, dispatched by hand.
The last `Check` run on that branch was 27 December. A caller that is configured
is not a check that ran.
