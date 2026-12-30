#!/usr/bin/env python3
"""Fail when a release build can put an empty AdMob application id in the manifest.

The crash this gate exists for: an app whose `admobAppId` resolves to an empty
string. That is not "no ads". The Ads SDK declares `MobileAdsInitProvider` in its
own manifest, the provider runs while the process starts, and an empty
application id makes it throw:

  java.lang.RuntimeException: Unable to get provider
  com.google.android.gms.ads.MobileAdsInitProvider:
  java.lang.IllegalStateException: * Invalid application ID.

The app installs, opens and closes, before any Dart runs - the same symptom as
the R8 launch crash of 28 December, from a different cause. Seven apps in this
fleet were proved to die this way on 28 December; 75 repos carry the identical
expression, and 124 more fall back to an empty string in a looser shape.

Two shapes are reported differently on purpose:

  ERROR   the fallback resolves to "" *and* the app rejects Google's test
          publisher prefix. Every repo with this shape that was launched crashed.
  WARN    the fallback resolves to "" without rejecting the test prefix. Some of
          these fail the build instead of crashing (`-PrequireAdmobAppId=true`),
          so they are not all launch crashes, and the count is not yet known.

A tree is clean when its fallback is a value the SDK accepts - Google's test
publisher, which initialises and then shows nothing because the Dart side refuses
to request an ad without real unit ids - or when the manifest itself carries a
literal application id (ca-app-pub-<digits>~<digits>) in the
com.google.android.gms.ads.APPLICATION_ID meta-data, which cannot resolve to
empty at all. That last shape is measured, not skipped: zakatcalculator ships
exactly it, and skipping it left the gate failing a clean app for examining
nothing (2026-12-30). A literal empty value in that meta-data is the crash
itself and is an error. A placeholder or a missing meta-data with no gradle
handling stays a named skip, because this gate cannot see where it resolves.

    python3 .github/scripts/admob_app_id.py .            # judge this checkout
    python3 .github/scripts/admob_app_id.py REPO REPO    # a census
    python3 .github/scripts/admob_app_id.py . --mode=audit
    python3 .github/scripts/admob_app_id.py --selftest
"""
import os
import re
import sys

GATE = "admob-app-id"

GRADLE = ("android/app/build.gradle.kts", "android/app/build.gradle")
ADS = re.compile(r"google_mobile_ads")
# the expression that decides what goes into the manifest placeholder
BLOCK_START = re.compile(r"val\s+admobAppId\b|val\s+proofRequested\b|admobAppId\s*[:=]")
EMPTY_FALLBACK = re.compile(r'\?\:\s*""|else\s*""|\?\:\s*emptyString|:\s*""\s*$', re.M)
TEST_PREFIX = "ca-app-pub-3940256099942544"
REJECTS_TEST = re.compile(r'!\s*it\.startsWith\("ca-app-pub-3940256099942544"\)'
                          r'|!\s*it\.startsWith\("' + TEST_PREFIX + r'"\)')
# the fixed shape: a real id, or the test publisher when there is none
TEST_FALLBACK = re.compile(r'\?\:\s*"' + TEST_PREFIX + r'|admobRealId\s*\?\:\s*"')
PLACEHOLDER = re.compile(r'manifestPlaceholders\[\s*"admobAppId"\s*\]')
WINDOW = 1800
MANIFEST = os.path.join("android", "app", "src", "main", "AndroidManifest.xml")
META_DATA = re.compile(r"<meta-data\b[^>]*>", re.S)
META_VALUE = re.compile(r'android:value\s*=\s*"([^"]*)"')
LITERAL_ID = re.compile(r"^ca-app-pub-\d+~\d+$")


def _read(path):
    try:
        return open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return ""


def admob_window(text):
    """The slice of gradle that decides the AdMob app id, or None."""
    m = BLOCK_START.search(text)
    if not m:
        return None
    return text[m.start():m.start() + WINDOW]


def manifest_app_id(root):
    """The literal APPLICATION_ID meta-data value in the manifest, or None
    when the meta-data is absent. Attribute order does not matter."""
    text = _read(os.path.join(root, MANIFEST))
    for tag in META_DATA.findall(text):
        if "com.google.android.gms.ads.APPLICATION_ID" not in tag:
            continue
        m = META_VALUE.search(tag)
        return m.group(1) if m else ""
    return None


