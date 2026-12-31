# Shared workflows

One place for the workflows the app repos call instead of copying.

## A release carries the store set its own build made

`flutter-android-release.yml` refuses to release an app whose store frames were
not produced by the commit being released.

The rule it enforces, and why: five store sets went out this week that were
true when they were taken - a 360-question bank against 720, a header at 264 px
against 1104, an exam result with no answers behind it. None of those sets was
wrong when it was shot. Each was a set nobody had rebuilt. A release is the one
moment where that becomes a lie on a store page, so it is the moment to refuse.

How it decides, in order, before the build starts:

1. If the repo has no `.github/workflows/screenshots.yml`, the app has no
   screenshot job and the release carries no set. The step says so and the
   release proceeds. Nothing breaks for an app that never had one.
2. If it has one, the release looks for the `store screenshots` run on the
   commit being released. A run still going is waited for, because a push and a
   release dispatched together race.
3. No run, or a run that did not succeed, fails the release with the commit sha
   in the message, before a 60-minute build rather than after it.
4. The artifact is downloaded to `store-shots/` and passed through
   `capture_check.py`, so a set that is not one run of the right size cannot be
   attached to a release either.
5. The frames are published with the AAB and the APK.

The check needs `actions: read`, which this workflow now declares beside
`contents: write`.

Repos that call this workflow get the rule when they call it. Repos that carry
an inline copy of the old release workflow - the exam-prep fleet among them -
keep their copy and are not affected by this change; moving them onto the
shared workflow is a separate job, and it should not be done in the same window
as a template change.

## A store frame that cannot repeat

A capture harness that draws anything from the wall clock produces a different
PNG every render, so the manifest gate fails for a reason nobody can name and
re-rendering only updates the number. Two ways to make a frame repeat: pin the
seed under the capture flag and prove it across three dates (islamicquiz), or
freeze the clock at one seam and derive the fixture from that instant
(mileagetracker). `docs/a-frame-that-cannot-repeat.md` has the rule, the two
counter-examples, and a thirty-second check for whether a frame is a frame.

## flutter-android-release.yml

Android release for a Flutter app. Call it from a repo:

```yaml
name: Android release
on:
  workflow_dispatch:
    inputs:
      version_name: {required: true, default: '1.0.0'}
      version_code: {required: true, default: '1'}
permissions:
  contents: write          # the called workflow asks for this; a caller
                           # that grants less fails at startup with no jobs
jobs:
  release:
    uses: RoidNet-Ai/roidnet-workflows/.github/workflows/flutter-android-release.yml@main
    with:
      version_name: ${{ inputs.version_name }}
      version_code: ${{ inputs.version_code }}
      build_type: both
      key_in_build: true
    secrets: inherit
```

It refuses to build an app that would ship without a RevenueCat key: the
preflight job fails when `RC_ANDROID_KEY` is empty and the caller did not set
`key_in_build: true`. When the secret is set it is passed as a dart-define;
when it is empty nothing is passed, so a key built into the app's source is
never blanked by an empty define.

`key_in_build: true` means the app carries its own public key in source, so no
secret is needed. Set it false (the default) for an app that reads the key only
from the build, and then the secret must exist.

Callers must grant `permissions: contents: write`, because the called workflow
publishes a GitHub release. A caller that grants less makes GitHub fail the run
at startup with no jobs, which is a confusing failure to debug.

## flutter-check.yml: the check that an app cannot delete

`flutter-check.yml` is the push check: analyze, the whole test suite, and the
store-compliance scan. Call it from the app's `.github/workflows/check.yml`:

```yaml
jobs:
  check:
    uses: RoidNet-Ai/roidnet-workflows/.github/workflows/flutter-check.yml@main
```

### The compliance scan runs here, not in the app

Until 20 December the scan was `test/compliance_test.dart` in each app, and the
workflow that ran it was that app's own `check.yml`. Both sat inside the blast
radius of the thing they police. Four unpushed commits that day - zakatcalculator
405705f, savingscircle.organizer e6ceb01, invoice c9d9b3f, agecalculator.hijri
916e1a0 - went green by deleting both files and putting the offences back:
Google's public test ad units, the ATT prompt, and in zakatcalculator
`NSPrivacyTracking` flipped to true with a tracking domain beside it. They went
green by removing the thing that would have caught them.

The scan now runs from this workflow, as a `store-compliance` job that fetches
`.github/scripts/store_compliance.py` from the workflow's own commit and runs it
over the app's tree. An app can still fail it; it cannot delete it. It enforces:

