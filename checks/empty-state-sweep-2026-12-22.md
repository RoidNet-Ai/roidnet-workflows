# The empty-state gate: what it found, 22 December 2026

The gate is `.github/scripts/empty_state.py`, wired into `flutter-check.yml` and
named in `gate_wiring.py`. Audit by default; `EMPTY_STATE=block` flips it, and it
is flipped per repo for the eleven health apps that carry the variable today.

The sweep is `checks/fleet/fleet_empty.py`. It fetches each repo as a tarball,
analyses it in a throwaway directory, appends one row per repo to
`/workspace/empty_audit.jsonl` and resumes from it, so a pass over 1,163 repos
does not have to fit one command window.

## The defect it was built for

menopausetracker's committed frame `store/captures/en_foods.png` read
**"0 foods: six FODMAP groups and the low-FODMAP list"** over an empty list, with
a search box and filter chips inviting a search for nothing. It was not a route a
person had: home guards the tile with `if (spec.foods.isNotEmpty)` and the app
ships no foods, so the frame was drawn by `test/store_shots_test.dart` pumping
`FoodsPage` directly. Another agent deleted the four foods frames at 16:18Z on
22 December, before the sweep ran.

**Proof the gate is not merely quiet.** Run against the tree as it stood before
that commit (a clone taken at 19:09 local), it fails:

    ::error file=store frame foods::FoodsPage draws spec.foods with nothing in
    it (empty-set-in-store-frame): "0 foods: six FODMAP groups and the
    low-FODMAP list"

**Proof the asset half is not vacuous.** cdlprep ships its bank as
`assets/questions/*.json` (382 + 49 + 166 + 196 + 504 + 106 + 32 + 46 questions).
Emptying every list in those files and running the gate names five pages, two of
them store frames:

    ::warning file=lib/features/home/home_page.dart::HomePage draws questions
    with nothing in it (empty-set-count): "0"
    ::warning file=store frame 04_exam::ExamPage draws questions with nothing in it
    ::warning file=store frame 05_stats::StatsPage draws questions with nothing
    in it (empty-set-count): "/0"

Audit exits 0 on that tree, block exits 1.

## The fleet, two passes

| verdict | const spec only | with the asset resolver |
|---|---|---|
| clean | 11 | 303 |
| failed | 0 | 0 |
| unresolved (draws a set it cannot read) | 532 | 240 |
| no-list-page (draws no list, chart or count) | 436 | 436 |
| no-home (no home the static reader can find) | 169 | 169 |
| not a Dart app | 15 | 15 |
| errors / timeouts | 0 | 0 |
| total | 1,163 | 1,163 |

Resolving the asset bank moved **292 apps from unresolved to clean and none to
failed**: it widened what the gate can judge without producing a single red, and
the cdlprep proof above shows the resolution is real rather than vacuous.