def scan_repo(root):
    name = os.path.basename(os.path.abspath(root))
    res = {"repo": name, "findings": [], "skip": None, "admob": False}
    gradle_path = next((os.path.join(root, p) for p in GRADLE
                        if os.path.isfile(os.path.join(root, p))), None)
    if gradle_path is None:
        res["skip"] = "no android/app gradle module"
        return res
    pubspec = _read(os.path.join(root, "pubspec.yaml")) + _read(os.path.join(root, "pubspec.lock"))
    if not ADS.search(pubspec):
        res["skip"] = "does not depend on google_mobile_ads"
        return res
    text = _read(gradle_path)
    window = admob_window(text)
    if window is None:
        # No gradle expression decides the id. The manifest may still carry
        # it literally, which is the one shape that cannot resolve to empty.
        literal = manifest_app_id(root)
        if literal is not None and LITERAL_ID.match(literal):
            res["admob"] = True
            return res  # measured: a real id in the manifest, clean
        if literal == "":
            res["admob"] = True
            res["findings"].append((
                "error", "EMPTY_ID_IN_RELEASE", MANIFEST,
                "the APPLICATION_ID meta-data in the manifest is empty - an empty id makes "
                "MobileAdsInitProvider throw at process start, so the app installs, opens "
                "and closes"))
            return res
        res["skip"] = "no AdMob app id handling in gradle"
        return res
    res["admob"] = True
    where = "android/app/%s" % os.path.basename(gradle_path)
    empty = EMPTY_FALLBACK.search(window) is not None
    rejects = REJECTS_TEST.search(window) is not None
    carries_test = TEST_PREFIX in window
    # Order matters: the shape that crashed carries both the test prefix (inside
    # the takeIf that rejects it) and an empty fallback, so the empty fallback is
    # judged before the presence of a test id anywhere in the block.
    if not empty and carries_test:
        return res  # real id, else a value the SDK accepts: the process can start
    if not empty:
        res["skip"] = "AdMob app id handling in a shape this gate does not classify"
        return res
    if rejects:
        res["findings"].append((
            "error", "EMPTY_ID_IN_RELEASE", where,
            "the AdMob application id resolves to an empty string when no real id is supplied, "
            "and the app rejects Google's test publisher - an empty id makes MobileAdsInitProvider "
            "throw at process start, so the app installs, opens and closes; fall back to a value "
            "the SDK accepts and let the Dart side refuse to request an ad"))
    else:
        res["findings"].append((
            "warning", "EMPTY_FALLBACK", where,
            "the AdMob application id can resolve to an empty string; if this app is ever built "
            "without one, MobileAdsInitProvider throws at process start"))
    return res


def note_not_measurable(gate, subject, what, why):
    try:
        with open(os.environ.get("GATE_NOT_MEASURED", ".gate-not-measured.txt"), "a",
                  encoding="utf-8") as fh:
            fh.write("%s\t%s\t%s\t%s\n" % (gate, subject, what, why))
    except OSError:
        pass


def report(results, mode, named=False, annotate=True):
    errors = warns = skips = measured = admob = 0
    for r in results:
        if r["skip"]:
            skips += 1
            print("skip  %-40s %s" % (r["repo"], r["skip"]))
            if annotate:
                note_not_measurable(GATE, r["repo"], r["skip"],
                                    "reads android/app gradle and pubspec")
            continue
        measured += 1
        admob += 1 if r["admob"] else 0
        for sev, code, where, msg in r["findings"]:
            if sev == "error":
                errors += 1
                level = "error" if mode == "block" else "warning"
            else:
                warns += 1
                level = "warning"
            if named:
                msg = "[%s] %s" % (r["repo"], msg)
            if annotate:
                print("::%s file=%s::%s %s - %s" % (level, where, GATE, code, msg))
            else:
                print("expected red (self-test): %s %s - %s" % (GATE, code, msg))
    print("%s: %d repo(s) examined, %d with an AdMob app id, %d skipped (named above) - "
          "%d defect(s), %d advisory" % (GATE, len(results), admob, skips, errors, warns))
    if measured == 0:
        print("%s: no app module with google_mobile_ads was examined at all, so a clean result "
              "here would mean nothing" % GATE)
        return 1
    if errors and mode == "block":
        return 1
    return 0


CRASHING = """val admobAppId: String =
    (System.getenv("ADMOB_APP_ID_ANDROID")
        ?: (project.findProperty("ADMOB_APP_ID_ANDROID") as String?))
        ?.trim()
        ?.takeIf { it.startsWith("ca-app-pub-") && !it.startsWith("ca-app-pub-3940256099942544") }
        ?: ""
"""
LOOSE = """val admobAppId: String =
    (System.getenv("ADMOB_APP_ID_ANDROID")
        ?: (project.findProperty("ADMOB_APP_ID_ANDROID") as String?))
        ?.trim()
        ?: ""
"""
RUNBLOCK = """val admobAppId: String =
    (System.getenv("ADMOB_APP_ID_ANDROID")
        ?: (project.findProperty("ADMOB_APP_ID_ANDROID") as String?))
        ?.trim()
        ?.takeIf { it.startsWith("ca-app-pub-") && !it.startsWith("ca-app-pub-3940256099942544") }
        ?: run {
                "ca-app-pub-3940256099942544~3347511713"
            }
"""
FIXED = """val admobRealId: String? =
    (System.getenv("ADMOB_APP_ID_ANDROID")
        ?: (project.findProperty("ADMOB_APP_ID_ANDROID") as String?))
        ?.trim()
        ?.takeIf { it.startsWith("ca-app-pub-") && !it.startsWith("ca-app-pub-3940256099942544") }
val admobAppId: String = admobRealId ?: "ca-app-pub-3940256099942544~3347511713"
"""


