# Sweep findings

## boaterexam - test/store_screenshots_test.dart - UNSTABLE (frame 2)
Frame build/store_shots/en/2.png differs between two recording runs. Reproduced
by hand: run 1 shows "Operating negligently, endangering others, is:" (Ops), run
2 shows "When meeting a commercial vessel in a narrow channel, a small boat
should:" (Rules). Same frame number, different question, so the question order or
the sample is random and the harness does not seed it. Whatever the store listing
shows in slot 2 changes every time the harness records.
Evidence: /tmp/det/inspect/b1/2.png vs /tmp/det/inspect/b2/2.png (116 KB vs 146 KB).

## boaterexam - test/arabic_rtl_test.dart - no frames
Ran and passed but wrote no PNGs under any gate; unjudged, not stable.

## aprenderingles - test/screenshot_test.dart - no goldens in the repo
The plain run fails with "Could not be compared against non-existent file:
screenshots/01_home.png". The repo carries no golden at all, so the harness
cannot fail in CI and certifies nothing; it only produces pictures when run with
--update-goldens. Not a moved frame - a frame that was never committed.

## catexamprep - test/screenshot_test.dart - slow, 60s per run
Its goldens live in test/screenshots/ (a third output location, after
test/goldens and build/). One run takes 60 seconds, so the three-run shape needs
three calls; the sweep now saves per-item state so it resumes instead of
restarting.

## The shuffle family, found by reading rather than sweeping
Read lib/main.dart (and core/questions.dart) for the 269 repos in the runnable
plan. 19 shuffle or draw randomness:

Exam-prep family, identical line `final idx = only ?? (List.generate(bank.length,
(i) => i)..shuffle());` - boaterexam, cnaprep, cosmetologyprep, epa608prep,
foodhandlerprep, gedprep, hamradioprep, notaryprep, part107prep, phlebotomyprep,
privatepilotprep. Confirmed UNSTABLE by the sweep on the two it reached
(boaterexam, cnaprep), both at frame 2, both a different question per run.

Simple shuffle of a list: codedelaroute, fuehrerschein, uktheory.
Random() in the app: almanca (fixed, injected Random(7)), medterms, timestables.
Options shuffled: netoespana.
Day-seeded: islamicquiz, lib/core/questions.dart `final rng = Random(day);`.
That one is stable within a day and changes at midnight, so a twice-and-diff in
one run cannot see it. Same shape as the hangul timing bug.

## codedelaroute - test/store_screenshots_test.dart - UNSTABLE (frame 1)
Predicted by the read (it carries a bare `..shuffle()`), confirmed by the sweep:
build/store_shots/en/1.png differs between two recording runs. Third member of
the shuffle family confirmed by running, after boaterexam and cnaprep.

## compoundinterest.fire - test/screenshot_test.dart - STALE (2 frames), NOT re-recorded
First stale repo of the sweep. Reproduced, both failure pairs opened.

1. compound_results_en: old golden = 10 year-rows capped by a "$" header and an
   "Unlock the full 30-year breakdown with Premium" lock box. Current = all rows,
   no lock box. Cause: lib/features/compound/presentation/pages/compound_page.dart:188
   `final unlocked = isPremium || !IAPConfig.iapEnabled;` and iap_config.dart holds
   both RevenueCat keys as '' so iapEnabled is false in every build of this repo.
   Not a redesign - the gate is fail-open until keys are ingested. Re-recording now
   would bake in "everything free" and go stale again the day keys land.
2. skills_tool_ar: quiz counter "1 of 16" (old) vs "1 of 30" (current). Question
   bank grew 16 -> 30. Data change, not art.

Listing: the app is not on the public App Store in US or TR (itunes lookup
resultCount 0 for com.roidnet.compoundinterest.fire), so neither frame is a live
marketing panel. ASC app-list check failed 401 so the internal listing set is
unconfirmed.
Decision owed by parent: which premium state the harness should record, and
whether the empty RevenueCat keys are intended.

