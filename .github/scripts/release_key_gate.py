#!/usr/bin/env python3
"""Fail when a workflow that ships a release builds without the signing key.

The companion of signing_guard.py, and the other half of the same defect. That
gate asks the tree whether the release build type falls back to the debug key;
this one asks the workflow whether the keystore is written before the build that
uses it. An app whose release block falls back to debug AND whose shipping
workflow injects no key is the one that can put a debug-signed artifact on a
store: the build succeeds, the artifact is signed with the debug certificate,
and nothing says so until upload.

What counts as shipping: a step that uploads to Play (androidpublisher,
fastlane supply, a play_*.py call, an upload-google-play action), or a call to
the shared release lane, which uploads. A workflow that builds
`flutter build apk --release` and keeps the APK as an artifact or sends it to
Telegram is a test build: a debug-signed release-mode APK is what those are for,
and it is reported as a note, never failed.

For a shipping workflow, either shape is clean:
  - it calls RoidNet-Ai/roidnet-workflows/.github/workflows/flutter-android-release.yml,
    which writes android/key.properties itself before it builds, or
  - it carries the step itself: a line that writes android/key.properties, above
    the first release build in the same file.

    python3 .github/scripts/release_key_gate.py .            # judge this checkout
    python3 .github/scripts/release_key_gate.py REPO REPO    # a census
    python3 .github/scripts/release_key_gate.py . --mode=audit
    python3 .github/scripts/release_key_gate.py --selftest

It counts what it examined: repos, workflow files, shipping workflows, and the
build steps in them. A repo with no .github/workflows, or with no workflow that
builds a release at all, is a named skip that the run summary counts, and a run
that examines no shipping workflow exits 1 rather than reporting a pass over
nothing.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import signing_guard  # noqa: E402  - one definition of "release falls back to debug"

GATE = "release-key"

SHARED = re.compile(r"RoidNet-Ai/roidnet-workflows/\.github/workflows/"
                    r"flutter-android-release\.yml")
BUILD = re.compile(r"flutter\s+build\s+(?:apk|appbundle)\b[^\n]*\brelease\b"
                   r"|bundleRelease|assembleRelease")
# A write, not a mention: a file that merely names android/key.properties in a
# comment or an env block has not signed anything. This is a redirection or a
# tee into that path, which is what the release lane and the Prepare steps do.
KEY_WRITE = re.compile(r"(?:>>?|\btee\b)[^\n]*android/key\.properties")
SHIP = re.compile(r"androidpublisher|fastlane\s+supply|upload-google-play"
                  r"|play_[a-z_]+\.py|/edits/|tracks/|google-play|r0adkll", re.I)
SKIP_DIRS = {".git", ".shared-guard", "build", ".dart_tool"}


def line_of(text, index):
    return text.count("\n", 0, index) + 1


def workflow_files(root):
    d = os.path.join(root, ".github", "workflows")
    if not os.path.isdir(d):
        return None
    return [os.path.join(d, f) for f in sorted(os.listdir(d))
            if f.endswith((".yml", ".yaml"))]


def release_fallback(root):
    """What signing_guard says about this tree's release block: (falls_back, state)."""
    for cand in ("android/app/build.gradle.kts", "android/app/build.gradle"):
        p = os.path.join(root, cand)
        if os.path.isfile(p):
            text = open(p, encoding="utf-8", errors="replace").read()
            state, _line, _detail = signing_guard.analyse_release(text)
            return state in ("CONDITIONAL", "DEBUG_ONLY", "NO_SIGNING_CONFIG",
                             "RELEASE_UNSIGNED"), state
    return False, "NO_GRADLE"


