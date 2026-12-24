# The stats-frame harness: engine plus config

Six apps have a store listing whose stats frame claims a pass the app itself
would refuse, and none of them has any route from a corrected seed to a new PNG.
This is the shape that gives them one, written down so it does not have to be
re-derived.

## Why not build it against realestateprep

realestateprep already has a compositor and a frame tool. A harness proved there
proves nothing about the case it exists to serve, which is an app with only
`check.yml`. First proof is adjusterprep, then the other five adopt it by writing
a config.

## The shape

- **Engine**: one widget test that seeds prefs, pumps one screen at a fixed
  surface size, and writes a PNG. Not per app.
- **Config**: package name, surface size, the screens in order with the marker
  each must show, and the output names.
- **Output names are the store names.** In these apps the store frame *is* the
  committed PNG - `store/screenshots/{lang}/05_stats.png` - so a re-render lands
  straight on the live set rather than beside it.
- **The stats check reads the frame, not the seed.** Open it and state the
  number and the badge together, plus the app's pass mark and the seeded count,
  so a reader can check the arithmetic without opening the code. A frame showing
  18 of 25 with a fail badge is worse than the one it replaces.

## adjusterprep, the first config

- only `.github/workflows/check.yml`; no compositor, no screenshot test, so
  nothing renders today.
- frames: `store/screenshots/{en,ar}/01_home.png` .. `09_home_dark.png`, nine per
  language, 1170x2532.
- screen: `lib/features/stats/stats_page.dart`.
- seed: `ExamResult` in `lib/core/state/app_state.dart` -
  `{categoryId, correct, total, passed, secondsUsed, dateIso}` - stored as JSON.
  Seed `correct` at or above the app's own pass mark with `passed: true`.
- seam: `prefsProvider = Provider<SharedPreferences>`; override it with
  `SharedPreferences.setMockInitialValues`.
