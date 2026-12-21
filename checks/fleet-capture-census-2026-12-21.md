# Fleet capture census, 2026-12-21

The state of the 287-item store-frame sweep, written down so it does not die
with the agent that ran it. Everything here is a read of the repos as they
stood on 2026-12-21; nothing here needs a machine that has already run the
sweep.

## What the sweep found

280 repos, 287 harness items. Final tally:

- 271 stable: three runs of the same tree in capture mode produced the same
  frames, and the frame set was hashed from `store/**` as well as `test/`.
- 12 fail: 10 are the font defect in its second spelling (a harness that opens
  a font by absolute path), 1 is `nclexrn/tool/store_shots.py` (a python
  script, not a Dart test), 1 was my own double count.
- 13 harnesses produced no frames. These are per-harness non-capturing tests
  in `arabic_rtl` and `hydration_page`: they run, they pass, they never draw.
  A harness that draws nothing cannot be called stable, so they are counted
  apart from the 271 and not folded into them.
- 4 stale frame sets, 2 clone failures.

Raw rows: `census-2026-12-21/results.jsonl` (one row per repo: runs, frame
count, diff hashes, status). The plan the sweep executed is
`census-2026-12-21/plan_run.json`. The running notes, including every repo
fixed along the way and the commits, are
`census-2026-12-21/sweep-findings.md`.

## The main()-versus-harness read

The question was how many of the fleet capture through something other than a
Dart test harness, on both populations (the ones that can run, and the ones
blocked by the font defect).

Answer: two, both python entry points with a `main()`:

| repo | file | branch |
| --- | --- | --- |
| nclexrn | `tool/store_shots.py` | main |
| einbuergerungstest | `tool/compose_shots.py` | main |

Everything else captures through a Dart `testWidgets` harness. Nineteen other
files name a font path but are not entry points at all: `test/shot_lib.dart`
in awssaa, az900prep, btucalculatorac, cncguide, comptiaa and fourteen more.
They are helper libraries that the harness includes, so a font fix aimed at
them changes the helper and reaches every harness that includes it - which is
why the count of "files that open a font" is not the count of repos to fix.

Raw list: `census-2026-12-21/census_not_a_test.json` (21 rows).

## The population that cannot start

352 repos name a font path that does not exist on a stock runner, so their
capture cannot start there at all. 350 of them name
`test/store_screenshots_test.dart`; one names `test/shots_test.dart` and one
names `test/screenshot_test.dart`. The missing paths cluster as 592 under
`/home/sandbox/fonts`, 96 under `/home/sandbox/parity/fonts`, and 5 under
`/usr/share/fonts`. None of these 352 appears in the stable set, which is the
cross-check that the census and the sweep describe the same fleet.

Raw list: `census-2026-12-21/census_cannot_start.json` (352 rows, each with
the repo, file, branch and the paths it names).

## What is left

The fix for this population is a harness change (load the font the app ships,
or fail loudly instead of falling back to a silent default face), and it was
routed to whoever owns the font work. What is written down here is the
population, the entry points and the sizes; the repair itself is not started
in this repo.

## How to reproduce

The sweep script is not committed here because it runs against a local clone
of every repo and takes hours. The shape it used: clone, run the item's
harness three times with `--dart-define=CAPTURE_MODE=true`, hash the frames
under `store/**` and `test/`, and call a repo stable only when all three runs
agree. A harness that draws nothing is recorded as no-frames, never as stable.