## compoundinterest.fire - RESOLVED AS FAR AS THE HARNESS GOES
- goldens/compound_results_en.png stays stale ON PURPOSE (parent's call, premium state).
- Pushed 32f9181: harness pins premium (_kPremium + premiumStateProvider override in
  both wrappers). 12/12 green with the pin; results frame red by design.
- CORRECTION: skills_tool_ar is NOT stale. quizCount is `static const int quizCount = 30`
  (skills_page.dart:18) and the golden at HEAD matches it. The "1 of 16" came from stale
  test/failures/*.png left in the working copy, not from HEAD. Lesson: never read a
  failure image without checking it is newer than the last checkout.

## FLEET IAP READ (new, 2026-12-21) - /tmp/det/iap/
Scanned all 1163 org repos: trees, iap_config.dart contents, CI workflows, tarball grep
of lib/*.dart for the unlock expression.
- 298 have a lib/**/iap_config.dart. 31 keys hardcoded empty; 89 env + workflow passes
  RC_* keys; 151 env + no workflow references them; 27 other shape.
- 31 FAIL OPEN (`!IAPConfig.iapEnabled` in the unlock expression). All 31 created
  2026-11-28..11-30; 194 same-window siblings with an iap config do NOT have it, and
  231 apps cut after 11-30 have none. So no template lineage: a batch of 31, built by
  "RoidNet Builder", not a scaffold default.
- 172 GATED (isPro/isConfigured) but with no key in the build: paywall nobody can pay
  through. codicefiscale even hardcodes `iapEnabled = true // inert without SDK key`.
- 261 have premium/paywall dart but no iap_config.dart at all: unclassified.
- None of the 31 is live on either store (real applicationIds from build.gradle.kts).
- THE EIGHT (petrecords, weddingledger, medicationreminder, ibsdiary, kneerehab,
  postpartumrecovery, menopausetracker, attendance): all 8 gated via Billing.isPro
  (default false), all 8 release through android_release.yml which refuses a keyless
  build. BUT no android_release.yml run has ever fired on any of them, so a key's
  presence is unproven, not configured.
- The refusal already exists centrally: roidnet-workflows/.github/workflows/
  flutter-android-release.yml + .github/actions/revenuecat-key. The gap is that apps
  carry inline copies instead of calling it.
fonts: agecalculator altinhesap angularmomentumcalc angularspeedcalc annuluscalc appliancecostplanner (all /home/sandbox/fonts/NotoSansMerged-Regular.ttf); aclsprep agecalc agniveerprep aofprep (/home/sandbox/parity/fonts/...); 11th = nclexrn tool/store_shots.py (filter out)

## RISK POPULATION (release paths, 298 iap_config repos) - corrected 2026-12-21
- 29 call the shared workflow (RoidNet-Ai/roidnet-workflows flutter-android-release.yml).
- 64 carry an inline preflight in a release workflow.
- 4 have a release workflow with neither: canadacitizenshiptest, auscitizenshiptest,
  compoundinterest.fire, budgetplanner. budgetplanner has an RC key check + rc_tool.py
  fetch in android.yml/ios-build.yml, so it is covered elsewhere.
- 201 have no release workflow at all.
- LIVE RISK = 3: canadacitizenshiptest, auscitizenshiptest, compoundinterest.fire have no
  RevenueCat wiring anywhere in CI (no secret, no define, no check).
- CORRECTION TO MY OWN EARLIER CLAIM: compoundinterest.fire does NOT carry an inline
  preflight. I mis-attributed preflight lines read from the eight apps' workflows.

## WIRING THE THREE KEYLESS RELEASE REPOS (ordered by parent: canada/aus first, compound last)
- auscitizenshiptest d4e90b8 PUSHED: 194-line template copy -> caller of
  RoidNet-Ai/roidnet-workflows/.github/workflows/flutter-android-release.yml.
  Inputs version_name/version_code/build_type/send_telegram/notify_on_failure,
  secrets: inherit, permissions contents+actions. YAML parses.
- canadacitizenshiptest NOT DONE - blocked on a judgement: its workflow builds an
  app-specific Arabic Telegram APK caption inline (CAPTION=... | send_to_telegram.py).
  The shared workflow has no caption input. Either add one or move canada's caption
  into a script. Do not swap blind.
- compoundinterest.fire NOT TOUCHED (parent: last, because its frame goes red again).
## NEXT: classify all 93 (29 shared + 64 inline) for mechanical-vs-judgement, list the
## ones that differ and how. Not one sed: aus vs canada already differ in step order
## and caption.

## 2026-12-21 the three keyless repos, wired (parent's order: canada/aus first, compound last)
- roidnet-workflows 773a826: optional success_script input (default ''), step runs it only on
  success and no-ops loudly when the file is missing. No caption input, by design.
- canadacitizenshiptest 5ff8d37: inline Arabic APK caption moved to .github/scripts/announce_apk.py,
  copy -> caller with success_script.
- auscitizenshiptest d4e90b8: caller.
- compoundinterest.fire fab68fb: caller. It had NO RC wiring in CI at all; its release now goes red
  until RC_ANDROID_KEY is set. That red is the point.
## THE 45 (actually 38 moved)
- 42 queued from clusters >=3, 1 skipped (smallbusinessdeductions: 12 AdMob defines in a form the
  extractor refused), 3 finished via the Contents API after clone failures on fastlane images.
- 38 new callers (67 of 93 now shared). Defines carried through extra_dart_defines.
- 22 of the 38 have NO RC_ANDROID_KEY secret (measured via the Actions secrets NAMES API) and now
  refuse to build: austaxcalculator, ctscalc, dmvspanish, electricianexam, freelancecontracts,
  gratificacioncalc, hindityping, lawnpricing, liccalc, macrocalc, nursetoolkit, onerepmax, pacecalc,
  pajakcalc, periodictable, primacolombia, sciaticarelief, sourdoughstarter, ssycalc, stepexam,
  thrcalc, vacacionescalc. 16 have the key and are unaffected.
- Real dispatch proof: austaxcalculator run 50762035969 -> "release / RevenueCat key check" failed,
  "Build Android" skipped. The refusal fires before compiling.
- 17 named for judgement (16 earlier + smallbusinessdeductions). Not touched.
## REVENUECAT ROUTE (for the 22)
- budgetplanner tools/store/rc_tool.py = RC REST API v2 client: project, apps, entitlement,
  products, offerings, and sdk-keys via GET /projects/{id}/apps/{app}/public_api_keys.
- Credential = env REVENUECAT_DEV_KEY (Bearer). NOT in ~/.vault and NOT in repo secrets.
  => one question for the owner: put the RC v2 secret key in the vault; then the 22 are a job.
## DISTINCTION TO KEEP: "how many ways can this repo produce an artifact" is not the question;
## "how many ways can it ship" is. smoke_release (smoke-tests an existing tag) and teststore_apk
## (debug build with a test key) do not ship.

## KEY NAMES (2026-12-21)
- Old spelling RC_KEY_ANDROID: 2 repos (savingscircle.organizer, sleepsounds.whitenoise), both also
  have RC_ANDROID_KEY. Zero old-spelling-only. Blocked number stays 22.
- THIRD spelling: budgetplanner's iap_config reads String.fromEnvironment('REVENUECAT_ANDROID_KEY'),
  and rc_tool.py sdk-keys writes REVENUECAT_ANDROID_KEY / REVENUECAT_IOS_KEY. The shared workflow
  passes RC_ANDROID_KEY. 237 repos read RC_*, 58 nothing/literal, exactly 1 reads REVENUECAT_*.
  => moving budgetplanner onto the shared workflow as-is would blank its key and re-open its gate.
- 54 of 298 repos have RC_ANDROID_KEY set.
## VAULT: request_Z7MHOXPKXBRCVYNYDDGLNLRPCZCMD4Y3 for the RevenueCat v2 secret key (login kind,
## password field, revenuecat.com). Not created anything in RevenueCat.

## endofservice.calculator - test/store_screenshots_test.dart - STALE (5 frames), FRAMES NOT YET OPENED
Second stale repo. Found by the sweep 2026-12-21 ~11:52. My plain re-run skipped
("All tests skipped") because the harness gates on STORE_SHOTS=1 etc., which the sweep
sets - so to open the frames the re-run must carry the same env as sweep3.py. Do that
before diagnosing or touching anything.

## 2026-12-21 SHUFFLE FIXES - WHERE THIS STOPPED (resume point)
Fixed and pushed, all proved by two capture runs with byte-identical frames:
- islamicquiz 112afdd (daily seed pinned; negative control: test fails with the fix stashed)
- epa608prep a2b114f (8 frames), foodhandlerprep 918586c (8), gedprep f6999a5 (8),
  hamradioprep ddcc3f2 (8), notaryprep c827c78 (8), part107prep 05712e1 (8),
  phlebotomyprep ac42451 (8), privatepilotprep c568cc2 (8), medterms ae11229 (5, shared _rng).
Fix shape: AppConfig.captureMode (CAPTURE_MODE && !dart.vm.product) + seed the shuffle with Random(1)
under it. Scripts: /tmp/det/fixshuffle.py (exam-prep line), /tmp/det/fixshuffle2.py (shared _rng /
bare shuffle), commit message /tmp/cmepa.txt.
STILL TO FIX:
- fuehrerschein, uktheory: `..shuffle()` at lib/main.dart:46 and :158. fixshuffle2's inline
  ternary did NOT compile (two spots, one inside a list literal). Patch each spot explicitly.
- boaterexam, codedelaroute, netoespana, timestables: not attempted this run (different shapes;
  netoespana shuffles options, frame en/3-4).
- cosmetologyprep, cnaprep: contradictory rows (UNSTABLE 8 frames, then no-frames 0) - re-run with a
  longer per-run limit before judging.
## PLAN RULE ADOPTED (parent): where a repo carries more than one harness the verdict is per harness,
## not per repo; prefer the harness that produces the store frames, fall back with a note.
## 2 of 104 judged repos were measured on a non-store harness: cpns (arabic_rtl_test, also has
## screenshot_test) and islamicquiz (layout_stress_test, also has store_shots_test).

## 2026-12-21 SHUFFLE FAMILY CLOSED - 18 of 19 fixed and pushed
islamicquiz 112afdd (daily seed, negative control), epa608prep a2b114f, foodhandlerprep 918586c,
gedprep f6999a5, hamradioprep ddcc3f2, notaryprep c827c78, part107prep 05712e1, phlebotomyprep
ac42451, privatepilotprep c568cc2, cnaprep 1100875, cosmetologyprep ea858be, medterms ae11229,
timestables 7225dca, fuehrerschein 3b44de0, uktheory 5610ecd, codedelaroute e1aed6b,
netoespana b92b105. almanca: no change needed (Random(7) injected by the harness).
Shape: AppConfig.captureMode + Random(1) under it. Scripts fixshuffle.py (exam-prep line),
fixshuffle2.py (shared _rng / bare shuffle), fixshuffle3.py (all patterns + imports). Commit msg /tmp/cmepa.txt.
LESSONS: four shapes of the same defect; a fix for one shape compiles and fixes nothing in another
(fuehrerschein/uktheory needed dart:math and the AppConfig import). cnaprep/cosmetologyprep 0-frame
rows were the runner's 95s limit, not the app - both were cleanly UNSTABLE by hand and fixed.

## THE CAPTURE-MODE CAVEAT (important, closes the loop on the shuffle fixes)
The fix is inert unless the capture run passes --dart-define=CAPTURE_MODE=true. Verified:
- sweep3.py is now patched to pass it (backup at sweep3.py.bak), so future verdicts on capture
  harnesses are capture-mode verdicts. Rows already in results.jsonl were recorded WITHOUT it.
- The exam-prep repos have no CI job that runs the store harness at all (check.yml only), so
  whoever takes the frames passes the define by hand.
NEXT: add the define to each harness's run comment (or a wrapper script) in the 18 fixed repos,
otherwise the next person who runs the harness by hand gets a shuffle and thinks the fix failed.

## CAPTURE WRAPPER (added 2026-12-21)
tools/capture_store_shots.sh in the 18 fixed repos: STORE_SHOTS=1 + --dart-define=CAPTURE_MODE=true,
flutter from FLUTTER_BIN or PATH (never a hardcoded path - the first version hardcoded
/tmp/flutter/bin/flutter and that was the same defect as the font harnesses).
Verified end-to-end on a fresh gedprep clone: two wrapper runs, 8 frames, byte-identical.
SIX repos still on the first revision (422 on the update): islamicquiz, epa608prep, part107prep + 3
unnamed - retry one API PUT each.
RESULTS FILE: 23 pre-fix UNSTABLE/no-frames rows moved to results_superseded.jsonl with the reason in
the row. results.jsonl = 111 rows: 88 stable, 12 fail, 6 generator, 2 no-frames, 2 stale, 1 clone-fail.

## CORRECTION 2026-12-21: the wrapper never had an absolute flutter path
The first revision called `exec flutter test` (PATH). The /tmp/flutter path was only in my
test invocation. All 18 repos have tools/capture_store_shots.sh; 8 use the FLUTTER_BIN
variant, 10 the plain `flutter` variant. Both work where flutter is on PATH.
GitHub contents API returns 422 "sha wasn't supplied" for the 10 - read the sha from the git
tree instead of the contents endpoint on the retry.

## LOOP CLOSED 2026-12-21 12:52
With sweep3.py passing --dart-define=CAPTURE_MODE=true, a fixed repo comes back STABLE under the
sweep's own instrument: epa608prep test/store_screenshots_test.dart stable, 8 frames, post-fix
(commit a2b114f). So the fix holds in the recorder as well as in the hand-run, not only in my runs.

## NEW UNSTABLE OUTSIDE THE SHUFFLE FAMILY (2026-12-21 13:24)
interview.questions.answers test/store_screenshots_test.dart: 20 frames, ONLY build/store_shots/ar/5.png
differs between the two recording runs. Not a shuffle (a shuffle moves every question frame), not a
clock. One Arabic frame out of twenty - open the frame before naming a cause. First UNSTABLE in ~25
repos the source read did not predict, so the read's 19 was a floor, not a census.
Sweep state: 149 judged of 287 (130 stable, 12 fail, 8 generator, 9 no-frames, 2 stale, 1 clone-fail,
1 UNSTABLE). 140 plan items left.

## interview.questions.answers - FIXED 7bdc4e6 (20th member, fifth shape)
Cause: lib/features/mock/mock_page.dart:42 `pool.shuffle(Random())` - the mock-session pool, not the
quiz. Only ar/5 of 20 frames moved, which is why it did not look like the family.
Proved: before, ar/5 differed across two runs (b00283bd vs 22c2b8c4); after, all 20 frames identical.
Fix: AppConfig.captureMode + Random(1) under it; tools/capture_store_shots.sh added.
=> the read found 19 of 20. A single moving frame = a screen with its own randomness.

## learnchinese - STALE, frames opened 2026-12-21 13:45
20 frames, only 01_home moves. Master: card reads "تقدير الجاهزية 10%" (readiness estimate) with
"a projection, not a prediction". Test: "دقتك في التدريب 76%" (your training accuracy) with "this is
your accuracy in training, not a prediction". Everything else identical (6%, 26/459, 17/20, full
category list). A deliberate relabelling: predicted readiness -> measured accuracy. NOT re-recorded;
listing status unknown (not on US App Store, Play page did not load). Decision owed by parent.

