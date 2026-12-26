# The other two halves of the silent-success class

Written 2026-12-26. `docs/a-step-that-cannot-fail.md` covers the pipe. This is the
sweep for the other two shapes: `|| true` on a command whose failure matters, and
a step that writes something and never reads it back.

Same method, same reason: narrow, and write the number down at each step so
somebody else can check it. A sweep that reports only its conclusion cannot be
audited.

## Sweep 1: `|| true`

1. **Total.** 3132 occurrences in 1070 files across 414 repos (902 in workflows,
   2230 in scripts). Scope: every readable repo in the org, 4574 files fetched
   (2815 workflows, 1332 shell scripts, 485 `.github/scripts`).
2. **Capable of hiding a failure.** 2248. Removed 779: 332 are teardown or print
   (`shift`, `kill`, `pkill`, `rm`, `wait`, `echo`), 447 where the failure is the
   same state as the success (`yes | flutter doctor --android-licenses`,
   `sed -i '/org.gradle.java.home/d'`, `adb uninstall`, `simctl boot/shutdown`,
   `logcat -c`).
3. **The hit's status is what the step reports.** 107 are the last substantive
   statement of a workflow step. Of those, 82 are one multi-line font download and
   4 are read-only state printers.
4. **Anything depends on it.** 13 real defects, all fixed and pushed.

### The defects

- 11 iOS screenshot workflows wrote `AppleLanguages`/`AppleLocale` with `|| true`
  and never read the device language back, so a failed write captured the whole
  set in the device's default language under a directory named for the language
  that was asked for. Each now reads `defaults read -g AppleLanguages` after the
  restart and stops naming both languages. The writes stay soft (re-writing the
  same value can fail harmlessly); the read-back is the hard half.
- toddlerspeech: `flutter test --update-goldens test/capture_test.dart || true`. A
  recorder that died halfway left the committed goldens in place, the upload found
  them (they are always in the repo), and the store art was composed from the
  previous run's frames behind a green step.
- ielts: `rc_align.py` and `play_products.py` both return 1 on failure and both
  ran under `|| true`, so an apply that left RC and Play half-aligned reported
  success.
- 41 files whose capture helper was `shot() { adb exec-out screencap -p > f || true; echo "captured"; }`,
  the direct cousin of `record_insets`: it printed a frame it may not have written.
  Now it retries once and then stops the run naming the frame. 24 repos.

### Left alone, deliberately

`yes | flutter doctor --android-licenses` (132), `sed -i '/org.gradle.java.home/d'` (111),
`shift || true` (199), `simctl boot/shutdown/terminate`, `adb uninstall/logcat -c/force-stop`,
`kill/wait`, `send_to_telegram.py || true` (best-effort notification),
`flutter pub add dev:integration_test || true` (the next step fails loudly if it
did not land), `play_state.py`/`asc_inspect.py`/`admob_state.py` (read-only
printers whose name says so), and ekpssprep's two captures inside the branch that
is already reporting a failed integration test (a missing screenshot must not
replace the real error with a capture error).

## Sweep 2: write and never read back

Two layers, because the writes are in two places.

- **Device policy.** 44 blocks write one (28 scripts, 16 workflow steps), 100
  statements, and **0 read-backs** in this surface before today. Keys: animation
  scales 33, `anr_show_background` 12, `hide_error_dialogs` 11,
  `accessibility_enabled`/`pointer_location`/`show_touches` 12, `system_locales` 4,
  `font_scale` 2, `airplane_mode_on` 2, `defaults -g` 22 (11 of them the language
  pair fixed above).
  Caveat: `record_insets` and `hide_system_bars` are not in this surface (they live
  outside workflows, `*.sh` and `.github/scripts`), so "0 read-backs" is the shell
  surface only, not a claim that nothing was ever fixed.
- **Files written by a workflow.** 1366 write statements in 2812 workflow files;
  858 name the same path later in the same file; 734 are real file writes across 97
  distinct targets. The big ones are loud by construction (`android/key.properties`
  351, `play-sa.json` 59, `ExportOptions.plist` 48): if the write fails the build
  fails on the next line. The silent ones are appends to `$GITHUB_ENV` (124),
  where an empty value is indistinguishable from a missing one, and log files
  written by a pipeline, which is the pipefail class already closed.