def scan_repo(root):
    name = os.path.basename(os.path.abspath(root))
    res = {"repo": name, "findings": [], "skip": None, "workflows": 0,
           "shipping": 0, "builds": 0, "files": 0}
    files = workflow_files(root)
    if files is None:
        res["skip"] = "no .github/workflows directory"
        return res
    falls_back, state = release_fallback(root)
    res["state"] = state
    res["falls_back"] = falls_back

    for path in files:
        rel = os.path.relpath(path, root)
        text = open(path, encoding="utf-8", errors="replace").read()
        res["files"] += 1
        res["workflows"] += 1
        builds = list(BUILD.finditer(text))
        shared = bool(SHARED.search(text))
        if not builds and not shared:
            continue
        res["builds"] += len(builds) or 1
        ships = shared or bool(SHIP.search(text))
        key = KEY_WRITE.search(text)
        if ships:
            res["shipping"] += 1
        if shared:
            continue  # the shared lane writes the key itself, before it builds
        if ships and key and builds and line_of(text, key.start()) > line_of(text, builds[0].start()):
            res["findings"].append((
                "error", "KEY_WRITTEN_AFTER_BUILD", "%s:%d" % (rel, line_of(text, key.start())),
                "android/key.properties is written at line %d, after the release build at line %d, "
                "so the build signs before the key exists"
                % (line_of(text, key.start()), line_of(text, builds[0].start()))))
            continue
        if key:
            continue  # the key is written above the build
        if ships:
            where = "%s:%d" % (rel, line_of(text, builds[0].start()) if builds else 1)
            if falls_back:
                res["findings"].append((
                    "error", "SHIPS_WITHOUT_KEY", where,
                    "this workflow ships a release and never writes android/key.properties, and "
                    "the release build type falls back to the debug key when it is absent, so this "
                    "can upload a debug-signed artifact"))
            else:
                res["findings"].append((
                    "error", "SHIPS_WITHOUT_KEY", where,
                    "this workflow ships a release and never writes android/key.properties, so the "
                    "build has no signing key"))
        else:
            where = "%s:%d" % (rel, line_of(text, builds[0].start()) if builds else 1)
            res["findings"].append((
                "note", "TEST_BUILD_NO_KEY", where,
                "builds a release-mode artifact for testing without the key: signed with the debug "
                "certificate by design, and this workflow does not ship"))
    if res["builds"] == 0 and res["shipping"] == 0:
        res["skip"] = "no workflow builds a release"
    return res


def note_not_measurable(gate, subject, what, why):
    try:
        with open(os.environ.get("GATE_NOT_MEASURED", ".gate-not-measured.txt"), "a",
                  encoding="utf-8") as fh:
            fh.write("%s\t%s\t%s\t%s\n" % (gate, subject, what, why))
    except OSError:
        pass


# annotate=False is the self-test path: an expected red is a fact about the
# fixture, not something a person has to act on. Printing it through the
# annotation stream made a passing self-test indistinguishable from a real
# failure in the Actions log, and on 26 December that produced a wrong defect
# count in a census taken from those logs. Expected reds go to stdout; the
# annotation stream stays for findings a reader has to act on.
def report(results, mode, named=False, annotate=True):
    errors = warns = notes = skips = measured = shipping = builds = files = 0
    for r in results:
        files += r["files"]
        builds += r["builds"]
        if r["skip"]:
            skips += 1
            print("skip  %-40s %s" % (r["repo"], r["skip"]))
            if annotate:
                note_not_measurable(GATE, r["repo"], r["skip"],
                                    "reads .github/workflows for a release build and the step "
                                    "that writes android/key.properties")
            continue
        measured += 1
        shipping += r["shipping"]
        for sev, code, where, msg in r["findings"]:
            if sev == "error":
                errors += 1
                level = "error" if mode == "block" else "warning"
            elif sev == "warning":
                warns += 1
                level = "warning"
            else:
                notes += 1
                level = "notice"
            if named:
                msg = "[%s] %s" % (r["repo"], msg)
            if annotate:
                print("::%s file=%s::%s %s - %s" % (level, where, GATE, code, msg))
            else:
                print("expected red (self-test): %s %s - %s" % (GATE, code, msg))
    print("%s: %d repo(s) examined, %d workflow file(s) and %d release build step(s) read - "
          "%d repo(s) with a workflow to judge, %d shipping workflow(s), %d skipped (named above), "
          "%d defect(s), %d advisory, %d note(s)"
          % (GATE, len(results), files, builds, measured, shipping, skips, errors, warns, notes))
    if measured == 0:
        print("%s: no release workflow was examined at all, so a clean result here would mean "
              "nothing" % GATE)
        return 1
    if errors and mode == "block":
        return 1
    return 0


# --- self-test -------------------------------------------------------------

PREPARE = """      - name: Prepare Android Signing
        run: |
          echo "storePassword=x" > android/key.properties
          echo "${{ secrets.KEYSTORE_BASE64 }}" | base64 --decode > android/app/upload-key.jks
"""

WF_SHIP_NO_KEY = """name: Play upload
on: {workflow_dispatch: {}}
jobs:
  ship:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: flutter build appbundle --release
      - run: python3 tools/play_upload.py --track internal
"""

WF_SHIP_KEY = WF_SHIP_NO_KEY.replace(
    "      - run: flutter build appbundle --release",
    PREPARE + "      - run: flutter build appbundle --release")

WF_KEY_AFTER = """name: Play upload
on: {workflow_dispatch: {}}
jobs:
  ship:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: flutter build appbundle --release
      - run: echo "storePassword=x" > android/key.properties
      - run: python3 tools/play_upload.py --track internal
"""

WF_SHARED = """name: Release
on: {workflow_dispatch: {}}
jobs:
  release:
    uses: RoidNet-Ai/roidnet-workflows/.github/workflows/flutter-android-release.yml@main
    secrets: inherit
"""

WF_TEST = """name: Smoke release
on: {push: {branches: [main]}}
jobs:
  smoke:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: flutter build apk --release
      - uses: actions/upload-artifact@v4
        with: {name: apk, path: build/app/outputs/**}
"""

