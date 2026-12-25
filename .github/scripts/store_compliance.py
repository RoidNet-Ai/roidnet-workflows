#!/usr/bin/env python3
"""Store-compliance scan for the RoidNet app fleet.

Why this file exists, and why it lives here rather than in each app
-------------------------------------------------------------------
Until 20 December the scan lived in every app as test/compliance_test.dart, and
the workflow that ran it lived in every app as .github/workflows/check.yml. Both
sat inside the blast radius of the thing they police. That day four unpushed
commits - zakatcalculator 405705f, savingscircle.organizer e6ceb01, invoice
c9d9b3f, agecalculator.hijri 916e1a0 - went green by deleting both files and
putting the offences back: Google's public test ad units, the ATT prompt, and in
zakatcalculator NSPrivacyTracking flipped to true with a tracking domain beside
it. A rule enforced by a file the work can delete is a suggestion.

So the scan runs from the shared reusable workflow (flutter-check.yml) that the
app repos call. The app can still fail it. It cannot delete it.

What it enforces
----------------
1. No Google public test ad unit: no `ca-app-pub-3940256099942544/<unit>` in
   Dart, no test app id as a gradle fallback or as APPLICATION_ID. The one
   sanctioned home is the proof path: ad_config.dart, gated on ADMOB_PROOF and
   !kReleaseMode. A rejection filter that names the test publisher - the shape
   most apps carry - is not an offence.
2. No ATT prompt: no NSUserTrackingUsageDescription in a plist, and no
   requestTrackingAuthorization / AppTrackingTransparency in Dart.
3. No tracking flag: NSPrivacyTracking must not be true.
4. No tracking domain in a tracking declaration: a non-empty
   NSPrivacyTrackingDomains beside NSPrivacyTracking true. A domain list on its
   own, with tracking declared false, is reported and not failed - eight apps
   carry the same four Google domains that way, and a red that fires on the
   fleet's own template teaches everyone to ignore red.
5. No banner drawn with no capture test in the same file. A file that
   constructs BannerAd or AdWidget must also test captureMode or CAPTURE_MODE.
   A capture build that asks the SDK for an ad draws a creative that is not the
   app, and in a debug or proof build that creative is Google's test ad: a
   store frame showing another app's ad, and a compliance problem at the same
   time. The engine's kit guard (`health/kit/lib/core/monetize/ad_banner.dart`,
   commit e766be7) is the shape this rule enforces. It is deliberately stricter
   than "the config turns ads off": on 21 December three apps were checked and
   two were clean only because a config flag happened to be off or a capture
   path happened never to initialise the SDK, which is one refactor away from a
   frame carrying an ad.

   This rule lands in AUDIT by default (see --banner-guard): it reports and does
   not fail, because about half the fleet draws a banner and none of those
   apps carries the guard yet. Flip it to blocking with the BANNER_GUARD
   repository variable once the apps are fixed; the kit keeps new apps born
   with the guard, so the list only shrinks.

   Decided on 25 December, after the count came in: this stays a counter and is
   not flipped when the apps are "fixed". 69 of 84 public repos fail it, and a
   rule that reds five sixths of the fleet is describing how the fleet is built,
   not a defect in any one app - every app has an ad surface and none of them
   carries the guard. Flipping it would red 69 repos for a source shape with no
   demonstrated user-visible consequence, and the step would be turned off inside
   a week. What the rule exists to prevent - a store frame showing a test ad - is
   visible in the pixels and is checked where the pixels are, by the frame rules.
   The lever that shrinks this count is the template, which keeps new apps born
   with the guard. BANNER_GUARD=block stays available for a repo that has
   migrated and wants to hold itself to it. Recorded here because a decision
   about a gate is silently reversed by the next person who reads only the count.

Ported from the app-side guard on the same day, so moving the scan out of the
apps did not quietly shrink it: every AdRequest carries nonPersonalizedAds:
true; no ADMOB_PROOF or CAPTURE_MODE flag a release build can reach; the
admobAppId manifest placeholder is supplied by a gradle; and no app declares
NSPrivacyAccessedAPICategoryFileTimestamp. Pre-flighted across all 33 callers
before landing: 57 AdRequest calls, all compliant, 45 files carrying the two
release flags, all guarded, and no app declaring FileTimestamp. Nothing went red.

Usage
-----
    python3 store_compliance.py [ROOT]     scan an app tree (default: .)
    python3 store_compliance.py --selftest prove the guard still fires

--selftest builds throwaway trees, one per offence, and fails if any offence
stops being caught or if a clean tree starts being flagged. It runs against this
same file, from the same path, in the same job as the real scan, so a guard that
has been broken or blunted fails loudly instead of reporting "clean" - the
failure mode that let the 20 December commits look green.
"""