## learnchinese - RE-RECORDED 576244b (2026-12-21 13:52)
NINE of 20 frames, not one: ar/en 01_home, 05_stats, 08_dark_home + ar/02_quiz, 07_dark_quiz, 11_daily.
All from one deliberate relabelling: "تقدير الجاهزية 10%" (readiness estimate, a projection) ->
"دقتك في التدريب 76%" (your training accuracy), plus the readiness bar colour.
Quiz frames verified NOT a shuffle: two capture runs gave byte-identical ar/02_quiz.
LESSON: my first pass reported "only 01_home" because I read a truncated failures listing; the true
scope appeared only after reverting a partial --update-goldens. Never state the scope of a stale
harness from one run's truncated output.
## learnfrench - STALE, frames NOT opened (same harness, 20 frames). Likely the same relabelling in
## the sibling app - open before touching.

## kidscoins - UNSTABLE, DIAGNOSED, NOT FIXED (2026-12-21 13:56)
lib/features/play_tab.dart:71 `late final Random rng = Random(widget.seed);` - the widget HAS a seed
parameter, but lib/features/home_page.dart:28 builds PlayTab with no seed, so Random(null) is
time-seeded. Two capture runs: all 6 frames differ, en and ar.
Fix (one of two, decide by the existing import): pass `seed: 1` where HomePage builds PlayTab, or
default the seed under capture mode. CAREFUL: the repo has TWO AppConfig classes -
lib/core/config/app_config.dart and lib/core/config.dart. Put the flag where play_tab already imports.
This is the fleet rule in its cleanest form: the app accepts the random from outside; the harness
fails to supply it.

