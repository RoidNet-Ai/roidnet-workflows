#!/usr/bin/env python3
"""Fail when a release build shrinks and R8 is free to strip WorkManager's database.

The launch crash this gate exists for: google_mobile_ads pulls play-services-ads,
which asks for androidx.work:work-runtime 2.7.0 and Room 2.2.5. R8 keeps
WorkDatabase_Impl the class but not its members, and Room creates that class by
reflection through its no-argument constructor, so the app dies while the process
starts - inside androidx.startup.InitializationProvider, before any Dart code runs.
Nothing in Dart can catch it, and it looks like "the app opens and closes".

  java.lang.RuntimeException: Unable to get provider
  androidx.startup.InitializationProvider: ... Failed to create an instance of
  androidx.work.impl.WorkDatabase

A tree is clean when its release build does not shrink, or when a file the release
block names carries a keep that covers WorkDatabase_Impl's no-argument constructor
(the exact `-keep class androidx.work.impl.WorkDatabase_Impl { <init>(); }`, a broader
`-keep class androidx.work.** { *; }`, or a RoomDatabase subclass keep), or when
android/gradle.properties sets android.enableR8.fullMode=false, which keeps
the constructor without any rule. That last one is noted rather than passed
silently: it is a whole-tree trade, and a reader should see it was relied on.

The release block is parsed by signing_guard.block_at, so there is one definition
of where that block is, not two.

    python3 .github/scripts/proguard_keep.py .            # judge this checkout
    python3 .github/scripts/proguard_keep.py REPO REPO    # a census
    python3 .github/scripts/proguard_keep.py . --mode=audit
    python3 .github/scripts/proguard_keep.py --selftest

It counts what it examined: repos, app modules, shrinking releases, proguard files
read. A repo with no android/app module, no google_mobile_ads, or no release block
is a named skip, and a run that examines no shrinking release exits 1 rather than
reporting a pass over nothing.
"""
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import signing_guard  # noqa: E402  - one definition of where the release block is

GATE = "proguard-keep"

# A keep covers the constructor when it names WorkDatabase_Impl itself, a
# package wildcard that contains it (androidx.work.** / androidx.work.impl.**),
# or every RoomDatabase subclass, and keeps <init>() or all members (*).
KEEP = re.compile(
    r"-keep\s+class\s+(?:androidx\.work\.(?:\*\*|impl\.(?:\*\*|WorkDatabase_Impl))"
    r"|\*\s+extends\s+androidx\.room\.RoomDatabase)\s*\{[^}]*"
    r"(?:<init>\s*\(\s*\)|\*)")
NAMED_CALL = re.compile(r"proguardFiles?\b")
QUOTED = re.compile(r"[\"']([^\"']+)[\"']")
MINIFY_ON = re.compile(r"isMinifyEnabled\s*=\s*true|minifyEnabled\s+true"
                       r"|isShrinkResources\s*=\s*true|shrinkResources\s+true")
MINIFY_OFF = re.compile(r"isMinifyEnabled\s*=\s*false|minifyEnabled\s+false")
AGP_LINE = re.compile(r"com\.android\.(?:application|library)")
AGP_VERSION = re.compile(r"(\d+)\.(\d+)")
FULL_MODE_OFF = re.compile(r"android\.enableR8\.fullMode\s*=\s*false")
ADS = re.compile(r"google_mobile_ads")
GRADLE = ("android/app/build.gradle.kts", "android/app/build.gradle")


def _read(path):
    try:
        return open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return ""


def release_block(text):
    """(body, line) of the release build type, or (None, None)."""
    m = re.search(r"\bbuildTypes\s*\{", text)
    if not m:
        return None, None
    span = signing_guard.block_at(text, m.start())
    body = text[span[0]:span[1] + 1]
    rm = re.search(r"\brelease\s*\{", body)
    if not rm:
        return None, None
    rspan = signing_guard.block_at(body, rm.start())
    return body[rspan[0]:rspan[1] + 1], signing_guard.line_of(text, span[0] + rspan[0])


def agp_major(root):
    """The AGP major version this tree builds with, or None when it is not stated."""
    for rel in ("android/settings.gradle.kts", "android/settings.gradle",
                "android/build.gradle.kts", "android/build.gradle",
                "android/gradle/libs.versions.toml"):
        text = _read(os.path.join(root, rel))
        for line in text.splitlines():
            if not AGP_LINE.search(line):
                continue
            m = AGP_VERSION.search(line)
            if m:
                return int(m.group(1))
    return None


