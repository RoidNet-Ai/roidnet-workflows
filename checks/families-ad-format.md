# The Families ad format rules, as far as source can prove them

Two of his apps were rejected for "unclosable ads" (Luxury Wallpapers, 28 Jul; Math
Battle, 14 Oct). Both were fixed by an update. The rule behind the rejection: an ad the
app places where the AdMob SDK's own close control does not reach. The SDK draws the
dismiss control for every interstitial, app-open and rewarded ad, so app code cannot
remove it - what app code can do is put an ad somewhere else entirely.

## What the audit found, 20 December

632 repos declare `google_mobile_ads`. Across them: 0 draw their own full-screen ad,
0 put an ad in a dialog they draw, 0 overlay the SDK's close control, 0 show a
full-screen ad immediately after launch. The dismiss control is Google's in every case.

## The check to run in CI

Append to `test/compliance_test.dart` (it needs the `stripComments` helper already in
that file):

```dart
  test('Families ad format rules', () {
    final offenders = <String>[];
    var usesAppOpen = false;
    var hasLifecyclePath = false;
    final lib = Directory('lib');
    if (lib.existsSync()) {
      for (final f in lib.listSync(recursive: true).whereType<File>()) {
        if (!f.path.endsWith('.dart')) continue;
        final t = stripComments(f.readAsStringSync());
        final hasAdWidget = RegExp(r'BannerAd\(|AdWidget\(|NativeAd\(').hasMatch(t);
        if (hasAdWidget && RegExp(r'showDialog\(|\bDialog\(').hasMatch(t)) {
          offenders.add(
            '${f.path}: an ad widget in the same file as a dialog the app draws',
          );
        }
        if (t.contains('AppOpenAd')) usesAppOpen = true;
        if (RegExp(r'AppLifecycleState|didChangeAppLifecycleState|maybeShowOnResume')
            .hasMatch(t)) {
          hasLifecyclePath = true;
        }
      }
    }
    if (usesAppOpen && !hasLifecyclePath) {
      offenders.add(
        'lib: app-open ads with no lifecycle path, so they can only fire on launch',
      );
    }
    expect(offenders, isEmpty, reason: offenders.join('\n'));
  });
```

Proved both ways in ehliyetsinav (1966ac1): passes on the app as it stands, and fails
with the offending path named when a file holding both `showDialog(` and `BannerAd(` is
added.

## The false positives this audit already produced

Do not re-derive these the hard way:

- **`Stack(` matches `IndexedStack(`.** A banner under an `IndexedStack` in the same
  file is not an overlay. Anchor the pattern or drop the rule; it cannot be made
  widget-accurate from text, so it is not in the check above.
- **Concatenating a repo's files makes unrelated widgets look like one widget.** A
  `showDialog` in one file and a `BannerAd` in another is not an ad in a dialog. Scan
  per file.
- **`InterstitialAd` inside `initState` is usually `preload()`.** Preloading at startup
  is correct. Only showing is a problem, and showing happens in a load callback that
  text cannot follow, which is why the check keys on app-open's lifecycle path instead.
- **The compliance test names these defines on purpose.** `checks/prepush_gate.sh` now
  scans `lib/` only for unguarded capture flags, because it was refusing commits that
  merely added the test naming them.

## Access limits worth knowing before you plan

- **Cross-repo reusable workflows do not start in this organisation.** A caller in
  another repo produces a run whose job completes with no steps; the same workflow
  called locally from roidnet-workflows runs checkout, flutter-action and pub get in
  order. `roidnet-workflows-selftest` has failed every call since 17 December for the
  same reason. 61 workflow files in 31 repos contain such a call, 56 of them to
  `play-data-safety.yml`. Inline the job, or fix the organisation setting; do not build
  on the shared call.
- **The org billing endpoint is not readable with the repo token.** `GET
  /orgs/RoidNet-Ai/settings/billing/actions` returns 403 "Resource not accessible by
  personal access token". Minutes against the included allowance cannot be verified
  with the access this fleet's agents hold; do not assume otherwise.
- **Public repos are not billed and cannot be blocked by private minutes.** Standard
  runners on public repositories are free and are not drawn from the private allowance,
  so a zero-step failure on a public repo is never a minutes problem.