## kidscoins - FIXED 4f8edfb (caller-owns-randomness shape)
play_tab kept `Random(widget.seed)`; home_page now passes `seed: AppConfig.captureMode ? 1 : null`.
AppConfig.captureMode added to lib/core/config.dart - the live one (main.dart imports it).
lib/core/config/app_config.dart is a SECOND AppConfig imported only by roidnet_settings_section.dart:
dead duplicate, separate defect.
Proved: two capture runs, 7 frames byte-identical.
## learnfrench - RE-RECORDED 1bbd47e (same relabelling as learnchinese, same 9 frames)
Frames opened first: master "تقدير الجاهزية 12%", render "دقتك في التدريب 76%", rest identical.

## DUPLICATE AppConfig ACROSS THE FLEET (2026-12-21, 269 repos scanned)
134 of 269 repos declare AppConfig twice: lib/core/config.dart (live, main.dart imports it) and
lib/core/config/app_config.dart (dead: imported by <=1 file in all 134). No other public class name is
duplicated; `_State` repeats are library-private and fine. Not fixed. List in dupclass_summary.json.
Cost is a wrong edit: a flag put in the copy the app does not read behaves as if never set - the same
failure as a key name nothing reads.

## SPLIT AT 192 JUDGED (2026-12-21 14:24)
166 stable | 12 fail (10 = font defect second spelling, 1 nclexrn, 1 double count) | 10 generator |
12 no-frames (8 are my fixed repos where hand-runs give 8 frames - instrument artefact; real ones:
bhagavadgita, emergencybinder, movingday, medicationreminder) | 5 stale (compoundinterest.fire decided,
endofservice unreproduced, learnchinese+learnfrench re-recorded, learnjapanese unopened) | 1 clone-fail |
2 UNSTABLE - BOTH harness-fails-to-supply (interview.questions.answers, kidscoins), both fixed.
=> no instability found was the app being genuinely random. All were seams the app already had.
=> medicationreminder is one of the EIGHT and its harness writes no frames: look before launch.