What the remaining 240 are: apps whose set is neither a const spec nor an asset
list - a local database (`invoice`'s `app.documents`), a runtime store, or content
written in Dart (`arabicbabynames`, `dogvaccineschedule`, `morsecode.trainer`).
The 169 no-home apps have a home behind a conditional getter (`home:
store.onboarded`) or a router config the reader cannot follow.

## What a green run does not mean

- It reads source, not pixels. A committed frame drawn from a page the source no
  longer has is invisible to it.
- It walks only apps whose home it can find: 994 of 1,163.
- Of those it judges only sets the app declares in its spec or ships in
  `assets/`. Everything else is named in a row, never counted as clean.

## The local-database lineage, 22 December

A set read from the app's own store (`app.documents`, `state.entries`) is empty
the first time the app is opened. That is not the foods defect - it is the state
every new user is in - so the gate judges it by the page's empty state, not by
whether it has rows, and it fails only when the page is a list with nothing in it
and no empty branch at all.

Over the 240 apps whose sets were neither a const spec nor an asset list:

| verdict | count |
|---|---|
| clean (now judged) | 26 |
| failed | 0 |
| unresolved | 198 |
| fetch timeout | 1 (ehliyetsinav) |

Two shapes came up that the source cannot settle, and both are named as
audit-only rather than guessed:

- **one message for two cases.** invoice's clients page uses `noResults` for both
  "you searched and nothing matched" and "you have no clients yet". A gate that
  reads that as a search result reds a correct page; a gate that reads it as a
  first-run state passes a search box over nothing. It is a note.
- **an editor.** A document or client editor draws a set that starts empty by
  design (line items, contacts). Nothing in the source says whether a text field
  is a search or a form. It is a note.

The first version of the rule flagged eleven health apps on `ClinicSheetPage`,
which prints "Entries: 0" on the sheet you hand a doctor. That is the truth about
a new install, not a page selling nothing, and the rule now needs a list widget
or a search over the set before it says anything.

## The 169 that were never looked at, 22 December

Two shapes, two readers, and the honest remainder.

| | before | after |
|---|---|---|
| walked | 0 | 95 |
| judged (a set resolved) | 0 | 24 |
| failed | 0 | 0 |
| still not walked | 169 | 74 |

What the reader now follows: a router built in any file (not only `main.dart`),
with or without an explicit `initialLocation`; a builder that says `const`; a
home that is a conditional getter (`home: store.onboarded ? HomeScreen(...) :
OnboardingScreen(...)`), where every page the branch can build is a seed,
because a person lands on one of them; and a home class that is not named
`*Page` (`home: const Home()`).

What it still cannot follow, and does not guess at: route paths held in
constants (`GoRoute(path: AppRoutes.home, ...)` - satprep and the exam-prep
family), and a home expression spread across lines in a way the reader cannot
pair with its widget. Those 74 stay named in every sweep.

## The weekly sweep

`empty-state-weekly.yml` runs `checks/fleet/fleet_empty.py` every Monday 04:10
UTC and then `checks/fleet/empty_state_diff.py`, which prints what moved against
`checks/fleet/empty-state-snapshot.json` and fails the job when the fleet got
worse: a new failure, or a repo that was walked last week and is not walked this
week. The snapshot is committed by the job itself, so the comparison has a
baseline even in a week nobody touched these apps.

The number to watch is **no-home**. The part of the gate that finds a home screen
is a set of shapes taken from real trees; an app that changes its home shape
drops out of the walk, and the only symptom is that count going up.

## What the last full sweep says, and the two names it turned up

1,163 repos, final code: 347 clean, 0 failed, 263 unresolved, 464 no-list-page,
74 no-home, 15 not a Dart app.

The 11 failures are two shapes, and neither is the foods defect:

- **ten utility apps** (gradebook, studyplanner, attendance, lessonplanner,
  readinglog, vocabnotebook, rubricmaker, flashcardmaker, seatingplan, engine)
  fail on `c.spec.extraStores` on their Seating and Rubric pages. That is the
  registry of the app's own tool stores, not a data set a person reads, and the
  seating text ("0 of them taken") is a computed input, not an empty list. A
  false positive from the asset-name resolver.
- **bhagavadgita** fails on `ChapterPage` drawing `c.verses` while its
  `assets/data/gita.json` holds 18 chapters and 701 verses, none of them empty.
  The name `verses` matched a list somewhere else in its assets.

Both are fixed in the gate rather than excepted, and block is back on all eleven:
`extraStores` is a registry the resolver now knows is not a data set, and a page's
set is bound to a list the app declares in its spec or ships at the top level of
an asset file - not to any list in assets that happens to share its name. The
same correction also took `c.` out of the runtime roots, because a content
controller's list (`c.verses`, 18 chapters and 701 verses in gita.json) is
shipped, not typed, so it is not empty on first run.
The lesson is the one the whole job keeps repeating: a name match is a guess
until a person has looked at the page.