def named_proguard_files(root, body):
    """Every file the release block names, resolved, whether or not it exists.

    The call is read with balanced parentheses: the common Kotlin shape
    proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"),
                  "proguard-rules.pro")
    has a nested call before the app's own file, and a [^)]* capture stops at
    the nested closing parenthesis and never sees "proguard-rules.pro" - which
    is how zakatcalculator, whose keep file was named and correct, was
    reported as naming no proguard file at all (2026-12-30)."""
    out = []
    for m in NAMED_CALL.finditer(body):
        rest = body[m.end():]
        stripped = rest.lstrip()
        if stripped.startswith("("):
            start = m.end() + (len(rest) - len(stripped))
            depth = 0
            quote = None
            end = len(body)
            for i in range(start, len(body)):
                c = body[i]
                if quote:
                    if c == quote:
                        quote = None
                elif c in "\"'":
                    quote = c
                elif c == "(":
                    depth += 1
                elif c == ")":
                    depth -= 1
                    if depth == 0:
                        end = i
                        break
            chunk = body[start:end]
        else:
            # Groovy shape without parentheses: proguardFiles 'a.pro', 'b.pro'
            chunk = rest.splitlines()[0] if rest else ""
        for name in QUOTED.findall(chunk):
            if name.startswith("proguard-android"):
                continue  # the SDK's own defaults, not a place this app can add a rule
            path = os.path.join(root, "android", "app", name)
            if path not in out:
                out.append(path)
    return out


def scan_repo(root):
    name = os.path.basename(os.path.abspath(root))
    res = {"repo": name, "findings": [], "skip": None, "files": 0,
           "shrinking": 0, "modules": 0}
    gradle_path = next((os.path.join(root, p) for p in GRADLE
                        if os.path.isfile(os.path.join(root, p))), None)
    if gradle_path is None:
        res["skip"] = "no android/app gradle module"
        return res
    res["modules"] = 1
    if not ADS.search(_read(os.path.join(root, "pubspec.yaml"))
                      + _read(os.path.join(root, "pubspec.lock"))):
        res["skip"] = "does not depend on google_mobile_ads"
        return res
    text = _read(gradle_path)
    body, line = release_block(text)
    if body is None:
        res["skip"] = "no release build type"
        return res
    if FULL_MODE_OFF.search(_read(os.path.join(root, "android", "gradle.properties"))):
        res["findings"].append((
            "note", "FULL_MODE_OFF", "android/gradle.properties",
            "android.enableR8.fullMode=false keeps WorkDatabase_Impl's constructor without a rule; "
            "the crash cannot happen here, and this tree relies on that rather than on a keep line"))
        return res
    major = agp_major(root)
    shrinks = bool(MINIFY_ON.search(body)) or (major is not None and major >= 9)
    if MINIFY_OFF.search(body) and major is not None and major < 9:
        res["findings"].append((
            "note", "NO_SHRINKING", "android/app/%s:%d" % (os.path.basename(gradle_path), line),
            "the release block turns shrinking off, so R8 strips no constructor"))
        return res
    if not shrinks:
        res["skip"] = "release block neither sets shrinking nor states AGP 9"
        return res
    res["shrinking"] = 1
    files = named_proguard_files(root, body)
    res["files"] = len(files)
    for path in files:
        if KEEP.search(_read(path)):
            return res
    where = "android/app/%s:%d" % (os.path.basename(gradle_path), line)
    if not files:
        msg = ("the release build shrinks and names no proguard file at all, so nothing keeps "
               "androidx.work.impl.WorkDatabase_Impl's no-argument constructor: this app dies at "
               "startup in InitializationProvider once google_mobile_ads is in it")
    else:
        msg = ("the release build shrinks and none of the files it names (%s) carries a keep "
               "covering androidx.work.impl.WorkDatabase_Impl's no-argument constructor "
               "(-keep class androidx.work.impl.WorkDatabase_Impl { <init>(); } or broader), "
               "so this app dies at startup in InitializationProvider"
               % ", ".join(os.path.basename(p) for p in files))
    res["findings"].append(("error", "SHRINKS_WITHOUT_KEEP", where, msg))
    return res


def note_not_measurable(gate, subject, what, why):
    try:
        with open(os.environ.get("GATE_NOT_MEASURED", ".gate-not-measured.txt"), "a",
                  encoding="utf-8") as fh:
            fh.write("%s\t%s\t%s\t%s\n" % (gate, subject, what, why))
    except OSError:
        pass


def report(results, mode, named=False, annotate=True):
    errors = warns = notes = skips = measured = shrinking = files = 0
    for r in results:
        files += r["files"]
        if r["skip"]:
            skips += 1
            print("skip  %-40s %s" % (r["repo"], r["skip"]))
            if annotate:
                note_not_measurable(GATE, r["repo"], r["skip"],
                                    "reads android/app gradle, pubspec and gradle.properties")
            continue
        measured += 1
        shrinking += r["shrinking"]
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
    print("%s: %d repo(s) examined, %d app module(s), %d shrinking release(s), %d proguard file(s) "
          "read - %d skipped (named above), %d defect(s), %d advisory, %d note(s)"
          % (GATE, len(results), sum(r["modules"] for r in results), shrinking, files,
             skips, errors, warns, notes))
    if measured == 0:
        print("%s: no app module with a release build was examined at all, so a clean result here "
              "would mean nothing" % GATE)
        return 1
    if errors and mode == "block":
        return 1
    return 0