def make_tree(tmp, name, gradle, ads=True, manifest_id=None):
    root = os.path.join(tmp, name)
    os.makedirs(os.path.join(root, "android", "app"), exist_ok=True)
    open(os.path.join(root, "android", "app", "build.gradle.kts"), "w").write(
        gradle + '\nandroid { defaultConfig { manifestPlaceholders["admobAppId"] = admobAppId } }\n')
    open(os.path.join(root, "pubspec.yaml"), "w").write(
        "dependencies:\n  flutter:\n    sdk: flutter\n"
        + ("  google_mobile_ads: ^9.2.0\n" if ads else ""))
    if manifest_id is not None:
        mdir = os.path.join(root, "android", "app", "src", "main")
        os.makedirs(mdir, exist_ok=True)
        open(os.path.join(mdir, "AndroidManifest.xml"), "w").write(
            '<manifest><application>'
            '<meta-data android:name="com.google.android.gms.ads.APPLICATION_ID"'
            ' android:value="%s"/></application></manifest>\n' % manifest_id)
    return root


def selftest():
    import tempfile
    fails = []
    tmp = tempfile.mkdtemp()

    def expect(label, cond, detail=""):
        if not cond:
            fails.append("%s%s" % (label, ": " + detail if detail else ""))

    def codes(r):
        return [f[1] for f in r["findings"]]

    crashing = scan_repo(make_tree(tmp, "crashing", CRASHING))
    expect("the expression that crashed seven apps is an error",
           "EMPTY_ID_IN_RELEASE" in codes(crashing), str(codes(crashing)))
    expect("and it is not also reported as the loose shape",
           "EMPTY_FALLBACK" not in codes(crashing), str(codes(crashing)))

    loose = scan_repo(make_tree(tmp, "loose", LOOSE))
    expect("an empty fallback without the test-prefix rejection is a warning",
           codes(loose) == ["EMPTY_FALLBACK"], str(codes(loose)))

    fixed = scan_repo(make_tree(tmp, "fixed", FIXED))
    expect("the fixed shape is clean", not fixed["findings"] and fixed["skip"] is None,
           str(fixed["findings"]) + str(fixed["skip"]))

    runblock = scan_repo(make_tree(tmp, "runblock", RUNBLOCK))
    expect("a fallback inside a run block that yields the test publisher is clean",
           not runblock["findings"] and runblock["skip"] is None,
           str(runblock["findings"]) + str(runblock["skip"]))

    no_ads = scan_repo(make_tree(tmp, "no_ads", CRASHING, ads=False))
    expect("an app without google_mobile_ads is a named skip", no_ads["skip"] is not None,
           str(no_ads))

    empty_tree = os.path.join(tmp, "empty_tree")
    os.makedirs(empty_tree, exist_ok=True)
    expect("a repo with no android module is a named skip",
           scan_repo(empty_tree)["skip"] is not None)

    literal = scan_repo(make_tree(
        tmp, "literal_manifest", "",
        manifest_id="ca-app-pub-1953373847953177~2817400171"))
    expect("a literal real id in the manifest is clean and measured",
           not literal["findings"] and literal["skip"] is None and literal["admob"],
           str(literal))

    literal_empty = scan_repo(make_tree(
        tmp, "literal_empty_manifest", "", manifest_id=""))
    expect("a literal empty id in the manifest is an error",
           "EMPTY_ID_IN_RELEASE" in codes(literal_empty), str(literal_empty))

    # the loose shape must not fail the build in block mode, the crashing one must
    if report([loose], "block", annotate=False) != 0:
        fails.append("the loose shape failed a blocking run; it is a warning until its count is known")
    if report([crashing], "block", annotate=False) == 0:
        fails.append("the crashing shape passed a blocking run")

    if fails:
        for f in fails:
            print("selftest FAIL: %s" % f)
        return 1
    print("%s selftest: 9 case(s) pass - the crashing shape is an error, the loose shape is a "
          "warning, the fixed shape and the run-block fallback are clean, no ads and no android "
          "module are named skips, a literal real id in the manifest is clean and measured, a "
          "literal empty id there is an error, and only the crashing shape fails a blocking run"
          % GATE)
    return 0


def main(argv):
    mode = "block"
    paths = []
    for a in argv[1:]:
        if a == "--selftest":
            return selftest()
        if a.startswith("--mode="):
            mode = a.split("=", 1)[1]
            if mode not in ("audit", "block"):
                print("%s: --mode is audit or block" % GATE)
                return 2
            continue
        paths.append(a)
    if not paths:
        paths = ["."]
    results = [scan_repo(p) for p in paths]
    return report(results, mode, named=len(results) > 1)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