1. no Google public test ad unit (a `ca-app-pub-3940256099942544/<unit>` in Dart,
a test app id as a gradle fallback, or as `APPLICATION_ID`) outside the proof
path - `ad_config.dart` gated on `ADMOB_PROOF` and `!kReleaseMode`;
2. no ATT prompt: no `NSUserTrackingUsageDescription`, no
`requestTrackingAuthorization`;
3. no `NSPrivacyTracking` true;
4. no tracking domain declared beside a tracking flag. A domain list on its own,
with tracking false, is reported as a note and not failed: eight apps carry the
same four Google domains that way, and a red that fires on the fleet's own
template teaches everyone to ignore red.

Before it judges the app it proves itself: `--selftest` builds one throwaway tree
per offence and fails the run if any offence stops being caught, or if a shape
that must keep passing (a comment, a rejection filter) starts being flagged. A
guard that has been blunted fails there instead of reporting "clean".

The app's own `test/compliance_test.dart` is untouched for now. It still runs,
and it still asserts things this scan does not yet: `nonPersonalizedAds: true`
on every `AdRequest`, no proof or capture flag a release build can reach, the
`admobAppId` manifest placeholder, and `FileTimestamp`. Porting those is a
separate change; until it lands, an app that deletes its copy loses those four
checks but not the four above.

### Three traps: two paid for on 20 December, one on 26 December

**No `concurrency:` block in this file.** A called workflow inherits the
caller's `github.workflow`, and every caller uses `group: check-${{ github.ref }}`
with `cancel-in-progress: true`. Group names are case-insensitive, so a group
built from `github.workflow` here is the caller's own group, and the job is
cancelled as it is created - a failure with no job, no annotation and no log.

**No composite action for the guard.** A composite action is fetched with its
own directory only, so a script beside its `action.yml` is never in the tree
when it runs. The release preflight died that way on every caller with exit 127
(pp run 50648086951) while its self-test stayed green, because the self-test
checked the scripts directory out itself. This job checks the repository out by
path and runs the file by path.

**The `pull_request` path filter did not list `android/**`.** The `push` filter
listed it; the `pull_request` filter listed the Dart, test, store and workflow
paths and stopped there. A pull request that changed only
`android/app/build.gradle.kts` - the build script, the Gradle configuration, the
manifest - therefore triggered no workflow at all: no analyze, no tests, no store
compliance, nothing. It surfaced on 26 December when 25 AdMob pull requests came
back with no checks, and 46 of the 80 callers had the same hole.

This is the trap the comment at the top of this file already names - "a check that
never runs looks exactly like a check that passed" - one level down, in the same
file. The warning was written about a filter that is too narrow; it did not cover
a filter that omits a whole tree. A path filter has to name every tree the check
reads, and the check's own warning is not a substitute for reading its triggers.

## A golden check that cannot fail

A test can compare a frame against a comparator it wrote itself, and then the
green means nothing. Found in the pregnancy app on 28 December: twelve test files
call `matchesGoldenFile`, and seven of them installed a `GoldenFileComparator`
subclass whose `compare()` wrote the image to disk and returned `true`. Every
golden assertion in those seven passed unconditionally and rewrote the frame on
every run, with or without `--update-goldens`. The comparator was deleted from
the seven, two of the resulting assert runs went red, and that is how the drift
was found at all.

It came back the same day, in two brand-new shots tests copied from the same
template. A cleanup is a photograph; the template is what keeps producing them.
So the guard lives in `flutter-check.yml`, in its own `golden-comparator` job,
and it is fetched from the commit of that workflow - an app can fail it, and
cannot delete it.

`golden_comparator.py` reports two shapes, by file and line: a class that
extends, implements or mixes in `GoldenFileComparator`, and an assignment to
`goldenFileComparator` that is not a restore and not a plain
`LocalFileComparator(...)`. The restore form - `goldenFileComparator =
defaultComparator;` - and the local form are named as notes and never failed:
both compare, and a guard that reds the documented way to point goldens at
another directory teaches everyone to work around it.

**It reports and does not fail, on this pass.** The fleet is about 1,160 repos,
and a hard failure would turn every app carrying the shape red on the same
morning and stop releases. The step prints the repo, the file, the line and the
counts, and passes the build whatever it finds. Flipping it is a separate, later
change: `GOLDEN_COMPARATOR=block` as a repository variable, for one repo or for
the fleet, once the count is zero and a red would mean a regression rather than a
census. `checks/golden-comparator-census-2026-12-28.md` records the first pass.

## Before you dispatch a release