GRADLE_FALLBACK = signing_guard.GRADLE_OK
GRADLE_HARD = signing_guard.GRADLE_OK.replace(
    """            signingConfig = if (keystorePropertiesFile.exists()) {
                signingConfigs.getByName("release")
            } else {
                signingConfigs.getByName("debug")
            }""",
    """            signingConfig = signingConfigs.getByName("release")""")


def make_tree(tmp, name, workflows, gradle=GRADLE_FALLBACK):
    root = os.path.join(tmp, name)
    wf = os.path.join(root, ".github", "workflows")
    os.makedirs(wf, exist_ok=True)
    if gradle is not None:
        os.makedirs(os.path.join(root, "android", "app"), exist_ok=True)
        open(os.path.join(root, "android", "app", "build.gradle.kts"), "w").write(gradle)
    for fname, body in workflows.items():
        open(os.path.join(wf, fname), "w").write(body)
    return root


def selftest():
    import tempfile
    fails = []
    tmp = tempfile.mkdtemp()
    os.chdir(tmp)

    def expect(label, cond, detail=""):
        if not cond:
            fails.append("%s%s" % (label, ": " + detail if detail else ""))

    def codes(r):
        return [f[1] for f in r["findings"]]

    red = scan_repo(make_tree(tmp, "red", {"play.yml": WF_SHIP_NO_KEY}))
    expect("a shipping workflow with no key goes red", "SHIPS_WITHOUT_KEY" in codes(red),
           str(codes(red)))
    where = [f[2] for f in red["findings"] if f[1] == "SHIPS_WITHOUT_KEY"]
    expect("the finding names the workflow and the build line",
           bool(where) and where[0].endswith("play.yml:8"), str(where))

    ok = scan_repo(make_tree(tmp, "ok", {"play.yml": WF_SHIP_KEY}))
    expect("a shipping workflow that writes the key above the build passes", not ok["findings"],
           str(ok["findings"]))

    late = scan_repo(make_tree(tmp, "late", {"play.yml": WF_KEY_AFTER}))
    expect("a key written after the build goes red", "KEY_WRITTEN_AFTER_BUILD" in codes(late),
           str(codes(late)))

    shared = scan_repo(make_tree(tmp, "shared", {"release.yml": WF_SHARED}))
    expect("a call to the shared release lane passes", not shared["findings"],
           str(shared["findings"]))
    expect("the shared call is counted as a shipping workflow", shared["shipping"] == 1,
           str(shared["shipping"]))

    test = scan_repo(make_tree(tmp, "test", {"smoke.yml": WF_TEST}))
    expect("a test build with no key is a note, not a defect",
           codes(test) == ["TEST_BUILD_NO_KEY"], str(codes(test)))

    hard = scan_repo(make_tree(tmp, "hard", {"play.yml": WF_SHIP_NO_KEY}, gradle=GRADLE_HARD))
    expect("a shipping workflow with no key goes red even when the gradle has no fallback",
           "SHIPS_WITHOUT_KEY" in codes(hard), str(codes(hard)))
    expect("and the message says the build has no key rather than that it falls back",
           any("has no signing key" in f[3] for f in hard["findings"]), str(hard["findings"]))

    empty = scan_repo(make_tree(tmp, "empty", {}))
    expect("a repo with no release workflow is a named skip", empty["skip"] is not None, str(empty))

    no_wf_root = os.path.join(tmp, "noworkflows")
    os.makedirs(os.path.join(no_wf_root, "lib"))
    no_wf = scan_repo(no_wf_root)
    expect("a repo with no .github/workflows is a named skip", no_wf["skip"] is not None, str(no_wf))

    expect("a run that examined no release workflow exits 1",
           report([empty], "block", annotate=False) == 1)
    expect("a skip beside a measured repo is not a failure",
           report([empty, ok], "block", annotate=False) == 0)
    expect("a defect fails the run", report([ok, red], "block", annotate=False) == 1)
    expect("audit mode reports the same defect without failing",
           report([ok, red], "audit", annotate=False) == 0)

    if fails:
        for f in fails:
            print("::error::release-key selftest failed: %s" % f)
        return 1
    print("release-key self-test: a shipping workflow with no key, and a key written after the "
          "build, both go red naming the file and line; the shared lane, a Prepare step above the "
          "build and a test build pass; a repo with no workflow and a run over nothing behave")
    return 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    mode = "block"
    roots = []
    for a in argv[1:]:
        if a.startswith("--mode="):
            mode = a.split("=", 1)[1]
        elif not a.startswith("-"):
            roots.append(a)
    if not roots:
        roots = ["."]
    return report([scan_repo(r) for r in roots], mode, named=(roots != ["."]))


if __name__ == "__main__":
    sys.exit(main(sys.argv))
