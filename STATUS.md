# Status

The numbers below are measured, with the method and the date beside them, because
three different "the fleet" figures were quoted on 25 December and all three were
a page of an API listing.

## How many repos there are - 26 December 2026

Method: twelve listing pages of `/orgs/RoidNet-Ai/repos?per_page=100`, then one
`/repos/{owner}/{repo}/contents/` call per Dart repo to see what it holds. 1,017
contents calls, 49 seconds, 0 errors. Repeatable: `run_audit.py` is not needed for
this, the listing alone gives the first line.

| what | count | what it is the population for |
| --- | --- | --- |
| repos in the org | 1,164 | everything |
| Dart repos | 1,017 | **code gates**: analyze, tests, format calls, glyphs |
| Dart repos with `lib/` | 1,017 | the same 1,017 - every one has lib/, pubspec.yaml and test/ |
| Dart repos with `store/` | 285 | **anything about store frames**: captures, card fill, listing art |
| Python repos | 139 | tooling; not read |
| other (HTML, JS, C++, none) | 8 | not read |
| archived | 1 | - |
| forks | 0 | - |

So: 1,017 apps, not 85 and not 1,164. Any sentence that begins "every repo" means
one of these columns, and should say which. 85 was page one of twelve.

## Unproven, and why - 26 December 2026

Thirteen repos were converted to `lib/core/format.dart` on 25-26 December and their
Check runs **did not start**: every job died in 7-9 seconds with zero steps and no
runner. That is the account's runner block, not the code, and it is the same block
that has private repos stalled since 11 December. These are **unproven**, not green
and not broken:

dogvaccineschedule, appliancecourse, dieselcourse, linemancourse, locksmithcourse,
maintechprep, mloprep, motorcyclepermit, polisakademisi, qiyada, solarprep, tahsili,
thanaweyaprep.

Do not re-run them expecting a different answer until the block is lifted.

Proven by a real run: mileagetracker (bba341d, whole suite green, gate-33 included),
and gate-33 green on migrainediary, travel.packinglist, auscitizenshiptest, kpssales
and yds, whose remaining reds are other gates.

## Coverage hole

`ykstytdeneme` has eight workflows and no `shared-check.yml` caller, so the shared
check suite - analyze, the whole test suite, the store scans and every gate
including gate-33 - has never run there. Named, not closed: adding a caller to a
repo whose suite has never run is a decision, not a fix.

## The format gate, and the two counts - 26 December 2026

The allowlist was **empty for the shapes the gate could see** on 26 December, with
every repo in the fleet held at zero direct `DateFormat(`, `NumberFormat(` and
`MaterialLocalizations.formatX(` calls. It now also carries **the count for the
shapes it could not**: the named constructors - `DateFormat.yMMMd(...)`,
`NumberFormat.currency(...)` and the rest - which build a formatter and format
exactly as a literal one does. Counted by the extended detector over all 1,017 Dart
repos: **29 call sites in 21 repos**. Both sentences belong together; either alone
is false.

That number went from 0 to 29 without a line of app code changing. It is a finding
about the gate, not a regression in the repos, and the commit that lands it names
all 21.

## Why the money files were read before they were touched

`formatNumberIn(locale, pattern)` exists because invoice and savingscircle.organizer
format money as `en` for Turkish and German as well as Arabic - an amount reads
1,234.50 in every language - where the module's own `formatNumber` keeps the app's
separators. The locale policy stays in the app's `money.dart`; the formatter is made
in one place. invoice's answer was neither "convert to formatMoney" nor "leave it":
it was a third shape, and reading the file first is the only reason it was found.