Read the whole workflow, not only its inputs. A dispatch whose inputs you
checked but whose steps you did not is a dispatch you do not fully know the
shape of: `flutter-android-release.yml` publishes a public GitHub release with
the APK on success, unconditionally, and sends the APK to Telegram only when
`send_telegram` is true. Both are visible in the file and neither is visible in
the inputs list.

On 2026-12-19 a release run was fired on citation after checking
`version_name`, `version_code`, `build_type` and `send_telegram`, and the
GitHub release it published was a surprise to the agent that fired it. The run
was fine; the surprise was the problem, because the next one might not be.

## Cloning: the token stays out of .git/config

A clone whose URL carries the access token inline writes that token into
`.git/config` of the clone, in plain text, for as long as the directory exists.
Agents clone constantly to read another repo, and the clones land under `/tmp`
where nobody looks again. On 2026-12-19 two throwaway clones were found holding
the token this way, and the number nobody remembered is the real problem.

Two rules, both mechanical:

- A clone that used an inline token is deleted in the same run that made it.
  Never left under `/tmp` "for later".
- After any clone, check for it:

      grep -rl 'x-access-token' --include=config /tmp /home/*/ 2>/dev/null

An empty result is the pass. Prefer the token-free clone URL when the repo is
public; when it is private, clone with the token and delete the clone before
the run ends.

## glyph-coverage.yml

The glyph guard, for every app. A character no shipped font carries draws an
empty box (`.notdef`): invisible in review, obvious to a user, and no other gate
sees it. One app shipped a U+2190 arrow joining two cards, in both languages,
and it survived until the store art was read at full size.

The guard is `checks/glyph_coverage_test.dart`. It parses the `cmap` table of
every font the theme draws with and fails on any character the app can show that
no font carries, naming the file and the code point. It reads the families from
the theme's own `fontFamily` and `fontFamilyFallback` rather than from the font
list in `pubspec.yaml`, because a declared-but-unused family does not draw
anything; and a character counts only when one whole family carries it in every
weight, since Flutter picks the weight file before the fallback family.

```yaml
jobs:
  glyphs:
    uses: RoidNet-Ai/roidnet-workflows/.github/workflows/glyph-coverage.yml@main
```

The workflow copies the guard into the app's `test/` directory for the run, so a
repo that has no copy still gets checked. The scaffold in `RoidNet-Ai/skills`
(`flutter/reference/templates/glyph_coverage_test.dart`) ships the same file, so
a new app also fails locally.

## checks/ads_non_personalized.py

Run from an app repo root:

    python3 checks/ads_non_personalized.py

Every `AdRequest` must set `nonPersonalizedAds: true`. The stores declare no
tracking and the app shows no ATT prompt, so a personalized request contradicts
the listing; and because `lib/core/ads/` is regenerated from the engine on a
rebuild, the flag has to be re-checked after one. On 2026-12-19 a rebuild
reverted it in ten apps while the fix stayed in the commit history. Run this in
the rebuild script, before the commit, and again in CI.

## Reading a file to check it: clone, do not fetch raw

`raw.githubusercontent.com` is served through a cache that goes stale in both
directions after a push: it showed a fixed file as still broken and a broken
one as still fixed, within minutes of the commits. A check that trusts it gives
a confident wrong answer, which is worse than no check.

Clone the repo (`--depth 1` is enough) and read the file from the working tree,
or read it through the API with an explicit ref. Do not answer "is the fix in
main?" from a raw URL. Two agents lost time to this on 2026-12-19, one of them
concluding a revert had not been restored when it had.

## Store copy rules a generator must apply

These are the limits and the traps, so a generated listing starts correct
rather than being repaired later. Each one was found by auditing a real set.

- Play: title 30, short description 80, full description 4000.
  Apple: name 30, subtitle 30, keyword field 100, promotional text 170,
  description 4000. Measure the string, do not estimate it.
- The Apple keyword field carries single indexable words only, separated by
  commas with no spaces. Never a word that already appears in the name or the
  subtitle: Apple indexes those, so a repeat spends the 100-character budget
  twice. Never a phrase, a function word ("and", "one", "per"), or a tag with
  spaces in it — that is what a field looks like when prose was poured into it.
- The subtitle must not repeat a word from the name.
- No price and no the word free anywhere in store copy: both go stale by
  region and by offer. Describe the app, not the deal.
- The promotional text is the one Apple field that changes without a build, so
  it says what the app does that the alternative does not, not a second
  subtitle.
- A name collides only when the full string is taken. Check the exact string in
  the target storefronts before proposing an alternative, and show the taken
  name beside the proposal rather than substituting silently.

## checks/prepush_gate.sh

Run it from an app repo's root with your change staged, before you commit and push:

    bash checks/prepush_gate.sh

It exits 0 when the repo is safe to push and 1 when it is not, and it checks the repo
it is standing in rather than a sample or a fleet average, because that is the repo
about to receive the commit. Three things:

1. **flutter analyze over `lib` and `test`**, failing on warnings as well as errors,
   because the app gates run a plain `flutter analyze` and a warning is fatal there.
2. **The format gate the app gates run**, on the staged Dart files only, so it never
   reformats a repo wholesale.
3. **A removed capability must move its test in the same diff.** If the change deletes
   an ATT call and touches no test, it refuses: a test that still asserts a removed
   capability goes red loudly, but a test that quietly stops checking goes green on a
   build that puts the capability back, which is worse.
4. **A capture or proof flag read without `&& !kReleaseMode` is refused.** With the
   define set, a release binary ships in its capture state: ads off, the rewarded gate
   open, premium content unlocked. This is the third variant of one problem: a rule
   lands, the code it governs is not brought into line, and the repo goes red or ships
   the state the rule exists to prevent.
5. **A capture harness that returns early when the frame already exists is refused.**
   `if (File(path).existsSync()) return;` at the top of `_shoot` makes a capture run
   write nothing and still go green: the committed set stays at whatever age it was,
   and byte-identical output then reads as a set that is current. The check after a
   capture run is that the capture files changed, never that the run was green. The
   checker is `checks/capture_guard.py`; it fires only on a positive existence test
   whose body is a bare `return;`, so the inverses that are correct code stay quiet (a
   font that is not there is not loaded, the capture directory chosen by existence).
   `python3 checks/capture_guard.py --selftest` proves it fires, stays quiet, and fails
   if this gate stops calling it.
6. **A commit that deletes far more than it adds is refused** (over 20 lines, and more
   gone than gained), because that is the shape of a whole-file rewrite rather than an
   edit. The cause it was written for: a sparse checkout keeps a tracked file out of
   the working tree, so writing what looks like a new file silently deletes the real
   one. Pass `--allow-removal` when the deletion is deliberate.

Why it exists: a sweep edited 1,160 repos and compiled afterwards. Main ended up with
an undefined `kReleaseMode`, an undefined `AdConfig`, files the format gate rejected,
an unused import, a dead field, a capture flag a release build could reach, Google test
ad units in every non-release build, and a test still asserting ATT after ATT was
removed fleet-wide. Every one of those was cheap to catch in the repo about to be
pushed to, and none of them was caught by pushing first.

### Running it, and why that is the whole problem

The gate above checks the right things and caught none of them on 19 December, because
nothing ran it: a sweep staged, committed and pushed in one line, and the installed
pre-commit hook was inert (`core.hooksPath=/dev/null` in the sandbox). Two additions:

- `bash checks/prepush_gate.sh --install` writes the gate into the current repo's
  `pre-commit` hook, as a copy rather than a link so it survives the clone it came from.
  Worth doing on a machine you commit from by hand; not worth trusting on a machine that
  disables hooks.
- `bash checks/safe_push.sh "message"` stages everything, runs the gate, and only then
  commits and pushes. This is the command a fleet sweep uses, because it is the one that
  cannot be skipped by forgetting or by configuration.

Two lessons it now encodes. The format step runs before the tests in CI, so a sweep that
verifies analyze and tests and skips formatting pushes six repos red on whitespace: check
the step that runs first. And an ad unit that falls back to Google's test publisher when
no real id is configured is a silent revenue hole in a live app, which is how one was
found: not by an ad audit, but by a compliance rule that only asked where the test unit
was allowed to appear.

### Resolve the path before you write it

The kit is distributed from `exam-gates`, and a name can exist twice in an app repo:
`tool/release_gate.py` is a thirteen-line shim that hands over to `tools/release_gate.py`,
which is the copy the gate reads. Writing to the one that looked right replaced the shim
with the gate and left the real copy stale. Before writing any kit file in an app clone:

```
python3 .exam-gates/tools/sync_gates.py resolve --path release_gate.py --repo .
```

It prints the path the gate reads and warns when a same-named file sits somewhere else.
If it answers "not in the kit map", that is the signal to stop and look, not to write.
Sparse clones make this worse: the file you are looking at may not be the file the tool
opens, and `git status` will not tell you, because skip-worktree hides the difference.

## checks/asset-50kb-widget-test-hang.md

A widget test that loads an asset over 50 KB never returns, because
`rootBundle.loadString` hands anything larger to `compute`, whose isolate never
answers under `flutter_test`. The teardown noise makes it look like a runner
flake. Read it before you conclude a suite hang is the machine.

## checks/build-flag-promises.md

A build flag must not change what the app promises. A feature gated off in
release turns its chip, its counter, its empty state and its store copy off
too - the app that shipped a "3 AI credits" chip it could never spend also
shipped five store listings advertising a feature no release build renders.
Each half is defensible alone; only the pair is a lie.

## checks/locale-ternaries.md

A two-language conditional is a defect only where a third locale exists. The
locale count is checked before the pattern, so a two-language repo is out of
scope rather than flagged, and a repo whose ARB files cannot be read is not
measured rather than reported. Fleet: 181 such lines, 4 of them defects.

## checks/widget-test-fonts.md

A widget test ships no fonts: every glyph draws as an em box about twice the
width of the real face, so any test that asserts on text metrics - line breaks,
fit, glyph coverage - measures a different app. Register the theme's families in
`setUpAll`, and give the detector a control that must fail. Read it before
fixing a layout defect a test reported and a frame does not show.

## checks/agp9-built-in-kotlin.md

A plugin class that "cannot be found" on Android, when the plugin is in
`pubspec.yaml` and the pub cache has the file, is usually a plugin whose Kotlin
was never compiled: AGP 9 plus the Flutter template's `android.builtInKotlin=false`
leaves a plugin that skips `org.jetbrains.kotlin.android` on AGP 9 with no
compiler at all. Read it before pinning, upgrading or touching the flag.

## Ordering a lane's gates by cost

A job runs its steps in order, and a failed step skips every later one. So a gate that needs
nothing from the run - a comparison of two commit ids, a file that must exist, a parse - goes
before the expensive work, never after it. It costs a second, it cannot be masked by a later
failure, and it is provable on any dispatch rather than on a special repo.

The head check in store-capture.yml was written after eight minutes of emulator capture and
behind every frame guard. Three runs in a row failed at a different earlier guard, so the head
check was skipped three times and never once ran. Cheap and fundamental first; expensive and
derived last. Every lane that captures before it checks a precondition has the same shape.

## An artifact consumer checks the run, not the name

A cancelled run cannot produce a green tick - GitHub reports it as cancelled, and `needs:` skips
whatever depended on it. But the capture lane uploads its artifact under `if: always()`, so a
cancelled capture can still publish a partial `captures` artifact under the normal name. Any lane
that downloads artifacts by name alone will read that partial set as the set. Before consuming an
artifact, check the producing run's conclusion; if the conclusion is not `success`, refuse the set.

## A capture pass is a list of frames, not one transaction

A capture harness that shoots sixty frames inside one test body is a single transaction: the first
frame whose preparation throws takes the other fifty-nine with it, and the run reports "failed",
which says nothing about any frame. movingday spent five runs and forty minutes on one step that
would not open and learned nothing about the sixty-one frames behind it.

The guard is generic, has no per-app knowledge in it, and belongs beside the harness rather than in
each harness: a loop over frame specs, each in its own guard, a result per frame, a pass that
finishes and reports, and an upload that runs whatever happened.

```dart
final guard = FrameGuard(tester, onRecover: () async {
  // put the app back on its feet for the next frame
});
await guard.frame('chapter', () async {
  // prepare and shoot this frame
});
guard.report();
```

`frame_guard.dart` in this repo is the helper to copy; it carries the rules below in its own doc
comments so a lane that copies the file gets the reasoning with it.

- **A frame that cannot be prepared costs its own frame.** The failure is recorded with its reason,
  the app is recovered, and the pass continues. The run's result is a list of frames with pass or
  fail and why - never one exit code that speaks for sixty-two.
- **A harness photographs a fixture; it must not change it.** Copy the seeded state at boot and
  compare it at the end of the pass. movingday's summary frame read 24 tasks done on the phone
  passes and 23 on the tablet because a tap at a tile's centre landed on a step's checkbox at one
  width: a capture changing the data it was photographing, with nothing in the picture saying so.
- **A crop aligned at 0.0 clips Arabic and leaves English clean.** Arabic's ascenders and hamza
  rise above the text box that 0.0 puts on the viewport edge; English's cap height does not. Align
  at 0.05.
- **A caption's line count is measured, never estimated.** The browser resolves the face and wraps
  greedily at the drawn width; an average character width guesses it wrong in both languages.

Adoption is on contact, not a migration: the helper and these rules land here, and each lane takes
them the next time it touches its own harness, with a green run afterwards proving it. A harness
that genuinely cannot use the guard - one whose capture is not a loop over frame specs - may take
the pattern instead, and says why in its pull request.