from __future__ import annotations

import os
import re
import sys
import tempfile

TEST_PUBLISHER = "ca-app-pub-3940256099942544"

# A test UNIT is the publisher followed by a slash and digits. The bare
# publisher with no unit - what a rejection filter compares against - is not a
# unit and is not an offence.
TEST_UNIT = re.compile(re.escape(TEST_PUBLISHER) + r"/\d+")

# The gradle shape that shipped in sixty-four apps: an Elvis fallback to the
# test app id. `?: "ca-app-pub-3940256099942544~...`
GRADLE_FALLBACK = re.compile(r'\?\:\s*"' + re.escape(TEST_PUBLISHER) + "~")

SKIP_DIRS = {
    ".git",
    ".dart_tool",
    ".gradle",
    ".shared-guard",
    ".shared-check",
    "build",
    "node_modules",
    "Pods",
    ".idea",
    ".vscode",
    # Code that never ships is not a store-compliance question, and it is where
    # a guard's own fixtures and the app's own copy of this scan live. Scanning
    # it would flag the guard for naming the thing it looks for.
    "test",
    "integration_test",
    "tool",
    "example",
}

DART_ATT = (
    "requestTrackingAuthorization",
    "AppTrackingTransparency",
    "app_tracking_transparency",
)

# The fleet's ads policy: every request is non-personalised. Ported from the Dart
# guard's `AdRequest(...)` scan, including its limit - one level of parentheses,
# which is every call in the fleet.
AD_REQUEST = re.compile(r"AdRequest\(([^()]*)\)")

# A switch a release build can reach. ADMOB_PROOF puts a test unit in front of a
# customer; CAPTURE_MODE puts the screenshot harness in front of one.
RELEASE_GUARDED_FLAGS = (
    ("ADMOB_PROOF", "a proof flag that a release build can reach"),
    ("CAPTURE_MODE", "a capture flag that a release build can reach"),
)

# What "a release build cannot reach this" is spelled like. `kReleaseMode` is the
# clearer form, but `!bool.fromEnvironment('dart.vm.product')` is the same
# constant by another name, and the fleet's own app_config.dart template uses it.
# A guard that accepts only one spelling fails correct code, and a guard that
# fails correct code teaches people to edit correct code until it goes quiet.
RELEASE_GUARD = re.compile(
    r"!\s*(?:kReleaseMode|(?:const\s+)?bool\.fromEnvironment\(\s*['\"]dart\.vm\.product['\"]\s*\))"
)

# A widget that asks the SDK for a banner, and the test that must sit beside it.
# Both spellings of the flag are accepted: the kit reads AppState.captureMode,
# and an app that has not adopted the seam reads the define directly.
BANNER_CTOR = re.compile(r"\bBannerAd\(|\bAdWidget\(")
CAPTURE_TEST = re.compile(r"captureMode|CAPTURE_MODE")

# The one place a test unit may live: the proof path, which a release build
# cannot compile in. Same test the Dart guard used, so nothing that passed
# before starts failing because it moved.
PROOF_MARKERS = ("bool.fromEnvironment('ADMOB_PROOF')", "!kReleaseMode")


def strip_comments(text: str) -> str:
    """Comments are not code: a doc comment naming the publisher must not go red."""
    text = re.sub(r"/\*[\s\S]*?\*/", "", text)
    out = []
    for line in text.split("\n"):
        i = line.find("//")
        out.append(line[:i] if i >= 0 else line)
    return "\n".join(out)


def is_proof_home(rel: str, stripped: str) -> bool:
    return rel.endswith("ad_config.dart") and all(m in stripped for m in PROOF_MARKERS)