## Two method failures found in the method itself

Both are the same defect the sweep was hunting, one level up.

1. **The band test read the marketing caption.** To judge whether a committed
   Arabic set was Arabic, the first version cropped the top 13% and OCR'd it. On
   composed store art that band is the caption, and the caption is Arabic in every
   set including the wrong ones, so three sets whose app UI was Turkish or English
   passed. Fixed by counting Latin words over the whole image (the wrong sets
   average 29 to 49 per frame, the right ones 2 to 13) and opening frames by eye.
2. **The patcher reported on itself.** The script that was supposed to rewrite 39
   capture helpers built the new text and never wrote it, then reported "39 patched"
   and the validation passed because 39 unchanged files validate trivially. Found by
   grepping the file for the new line instead of trusting the count.

## What this class looks like in the art pipeline

The capture workflow writes raw frames to `/tmp/shots`, named by screen id
(`main`, `tab1`..`tab4`, `scroll`) with a manifest, and uploads them as an artifact
with three-day retention. The committed `store/frames/apple/*` are composed by a
separate local step (`tool/make_store_images.py`) that reads `test/screenshots` by
semantic name (`01_home`, `02_quiz_answered`). Nothing in the repo bridges the two
names.

So the composed set cannot be regenerated by CI at all: it is art produced by a
local run that leaves no trace. That is the same shape as art that exists only as
pointers, and it is why "the repo holds the correct set" cannot be checked by
re-running the lane.

Two consequences seen the same day:

- series7series63's re-capture came back correct in Arabic and the verifier still
  reds, because it requires a `# kind: phone|pad` line in the manifest that the
  walker does not write. A verifier that reds a good capture is how a good capture
  gets ignored. The verifier's requirement is the right one (a set that does not
  name its device kind cannot be matched to a table row); the walker should write
  the line.
- dgsprep's `pro` frame comes from Settings, Go Pro, and the paywall renders from
  `Purchases.getOfferings()`. When the offerings do not load there is no plan list
  and no frame, so that capture is a live-service dependency and will fail on any
  runner where RevenueCat does not answer.

## Fix the source, not the copies

The art manifest check is one canonical file (`checks/art_manifest/art_manifest_test.dart`)
copied byte for byte into 58 app repos, each of which runs its own copy. A drift
check enforces that equality, so a copy that differs from the canonical is red by
definition, whatever the reason.

On 26 December a sweep landed the canonical into those 58 repos and did not check
that the file would survive each repo's own formatter. Five repos run a
`dart format` gate. All five went red on it:

    ehliyetsinav 51942974561   Formatted 75 files (1 changed)
    kpssales     51936984545   Formatted 78 files (1 changed)
    learnarabic  51936980443   Formatted 72 files (1 changed)
    nooraniqaida 51936696689   Formatted 79 files (1 changed)
    yds          51936855520   Formatted 83 files (4 changed)

The obvious fix is to format the 58 copies. That was done, and it was wrong: it
made every copy differ from the canonical, which the drift check then reported as
drift. The drift lane did the correct thing and re-landed the canonical bytes into
kpssales (9415c38) and learnarabic (a1b407b), which put the format red straight
back. Two gates, both right, fighting each other, because the defect was in the
file they both point at.

Formatted at the source instead - `c1a7da1`, the canonical, with Dart 3.14.3, the
SDK Flutter 3.50.3 ships - and re-landed from there to all 58. One file, one
commit, and every copy is now both formatter-clean and byte-identical.

The rule: when a file is copied into many repos and a gate enforces that the
copies stay identical, the copies are not the place to fix it. Fixing them makes
them wrong in a second way. Fix the canonical, then re-land from it.

The canonical itself moved three times in one afternoon (c014504 13:48, 9072b2b
15:36, c1a7da1 16:09) because three lanes were editing it with no owner. A file
with 58 dependents and no owner will keep doing this: every lane that needs a
change makes it there, and every lane that copies it inherits a different version.
It needs one owner and a stated process for a change to it, or the drift check is
just a very reliable way to publish the last lane's opinion.