GRADLE_SHRINK_NO_KEEP = """android {
    buildTypes {
        release {
            isMinifyEnabled = true
        }
    }
}
"""
GRADLE_SHRINK_WITH_KEEP = """android {
    buildTypes {
        release {
            isMinifyEnabled = true
            proguardFile("proguard-rules.pro")
        }
    }
}
"""
GRADLE_AGP9_NAMED_EMPTY = """android {
    buildTypes {
        release {
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "custom.pro")
        }
    }
}
"""
# The zakatcalculator shape (2026-12-30): Kotlin DSL, nested
# getDefaultProguardFile(...) first, the app's file on the next line, and a
# package-wide keep instead of the exact class line.
GRADLE_KOTLIN_MULTILINE = """android {
    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }
}
"""


def make_tree(tmp, name, gradle, proguard=None, props="", ads=True, agp=None):
    root = os.path.join(tmp, name)
    os.makedirs(os.path.join(root, "android", "app"), exist_ok=True)
    open(os.path.join(root, "android", "app", "build.gradle.kts"), "w").write(gradle)
    if agp:
        open(os.path.join(root, "android", "settings.gradle.kts"), "w").write(
            'plugins {\n    id("com.android.application") version "%s" apply false\n}\n' % agp)
    open(os.path.join(root, "android", "gradle.properties"), "w").write(props)
    open(os.path.join(root, "pubspec.yaml"), "w").write(
        "dependencies:\n  flutter:\n    sdk: flutter\n"
        + ("  google_mobile_ads: ^9.2.0\n" if ads else ""))
    if proguard is not None:
        open(os.path.join(root, "android", "app", "proguard-rules.pro"), "w").write(proguard)
    return root


def selftest():
    fails = []
    tmp = tempfile.mkdtemp()

    def expect(label, cond, detail=""):
        if not cond:
            fails.append("%s%s" % (label, ": " + detail if detail else ""))

    def codes(r):
        return [f[1] for f in r["findings"]]

    no_keep = scan_repo(make_tree(tmp, "no_keep", GRADLE_SHRINK_NO_KEEP))
    expect("a shrinking release with no keep line is red",
           "SHRINKS_WITHOUT_KEEP" in codes(no_keep), str(codes(no_keep)))

    with_keep = scan_repo(make_tree(
        tmp, "with_keep", GRADLE_SHRINK_WITH_KEEP,
        "-keep class androidx.work.impl.WorkDatabase_Impl { <init>(); }\n"))
    expect("a shrinking release whose named file carries the keep line is clean",
           not [f for f in with_keep["findings"] if f[0] == "error"], str(with_keep["findings"]))

    named = scan_repo(make_tree(tmp, "named", GRADLE_AGP9_NAMED_EMPTY, "nothing here\n",
                                agp="9.3.1"))
    expect("AGP 9 shrinks by default, and a named file without the keep line is red",
           "SHRINKS_WITHOUT_KEEP" in codes(named), str(codes(named)))

    exempt = scan_repo(make_tree(tmp, "exempt", GRADLE_SHRINK_NO_KEEP,
                                 props="android.enableR8.fullMode=false\n"))
    expect("full mode off is a note, not a pass over nothing",
           "FULL_MODE_OFF" in codes(exempt) and not [f for f in exempt["findings"] if f[0] == "error"],
           str(codes(exempt)))

    no_ads = scan_repo(make_tree(tmp, "no_ads", GRADLE_SHRINK_NO_KEEP, ads=False))
    expect("an app without google_mobile_ads is a named skip",
           no_ads["skip"] is not None, str(no_ads))

    kotlin = scan_repo(make_tree(
        tmp, "kotlin_multiline", GRADLE_KOTLIN_MULTILINE,
        "-keep class androidx.work.** { *; }\n"
        "-keep class * extends androidx.room.RoomDatabase { <init>(); }\n"))
    expect("the Kotlin multiline shape with a package-wide keep is clean and measured",
           not [f for f in kotlin["findings"] if f[0] == "error"] and kotlin["files"] == 1,
           str(kotlin["findings"]) + " files=%s" % kotlin["files"])

    kotlin_no_keep = scan_repo(make_tree(
        tmp, "kotlin_multiline_no_keep", GRADLE_KOTLIN_MULTILINE, "nothing here\n"))
    expect("the same shape without a keep is red and names the file it read",
           "SHRINKS_WITHOUT_KEEP" in codes(kotlin_no_keep)
           and kotlin_no_keep["files"] == 1
           and "proguard-rules.pro" in kotlin_no_keep["findings"][0][3],
           str(kotlin_no_keep["findings"]) + " files=%s" % kotlin_no_keep["files"])

    if fails:
        for f in fails:
            print("selftest FAIL: %s" % f)
        return 1
    print("%s selftest: 7 case(s) pass - red without the keep line, clean with it, red on AGP 9 "
          "when the named file lacks it, a note when full mode is off, a named skip without ads, "
          "the Kotlin multiline shape with a package-wide keep clean and measured, and the same "
          "shape without a keep red naming the file it read"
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