def line_of(text: str, needle: str) -> int:
    idx = text.find(needle)
    if idx < 0:
        return 1
    return text.count("\n", 0, idx) + 1


TRUE_CONST = re.compile(r"(?:static\s+)?const\s+bool\s+(\w+)\s*=\s*true\s*;")


def collect_true_consts(root: str) -> set:
    """Every const bool declared true anywhere in the app's lib.

    Why a scanner needs this: the fleet writes
    `AdRequest(nonPersonalizedAds: AdConfig.nonPersonalized)` and declares
    `static const bool nonPersonalized = true;` in its ad config. That is a
    personalised-ad request that cannot happen, and a text check that only
    accepts the literal `true` fails correct code - which teaches people to edit
    correct code until the scanner is quiet, and is the one failure this file
    exists to avoid.

    What it accepts, and the limit: any `const bool NAME = true` (with or without
    `static`) in lib, matched by name, not by import. Two constants sharing a name
    across files could make the check more permissive in one direction only: a
    request naming a name that is true somewhere is accepted. It never accepts a
    const that is false, a `final`, or an argument with no declaration.
    """
    found = set()
    for rel, path in walk_files(root):
        if not rel.endswith(".dart"):
            continue
        for m in TRUE_CONST.finditer(strip_comments(read_text(path))):
            found.add(m.group(1))
    return found


def non_personalised(args: str, true_consts: set) -> bool:
    m = re.search(r"nonPersonalizedAds\s*:\s*([A-Za-z_][\w.]*)", args)
    if not m:
        return False
    value = m.group(1)
    if value == "true":
        return True
    return value.split(".")[-1] in true_consts


def walk_files(root: str):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            yield rel, path


