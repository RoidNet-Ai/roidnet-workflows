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
