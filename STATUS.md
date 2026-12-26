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

## The two gates, at zero - 26 December 2026

Both numbers below were measured the same way: fix, then let the gate call the fixed
sites stale (proof the fix landed where the list pointed), then re-measure over all
1,017 Dart repos, then re-clone a handful from origin and measure those fresh, because
measuring your own working copies is not evidence.

**gate-33, format calls.** 0 direct calls outside `lib/core/format.dart`, allowlist
empty. The count went 77 in 28 repos (25 Dec, literals only) -> 0 for those shapes ->
29 in 21 repos when the detector learned to count named constructors -> 0 again. The
re-measure that agreed: all 1,017 repos, 0 calls, 0 repos; then 23 fresh re-clones,
0 again.

**gate-34, header titles.** Blocking since 26 December, and it runs in the
store-compliance job beside gate-33 rather than in `check` - which matters when
someone goes looking for it after a red. 54 of 54 fixed, allowlist empty, 0 hits
and 0 stale over all 1,017. The seed read 84 of the 1,017 repos and found 23; the fleet-wide
reconciliation found 31 more, and they were two shared widgets copied into 31 apps -
`common.dart`'s `SectionHeader` and `track_header.dart`'s `TrackHeader`. The last 23
were the `PageHeader` copies in `lib/ui/widgets.dart`: seven distinct surroundings,
one identical target line, so one fix was right in all of them. Every fix is a
`FittedBox(fit: BoxFit.scaleDown)` around the title only - the row, the Expanded and
the trailing action are untouched, so an action is still its own hit target.

**The caveat both carry:** thirteen private repos (dogvaccineschedule, appliancecourse,
dieselcourse, linemancourse, locksmithcourse, maintechprep, mloprep,
motorcyclepermit, polisakademisi, qiyada, solarprep, tahsili, thanaweyaprep) cannot
start their Check jobs yet - the account runner block - so their first post-block run
is the first real test of either gate in those repos. `ykstytdeneme` has no
shared-check caller at all and is measured only by this lane's clone, never by CI.