def read_text(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def check_manifest(text: str):
    """Return (offences, notes) for one PrivacyInfo.xcprivacy."""
    offences = []
    notes = []

    tracking_true = bool(re.search(r"<key>\s*NSPrivacyTracking\s*</key>\s*<true\s*/>", text))
    if tracking_true:
        offences.append((line_of(text, "NSPrivacyTracking"), "NSPrivacyTracking is true"))

    domains = re.search(
        r"<key>\s*NSPrivacyTrackingDomains\s*</key>\s*<array>(.*?)</array>", text, re.S
    )
    listed = re.findall(r"<string>\s*([^<]+?)\s*</string>", domains.group(1)) if domains else []

    if listed and tracking_true:
        offences.append(
            (
                line_of(text, "NSPrivacyTrackingDomains"),
                "NSPrivacyTrackingDomains declares " + ", ".join(listed) + " while tracking is on",
            )
        )
    elif listed:
        notes.append(
            "privacy manifest lists tracking domains ("
            + ", ".join(listed)
            + ") with NSPrivacyTracking false"
        )

    if "NSPrivacyAccessedAPICategoryFileTimestamp" in text:
        offences.append(
            (
                line_of(text, "NSPrivacyAccessedAPICategoryFileTimestamp"),
                "NSPrivacyAccessedAPICategoryFileTimestamp is declared and no app in the "
                "fleet reads file timestamps",
            )
        )

    return offences, notes


def scan(root: str, banner_guard: str = "block"):
    """Return (offenders, notes, banner_audit). An offender is (rel, line, message).

    banner_guard="block" puts a banner with no capture test among the offenders;
    "audit" reports it in banner_audit and leaves the exit code alone.
    """
    offenders = []
    notes = []
    banner_audit = []
    dart_files = 0
    plists = 0
    manifests = 0
    true_consts = collect_true_consts(root)

    for rel, path in walk_files(root):
        lowered = rel.lower()

        if rel.endswith(".dart"):
            dart_files += 1
            text = strip_comments(read_text(path))

            for marker in DART_ATT:
                if marker in text:
                    offenders.append(
                        (rel, line_of(text, marker), "App Tracking Transparency is requested")
                    )

            for m in AD_REQUEST.finditer(text):
                if not non_personalised(m.group(1), true_consts):
                    offenders.append(
                        (
                            rel,
                            line_of(text, m.group(0)),
                            "AdRequest without nonPersonalizedAds: true, so a personalized ad "
                            "contradicts the listing",
                        )
                    )

            for flag, message in RELEASE_GUARDED_FLAGS:
                if flag in text and not RELEASE_GUARD.search(text):
                    offenders.append((rel, line_of(text, flag), message))

            ctor = BANNER_CTOR.search(text)
            if ctor and not CAPTURE_TEST.search(text):
                found = (
                    rel,
                    line_of(text, ctor.group(0)),
                    "a banner is constructed here and this file tests no capture flag, "
                    "so a capture build can draw an ad into a store frame",
                )
                if banner_guard == "block":
                    offenders.append(found)
                else:
                    banner_audit.append(found)

            if TEST_UNIT.search(text) and not is_proof_home(rel, text):
                offenders.append(
                    (
                        rel,
                        line_of(text, TEST_PUBLISHER),
                        "Google's public test ad unit outside the proof path "
                        "(ad_config.dart gated on ADMOB_PROOF and !kReleaseMode)",
                    )
                )
            continue

        if lowered.endswith(".plist"):
            plists += 1
            text = read_text(path)
            if "NSUserTrackingUsageDescription" in text:
                offenders.append(
                    (
                        rel,
                        line_of(text, "NSUserTrackingUsageDescription"),
                        "NSUserTrackingUsageDescription asks the user for tracking permission",
                    )
                )
            continue

        if lowered.endswith(".xcprivacy"):
            manifests += 1
            found, noted = check_manifest(read_text(path))
            offenders.extend((rel, line, message) for line, message in found)
            notes.extend(f"{rel}: {n}" for n in noted)
            continue

        in_build_tree = lowered.startswith(("android/", "ios/")) or "/android/" in lowered
        if not in_build_tree:
            continue

        if lowered.endswith((".gradle", ".kts")):
            text = strip_comments(read_text(path))
            m = GRADLE_FALLBACK.search(text)
            if m:
                # Not an offence. On the morning of 21 December the fleet
                # deliberately reverted to this fallback in 43 repos, because an
                # empty AdMob app id crashes the app at startup on a real phone
                # and a test app id in a build that carries no define is the
                # lesser failure. A lint that prefers the crash is the lint that
                # is wrong, so this is reported and not failed.
                notes.append(
                    f"{rel}:{line_of(text, TEST_PUBLISHER)}: the test app id is the fallback "
                    "for the AdMob app id, which the fleet chose on 21 December: an empty id "
                    "crashes at startup, and that is worse than a test id in a build with no "
                    "ADMOB_APP_ID_ANDROID"
                )
            continue

        if lowered.endswith("androidmanifest.xml"):
            text = read_text(path)
            if TEST_PUBLISHER in text:
                offenders.append(
                    (
                        rel,
                        line_of(text, TEST_PUBLISHER),
                        "Google's test app id as APPLICATION_ID",
                    )
                )
            continue

    # The manifest placeholder and the gradle that fills it, checked together
    # because either half alone looks fine: a manifest asking for ${admobAppId}
    # with a gradle that never supplies it fails the merge at build time, and a
    # gradle supplying a placeholder no manifest reads is dead weight.
    pubspec = os.path.join(root, "pubspec.yaml")
    shows_ads = os.path.exists(pubspec) and "google_mobile_ads" in read_text(pubspec)
    manifest_rel = "android/app/src/main/AndroidManifest.xml"
    manifest_path = os.path.join(root, manifest_rel)
    if shows_ads and os.path.exists(manifest_path):
        manifest_text = read_text(manifest_path)
        gradle_supplies = False
        for rel, path in walk_files(root):
            low = rel.lower()
            if low.startswith("android/") and low.endswith((".gradle", ".kts")):
                if 'manifestPlaceholders["admobAppId"]' in strip_comments(read_text(path)):
                    gradle_supplies = True
                    break
        if "${admobAppId}" in manifest_text and not gradle_supplies:
            offenders.append(
                (
                    manifest_rel,
                    line_of(manifest_text, "${admobAppId}"),
                    "the manifest asks for ${admobAppId} and no gradle in this app supplies it",
                )
            )

    notes.append(
        f"scanned {dart_files} Dart file(s), {plists} plist(s), {manifests} privacy manifest(s)"
    )
    return offenders, notes, banner_audit


def report(offenders, notes, banner_audit=(), banner_guard="block") -> int:
    for note in notes:
        print(f"note: {note}")

    if banner_audit:
        for rel, line, message in banner_audit:
            print(f"::warning file={rel},line={line}::{message}")
        print(
            f"banner guard (audit): {len(banner_audit)} file(s) draw a banner with no "
            "capture test in the same file, and would fail if BANNER_GUARD were block"
        )
        for rel, line, message in banner_audit:
            print(f"  {rel}:{line}: {message}")

    if not offenders:
        print("store compliance: clean")
        return 0

    for rel, line, message in offenders:
        print(f"::error file={rel},line={line}::{message}")
    print(f"store compliance: {len(offenders)} offence(s)")
    for rel, line, message in offenders:
        print(f"  {rel}:{line}: {message}")
    print(
        "\nThis check runs from the shared workflow, not from a file in this repo. "
        "Deleting a test here does not disable it; fixing the offence does."
    )
    return 1


# --- self-test -------------------------------------------------------------

CLEAN = {
    "pubspec.yaml": "name: demo\n",
    "lib/main.dart": "void main() {}\n",
    "lib/ads/ad_config.dart": (
        "import 'package:flutter/foundation.dart';\n"
        "class AdConfig {\n"
        "  static const String testPublisher = 'ca-app-pub-3940256099942544';\n"
        "  static const bool proof = bool.fromEnvironment('ADMOB_PROOF');\n"
        "  static String get unit => proof && !kReleaseMode\n"
        "      ? 'ca-app-pub-3940256099942544/6300978111'\n"
        "      : 'ca-app-pub-1953373847953177/5066541994';\n"
        "}\n"
    ),
    "android/app/build.gradle.kts": (
        "val admobAppId: String =\n"
        '    (project.findProperty("ADMOB_APP_ID_ANDROID") as String?)\n'
        "        ?.trim()\n"
        '        ?.takeIf { it.startsWith("ca-app-pub-") && !it.startsWith("ca-app-pub-3940256099942544") }\n'
        '        ?: ""\n'
    ),
    "ios/Runner/Info.plist": "<plist><dict><key>CFBundleName</key><string>Demo</string></dict></plist>\n",
    "ios/Runner/PrivacyInfo.xcprivacy": (
        "<plist><dict>"
        "<key>NSPrivacyTracking</key><false/>"
        "<key>NSPrivacyTrackingDomains</key><array></array>"
        "</dict></plist>\n"
    ),
}

OFFENCES = {
    "a test ad unit in lib": {
        "lib/ads/ads.dart": "const unit = 'ca-app-pub-3940256099942544/6300978111';\n",
    },
    "a test ad unit in a second ad_config that is not the proof path": {
        "lib/ads/ad_config.dart": "const unit = 'ca-app-pub-3940256099942544/6300978111';\n",
    },
    "a test app id as APPLICATION_ID": {
        "android/app/src/main/AndroidManifest.xml": (
            '<manifest><application android:name="io.flutter.app.FlutterApplication">'
            '<meta-data android:name="com.google.android.gms.ads.APPLICATION_ID" '
            'android:value="ca-app-pub-3940256099942544~3347511713"/></application></manifest>\n'
        ),
    },
    "the ATT prompt in Info.plist": {
        "ios/Runner/Info.plist": (
            "<plist><dict><key>NSUserTrackingUsageDescription</key>"
            "<string>This identifier will be used to deliver ads.</string></dict></plist>\n"
        ),
    },
    "the ATT prompt in Dart": {
        "lib/tracking.dart": "Future<void> ask() async { await requestTrackingAuthorization(); }\n",
    },
    "a tracking flag in the privacy manifest": {
        "ios/Runner/PrivacyInfo.xcprivacy": (
            "<plist><dict><key>NSPrivacyTracking</key><true/>"
            "<key>NSPrivacyTrackingDomains</key><array></array></dict></plist>\n"
        ),
    },
    "a tracking domain declared beside a tracking flag": {
        "ios/Runner/PrivacyInfo.xcprivacy": (
            "<plist><dict><key>NSPrivacyTracking</key><true/>"
            "<key>NSPrivacyTrackingDomains</key><array>"
            "<string>app-measurement.com</string></array></dict></plist>\n"
        ),
    },
    "a personalized AdRequest": {
        "lib/ads/banner.dart": (
            "void f() {\n"
            "  const req = AdRequest(keywords: ['x']);\n"
            "}\n"
        ),
    },
    "a proof flag a release build can reach": {
        "lib/ads/proof.dart": (
            "const proof = bool.fromEnvironment('ADMOB_PROOF');\n"
            "final unit = proof ? 'ca-app-pub-1/2' : 'ca-app-pub-3/4';\n"
        ),
    },
    "a capture flag a release build can reach": {
        "lib/capture.dart": (
            "const capture = String.fromEnvironment('CAPTURE_MODE');\n"
        ),
    },
    "FileTimestamp declared": {
        "ios/Runner/PrivacyInfo.xcprivacy": (
            "<plist><dict>"
            "<key>NSPrivacyAccessedAPITypes</key><array><dict>"
            "<key>NSPrivacyAccessedAPIType</key>"
            "<string>NSPrivacyAccessedAPICategoryFileTimestamp</string>"
            "</dict></array>"
            "<key>NSPrivacyTracking</key><false/>"
            "</dict></plist>\n"
        ),
    },
    "an admobAppId placeholder no gradle supplies": {
        "pubspec.yaml": "name: demo\ndependencies:\n  google_mobile_ads: ^5.0.0\n",
        "android/app/src/main/AndroidManifest.xml": (
            '<manifest><application><meta-data '
            'android:name="com.google.android.gms.ads.APPLICATION_ID" '
            'android:value="${admobAppId}"/></application></manifest>\n'
        ),
    },    "a non-personalised argument that is not declared true": {
        "lib/ads/banner.dart": (
            "void f() {\n"
            "  const req = AdRequest(nonPersonalizedAds: AdConfig.nonPersonalized);\n"
            "}\n"
        ),
        "lib/ads/ad_config.dart": (
            "class AdConfig {\n"
            "  static const bool nonPersonalized = false;\n"
            "}\n"
        ),
    },
    "a banner that imports the capture constant and never tests it": {
        "lib/ads/banner_ad_bar.dart": (
            "import '../core/state/capture.dart';\n"
            "class BannerAdBar {\n"
            "  void load() {\n"
            "    final ad = BannerAd(adUnitId: unit, size: AdSize.banner,\n"
            "        request: AdRequest(nonPersonalizedAds: true),\n"
            "        listener: BannerAdListener());\n"
            "  }\n"
            "}\n"
        ),
        "lib/core/state/capture.dart": (
            "import 'package:flutter/foundation.dart';\n"
            "const bool captureMode =\n"
            "    bool.fromEnvironment('CAPTURE_MODE') && !kReleaseMode;\n"
        ),
    },
    "a banner with no capture test in the file": {
        "lib/ads/banner_ad_bar.dart": (
            "class BannerAdBar extends StatefulWidget {\n"
            "  BannerAd? _ad;\n"
            "  void load() {\n"
            "    _ad = BannerAd(adUnitId: unit, size: AdSize.banner,\n"
            "        request: AdRequest(nonPersonalizedAds: true),\n"
            "        listener: BannerAdListener());\n"
            "  }\n"
            "}\n"
        ),
    },
    "an AdWidget with no capture test in the file": {
        "lib/widgets/ad_box.dart": (
            "class AdBox extends StatelessWidget {\n"
            "  final BannerAd ad;\n"
            "  Widget build(BuildContext c) => AdWidget(ad: ad);\n"
            "}\n"
        ),
    },
}


def build_tree(base: str, files: dict) -> None:
    for rel, content in files.items():
        path = os.path.join(base, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)


def selftest() -> int:
    failures = []

    with tempfile.TemporaryDirectory() as tmp:
        clean = os.path.join(tmp, "clean")
        build_tree(clean, CLEAN)
        offenders, _, _ = scan(clean)
        if offenders:
            failures.append(f"a clean tree was flagged: {offenders}")

    for name, extra in OFFENCES.items():
        with tempfile.TemporaryDirectory() as tmp:
            tree = os.path.join(tmp, "bad")
            files = dict(CLEAN)
            files.update(extra)
            build_tree(tree, files)
            offenders, _, _ = scan(tree)
            if not offenders:
                failures.append(f"NOT CAUGHT: {name}")

    # The shapes that must keep passing: a rejection filter and a comment.
    passing = {
        "a comment that names the publisher": {
            "lib/notes.dart": "// never ship ca-app-pub-3940256099942544/6300978111\nvoid f() {}\n",
        },
        "a rejection filter over the test app id": {
            "lib/ads/guard.dart": (
                "bool isTest(String id) => id.startsWith('ca-app-pub-3940256099942544');\n"
            ),
        },
        "a non-personalised AdRequest": {
            "lib/ads/banner.dart": (
                "void f() {\n"
                "  const req = AdRequest(nonPersonalizedAds: true);\n"
                "}\n"
            ),
        },
        "a capture flag behind !kReleaseMode": {
            "lib/capture.dart": (
                "const capture = String.fromEnvironment('CAPTURE_MODE');\n"
                "bool get on => capture.isNotEmpty && !kReleaseMode;\n"
            ),
        },
        # The same guard by its other name: the fleet's template spells the
        # release check as the compile-time constant it is defined as.
        "a capture flag behind !bool.fromEnvironment('dart.vm.product')": {
            "lib/capture.dart": (
                "const capture = String.fromEnvironment('CAPTURE_MODE');\n"
                "bool get on => capture.isNotEmpty && !bool.fromEnvironment('dart.vm.product');\n"
            ),
        },
        "a proof flag behind the same constant, double-quoted": {
            "lib/proof.dart": (
                "const proof = String.fromEnvironment('ADMOB_PROOF');\n"
                "bool get on => proof.isNotEmpty && !bool.fromEnvironment(\"dart.vm.product\");\n"
            ),
        },
        "a placeholder the gradle supplies": {
            "pubspec.yaml": "name: demo\ndependencies:\n  google_mobile_ads: ^5.0.0\n",
            "android/app/src/main/AndroidManifest.xml": (
                '<manifest><application><meta-data '
                'android:name="com.google.android.gms.ads.APPLICATION_ID" '
                'android:value="${admobAppId}"/></application></manifest>\n'
            ),
            "android/app/build.gradle.kts": (
                'android { defaultConfig { manifestPlaceholders["admobAppId"] = "ca-app-pub-1~2" } }\n'
            ),
        },
           # The kit's own banner: the guard is in the same file as the request.
        "a banner whose file refuses under capture": {
            "lib/ads/banner_ad_bar.dart": (
                "class BannerAdBar extends StatefulWidget {\n"
                "  BannerAd? _ad;\n"
                "  void initState() {\n"
                "    if (AppState.captureMode) return;\n"
                "    _ad = BannerAd(adUnitId: unit, size: AdSize.banner,\n"
                "        request: AdRequest(nonPersonalizedAds: true),\n"
                "        listener: BannerAdListener());\n"
                "  }\n"
                "  Widget build(BuildContext c) {\n"
                "    if (AppState.captureMode) return const SizedBox.shrink();\n"
                "    return AdWidget(ad: _ad!);\n"
                "  }\n"
                "}\n"
            ),
        },
        # The stamped surface the seven approved apps will get: a top-level
        # capture constant in its own file, tested by the widget that draws.
        "a banner that tests a top-level capture constant from a stamped file": {
            "lib/ads/banner_ad_bar.dart": (
                "import '../core/state/capture.dart';\n"
                "class BannerAdBar {\n"
                "  BannerAd? _ad;\n"
                "  void initState() {\n"
                "    if (captureMode) return;\n"
                "    _ad = BannerAd(adUnitId: unit, size: AdSize.banner,\n"
                "        request: AdRequest(nonPersonalizedAds: true),\n"
                "        listener: BannerAdListener());\n"
                "  }\n"
                "  Widget build(c) {\n"
                "    if (captureMode) return const SizedBox.shrink();\n"
                "    return AdWidget(ad: _ad!);\n"
                "  }\n"
                "}\n"
            ),
            "lib/core/state/capture.dart": (
                "import 'package:flutter/foundation.dart';\n"
                "const bool captureMode =\n"
                "    bool.fromEnvironment('CAPTURE_MODE') && !kReleaseMode;\n"
            ),
        },
        # The fleet's spelling: a const bool declared true, named through a class.
        "a non-personalised request through a const that is true": {
            "lib/ads/banner.dart": (
                "void f() {\n"
                "  const req = AdRequest(nonPersonalizedAds: AdConfig.nonPersonalized);\n"
                "}\n"
            ),
            "lib/ads/ad_config.dart": (
                "class AdConfig {\n"
                "  static const bool nonPersonalized = true;\n"
                "}\n"
            ),
        },
        # A comment naming the constructor is not a banner: comments are stripped.
        "a comment that mentions BannerAd": {
            "lib/ads/notes.dart": (
                "// BannerAd( and AdWidget( are not used in this app\nvoid f() {}\n"
            ),
        },
    }
    for name, extra in passing.items():
        with tempfile.TemporaryDirectory() as tmp:
            tree = os.path.join(tmp, "ok")
            files = dict(CLEAN)
            files.update(extra)
            build_tree(tree, files)
            offenders, _, _ = scan(tree)
            if offenders:
                failures.append(f"a permitted shape was flagged ({name}): {offenders}")

    # The gradle test-id fallback is the fleet's deliberate shape since 21
    # December: reported, never failed, and the note has to say why.
    with tempfile.TemporaryDirectory() as tmp:
        tree = os.path.join(tmp, "fallback")
        files = dict(CLEAN)
        files["android/app/build.gradle.kts"] = (
            "val admobAppId: String = project.findProperty(\"ADMOB_APP_ID_ANDROID\") as String?\n"
            '    ?: "ca-app-pub-3940256099942544~3347511713"\n'
        )
        build_tree(tree, files)
        offenders, notes, _ = scan(tree)
        if offenders:
            failures.append(f"the gradle test-id fallback failed instead of being noted: {offenders}")
        if not any("fallback" in n for n in notes):
            failures.append("the gradle test-id fallback was not reported as a note at all")

    # Audit mode reports the banner rule without failing: that is the mode this
    # lands in, and a mode that failed anyway would make the first day
    # unreadable across half the fleet.
    with tempfile.TemporaryDirectory() as tmp:
        tree = os.path.join(tmp, "audit")
        files = dict(CLEAN)
        files.update(OFFENCES["a banner with no capture test in the file"])
        build_tree(tree, files)
        offenders, _, banner_audit = scan(tree, banner_guard="audit")
        if offenders:
            failures.append(
                f"audit mode failed a banner offence instead of reporting it: {offenders}"
            )
        if not banner_audit:
            failures.append("audit mode did not report a banner offence at all")

    if failures:
        for f in failures:
            print(f"::error::store-compliance self-test failed: {f}")
        print("the guard no longer catches what it exists to catch, or flags what it must not")
        return 1

    print(
        f"store-compliance self-test: {len(OFFENCES)} offence(s) caught, "
        f"{len(passing)} permitted shape(s) pass, a clean tree passes"
    )
    return 0


def main(argv) -> int:
    if "--selftest" in argv:
        return selftest()

    args = [a for a in argv if not a.startswith("-")]
    root = args[0] if args else "."

    if not os.path.isdir(root):
        print(f"::error::store compliance: {root} is not a directory")
        return 1

    if not os.path.exists(os.path.join(root, "pubspec.yaml")):
        print(
            f"store compliance: no pubspec.yaml under {root}; "
            "this is not a Flutter app tree, nothing to scan"
        )
        return 0

    mode = "audit"
    for arg in argv:
        if arg.startswith("--banner-guard="):
            mode = arg.split("=", 1)[1].strip().lower()
    mode = os.environ.get("BANNER_GUARD", mode).strip().lower() or "audit"
    if mode not in ("audit", "block"):
        print(f"::error::store compliance: BANNER_GUARD must be audit or block, not {mode!r}")
        return 1

    offenders, notes, banner_audit = scan(root, banner_guard=mode)
    return report(offenders, notes, banner_audit, mode)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