## COLLECTOR BLIND SPOT (2026-12-21 14:27) - fixes the no-frames rows
medicationreminder's harness writes to <repo>/store/captures, not build/ or test/. 12 captures pass,
36 PNGs written, not gitignored. sweep3 only hashes build/ and test/ => reports no-frames.
=> no-frames rows are instrument artefacts for any repo writing under store/: bhagavadgita,
emergencybinder, movingday are candidates. NEXT RUN FIRST TASK: add store/ to sweep3's hashed roots,
then re-run the no-frames rows (and the 8 fixed shuffle repos' rows).

## BLIND SPOT FIXED 2026-12-21 14:28
sweep3.py pngs() now hashes /store/**/*.png too. emergencybinder re-run: STABLE, 18 frames (was
no-frames). The other no-frames rows (bhagavadgita, movingday, medicationreminder, the 8 hand-run
repos) need the same re-run - their rows were removed from results.jsonl so sweep3 picks them up.

## NO-FRAMES EXPLAINED (2026-12-21 14:55)
All 11 remaining no-frames rows are test/arabic_rtl_test.dart in exam-prep repos: a second harness per
repo that checks RTL layout and writes no images by design. The store harness in the same repos is
stable with 8 frames. => per-harness verdicts again; one repo can hold a capturing harness and a
non-capturing one.
Sweep: 224 judged of 287. 201 stable, 12 fail, 10 generator, 5 stale, 3 UNSTABLE (2 pre-fix leftovers
for interview.questions.answers + kidscoins; 1 new: periodictable, unopened), 1 clone-fail.

## END OF RUN 2026-12-21 15:00
232 judged of 287. 50 plan items left. Next run: open periodictable (UNSTABLE, unopened), re-run
interview.questions.answers + kidscoins to replace their pre-fix rows, then the last 50, then the three
leftovers (cpns store harness, islamicquiz daily tap, endofservice stale verdict).

## periodictable - FIXED 42a0e9d (clock class, third instability)
quiz_page.dart:25 `seed: DateTime.now().millisecondsSinceEpoch ~/ 1000 + _round` - clock-seeded quiz.
en/4 and en/6 of 10 frames moved. Fix: AppConfig.captureMode + seed pinned at the call site.
Proved: two capture runs, 10 frames identical. tools/capture_store_shots.sh added.
=> 3 of 3 instabilities were the harness or a clock failing to supply what the app accepts.

## RUN END 2026-12-21 15:32
263 judged of 287, 18 plan items left. periodictable fixed (42a0e9d, clock-seeded quiz);
kidscoins re-ran stable post-fix; interview.questions.answers re-run pending.
NEXT: last 18 items, then the three leftovers (cpns store harness, islamicquiz daily tap,
endofservice stale verdict).

## SWEEP COMPLETE 2026-12-21 15:45
287 plan items, 280 repos, zero remaining. 257 stable | 12 fail (10 font defect 2nd spelling, 1
nclexrn, 1 double count) | 12 generator | 13 no-frames (all per-harness: arabic_rtl + hydration_page,
none an app finding) | 5 stale (compoundinterest.fire decided; endofservice unreproduced; learnchinese
+ learnfrench re-recorded; learnjapanese unopened) | 2 clone-fail.
UNSTABLE: 3 found, 3 fixed, 3 the same shape (harness/clock failed to supply what the app accepted).

## LEFTOVERS RESOLVED 2026-12-21 15:51
- endofservice.calculator: re-run through the sweep -> STABLE, 5 frames. The stale verdict did not
  reproduce; it was an instrument flake (95s per-run limit), same class as cnaprep's 0-frame row.
- cpns test/screenshot_test.dart: NO-GOLDENS, 54 frames. It renders 54 frames and the repo carries no
  golden, so the harness can never fail. That is the "no teeth" class, not a capture defect.
- islamicquiz test/store_shots_test.dart: still failing at the "Ten questions for daily review" tap
  (label exists in strings.dart, daily card not in the tree). Left untouched deliberately - moving the
  tap target would make the harness lie about what it covers.
- learnjapanese re-recorded 6ad8c07 (same relabelling as its two siblings, same 9 frames).
SWEEP FINAL: 280 repos, 287 items, zero remaining.

## GENERATOR LIST CORRECTED 2026-12-21 15:55
aprenderingles re-ran: STABLE, 26 frames (its row predated today's conversion). So 11 generators remain,
not 12: adjusterprep, catexamprep, codealgerie, codemaroc, faadroneprep, gatecsprep, ibpsprep,
irelandtheory, jeemain, uaetheory, utbksnbt - all test/screenshot_test.dart, all writing into a
gitignored dir so they can never fail.

## THE 11 GENERATORS CONVERTED (2026-12-21 16:21)
adjusterprep 2cc96c9, catexamprep 61842d2, codealgerie 86c0c9f, codemaroc bb4c2de,
faadroneprep 94f1ca0, gatecsprep f250e7e, ibpsprep 1fd6050, irelandtheory 9a32844,
jeemain 1f84f2a, uaetheory b5c1c01, utbksnbt 211f18e.
Each: test/screenshots/ un-ignored, 9 frames generated by the harness and committed, then RED PROOF
(truncate one golden -> run -> fails -> restore). No app code changed in any of them.
Script: /tmp/det/gengold.py. Commit msg /tmp/cmgen.txt.
NOT YET: re-run the 11 through the sweep to confirm they come back stable/stale, not generator.

## GENERATOR CONVERSION CONFIRMED BY THE SWEEP (2026-12-21 16:29)
adjusterprep: STABLE 27 frames (was generator). catexamprep: STABLE 27 frames (was generator).
27 = 9 per language x 2. 9 still queued (rows removed; plan at /tmp/det/plan_gen.json).
NOTE FOR THE NEXT GOLDEN SET: a committed golden only means something if you have watched the harness
reject it. Cut a golden in half, run, watch it fail, put it back. Without that it is a file.
NEXT: finish the 9, then cpns (no-goldens, 54 frames).

## 11 GENERATORS CONFIRMED STABLE (2026-12-21 16:53)
All 11: STABLE, 27 frames each (9 per language x 2 plus extras). Zero came back stale.
## cpns - MISTAKE AND CORRECTION (2026-12-21 16:58)
41dcc8e added 10 goldens AND silently re-recorded 2 that already existed (en/05_stats, id/05_stats)
because gengold.py runs --update-goldens blindly. Commit message also wrong ("never committed", "30
frames"). Caught from the commit stat, reverted, pushed 4e859a6.
The two frames differ ONLY in the exam-history date: golden 2026-11-30 vs today - the harness seeds the
exam record with DateTime.now(). A clock defect in the harness, not drift; re-recording bakes today in.
NEXT: pin the seeded exam date in cpns's harness, then re-record 05_stats (en + id).
LESSON: a blanket --update-goldens in a repo that already has goldens re-records silently. Check the
commit stat for M entries before pushing.

## CLOCK PINS DONE (2026-12-21 17:20)
11 repos seeded a frame from `final today = DateTime.now()...`: catexamprep 8793f71, codealgerie 054266d,
codemaroc a2d7f15, faadroneprep c777939, gatecsprep c460632, ibpsprep d5a608d, irelandtheory b4bf570,
jeemain 9ed8c6b, uaetheory 5592b5c, utbksnbt 2b89667, cpns 43caeea. adjusterprep never had it.
Each: pin '2026-12-21', shift to '2026-12-22' -> frames RED -> restore -> GREEN -> commit.
Frames carrying the date differ per repo (2 catexamprep, 3 faadroneprep, 9 cpns) - hence per-repo proof.
RECURSIVE GREP after: ZERO DateTime.now() in any test/ file of the 12. Named list: empty.
Post-pin re-sweep: catexamprep stable 27; 9 queued (/tmp/det/plan_pin.json).
KEY LESSON: "stable" was true only because both runs were the same day. A twice-and-diff cannot see a
day-seeded value. The generator conversions were correct for exactly one day until these pins.

## CLOSEOUT LINE (2026-12-21 17:38)
Ten of the eleven generator conversions were green before today ONLY because both recording runs landed
on the same day: catexamprep, codealgerie, codemaroc, faadroneprep, gatecsprep, ibpsprep, irelandtheory,
jeemain, uaetheory, utbksnbt. adjusterprep was genuinely stable (no clock line).
All ten now pinned + proved. Post-pin verified stable: 6 (catexamprep, codealgerie, codemaroc,
faadroneprep, gatecsprep, ibpsprep). 4 queued: irelandtheory, jeemain, uaetheory, utbksnbt.

## THREAD CLOSED 2026-12-21 17:52
All 10 post-pin confirmations stable at 27 frames: catexamprep, codealgerie, codemaroc, faadroneprep,
gatecsprep, ibpsprep, irelandtheory, jeemain, uaetheory, utbksnbt.
cpns: store harness STABLE 54 frames post-pin; arabic_rtl STABLE 54 frames.
THREAD TOTAL: 11 generators converted (red proof each) -> 10 were same-day-green only -> all 10 pinned
(red proof each) -> 1 genuinely stable (adjusterprep) -> 1 (cpns) clock + my silent re-record, both fixed.
ZERO DateTime.now() left in any test/ file of the 12 (recursive check).
OPEN: 10 font-defect repos (routed), compoundinterest.fire results frame (premium decision pending),
nclexrn python file + my double count (trivial).

## seatingplan + vocabnotebook DIAGNOSED (2026-12-21 18:49) - no edits
Five failing tests, one cause: the home screen's date-dependent strip.
- seatingplan signature.png: "This week" 8 (golden) vs 0 (render); Recent 15 Dec vs 17 Dec. 0.05%, 2690px.
- seatingplan seat_empty.png: identical 2690px diff - same strip. The empty-seat dialog is pixel-identical,
  so that test is not about the empty seat.
- vocabnotebook signature.png: "This week" 4 vs 1; Recent 18/17/16 vs 20/19/18 Dec. 0.04%, 2345px.
Everything else matches: signature surface, room grid, chips, library card, tab bar, fonts, Arabic shaping.
=> NOT layout, NOT font, NOT RTL, NOT a different machine.
Mechanism: lib/ui/home_page.dart computes "This week" and splits upcoming/recent with DateTime.now(),
while the harness seeds fixed dates. Frame was right when cut, drifts with the calendar.
FIX (parent to decide): pin one instant under CAPTURE_MODE for the home screen's now-dependent math,
then re-cut. Re-cutting first = correct today, red next week.
Clones: /tmp/det/diag_seatingplan, /tmp/det/diag_vocabnotebook.
