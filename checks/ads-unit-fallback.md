# A placement with no unit id shows nothing

The failure this note exists for: an ad unit getter that falls back to Google's test
unit when the real id is empty. In a release build that ships a test creative, which
earns nothing, looks unbranded, and goes unnoticed for months because the app looks
like it has ads. Found in two apps on 19 December, both on the rewarded placement.

## How to tell, structurally

Count the test publisher string (`ca-app-pub-3940256099942544`) in `lib`:

- **Once, as a `testPublisher` constant that `isReal`/`isUsable` rejects.** No test
  unit exists in the app at all, so no build can serve one. This is the fleet shape,
  and it is why the eight approved apps below are safe.
- **As a unit id literal.** Then read the branch it sits in. It is safe only when the
  branch is unreachable from release (`kReleaseMode` first, or `ADMOB_PROOF &&
  !kReleaseMode`). A getter that returns it when `String.fromEnvironment` is empty is
  the bug, because release builds are exactly where defines go missing.

## State as of 20 December

Checked structurally, no test unit in any build: petrecords, weddingledger,
medicationreminder, ibsdiary, kneerehab, postpartumrecovery, menopausetracker,
attendance. Each returns committed real ids directly, with no `String.fromEnvironment`
and no fallback branch.

Fixed to return null instead of a test unit: ykstytdeneme (d44fd37) and ehliyetsinav
(8cf1773). Their getters are `String?` and null means the placement is off, so the
compiler makes every caller handle the absence. Test units are reachable only behind
`proofMode = bool.fromEnvironment('ADMOB_PROOF') && !kReleaseMode`.

## Why null and not an empty string

An empty string is absence a caller can forget to check, and `adUnitId: ''` is a
request waiting to be written. Null forces the check at the call site. It also makes
the rule greppable: a getter typed `String?` cannot quietly serve a placeholder.

## The cost, and where it is paid

A missing secret now means no ad rather than a test ad, which is silent in the app.
The build pays for that silence: `android_release.yml` and `ios-build.yml` in both
apps name every empty `ADMOB_*` define as a warning before the build runs. If that
step is ever removed, the absence becomes invisible again.

## The ad-free-claims guard is 884 copies, and that is why it fails

`test/no_adfree_claims_test.dart` exists in 884 repos and is not in the exam-gates kit,
so nothing distributes it. Hash distribution on 20 December: 366 repos share one file,
then 111, 75, 74, 52, 38, 23 and 20 in progressively smaller groups, and 62 repos have
a file of their own. Nine shapes, not one.

The consequence: a doc comment that says the app "shows no ads at all" - true of the
code when no unit id is configured - matches the guard's banned-phrase regex, because
the guard scans all text in lib rather than string literals. 481 repos carry that
sentence and 395 of them also carry the guard, so 395 repos fail a test about a
sentence that is not a claim a user reads. One was fixed by rewording (cdlprep
1ba04a7); the other 394 are untouched.

The real fix is the guard living in the kit as one file, with the banned phrases applied
to string literals rather than to comments. Until then, rewording a comment is 395 edits
and narrowing the guard is 884 edits in nine shapes, so rewording is the smaller change
and neither should be done as a sweep without the gate in the command.

## Why eight of the nine live ad apps cannot prove their ads serve

One app in the fleet, securityplusprep, can answer "does a creative actually draw?"
with a device run: `.github/workflows/ads.yml` plus `tool/ads_proof.sh`. The other eight
live ad apps cannot, and the reason is that the lane is not a file you copy. It is three
things inside the app:

1. **A debug-only trigger.** `lib/main.dart` reads the shared_preferences key
   `flutter.debug_ad_test` under `kDebugMode` and, when it holds `interstitial`,
   `appopen` or `rewarded`, shows that format once the SDK is ready. A release build
   never reads the key. Without it the device run has no way to reach a full-screen ad.
2. **A log contract.** The device script waits on specific lines from the ad service:
   `AdsInit: ready`, `AdsInit: banner loaded`, `AdsInit: <format> loaded`,
   `AdsInit: <format> shown`, `AdsInit: <format> dismissed`, `AdsInit: rewarded earned`.
   An app whose ad service logs differently makes the script wait, time out, and report
   a failure that says nothing about the app.
3. **Prefs seeding.** The script writes the app's own onboarding and paywall flags into
   `shared_prefs/FlutterSharedPreferences.xml` before launch so the app opens on its
   home screen. Those keys are app-specific; with the wrong keys the run screenshots a
   welcome page.

Estimate to port it: 1-2 hours per app for the hook and the log lines (small, debug-only,
but in `main.dart` and the ad service, so it wants review), plus 15-40 minutes of emulator
time per run. Do ehliyetsinav end to end first and prove the lane reports a real result
before touching the rest.

The capability gap is the finding, not the ids: a business whose model is ads has one app
that can check whether ads serve, and the check is per-app code rather than a shared lane.

## What a define check can and cannot say

`ad_defines_check.yml` (dispatch-only, no device, no ad request, no impression) prints
whether each `ADMOB_*` secret is empty. On 20 December all ten defines were set at 38
characters in ehliyetsinav, ekpssprep, turkishforarabic and dgsprep. That says the secret
holds something shaped like a unit id. It does not say the id belongs to that app, and it
does not say a creative draws. Do not let "the define is non-empty" become "the ads work".

## Adopt the log contract, do not port the lane

The lane's real value is not the workflow, it is the lines the ad service prints. If an
app's ad service says, in its own words but on the same fixed vocabulary,

    AdsInit: ready
    AdsInit: banner loaded
    AdsInit: <format> loaded
    AdsInit: <format> shown
    AdsInit: <format> dismissed
    AdsInit: rewarded earned

then "did a creative draw" is answerable from any CI run that keeps the logcat, and the
per-app cost of the proof drops from a lane plus a debug trigger plus a prefs seed to one
`debugPrint` per transition. The debug trigger is still needed to reach a full-screen
format on demand, but the banner half needs nothing at all: launch the app, read the log.

So the sequence to consider is: prove the vocabulary on ehliyetsinav (the app that already
has the closest thing to it), then adopt the vocabulary app by app as each is touched for
other reasons, rather than porting four lanes in one go.
