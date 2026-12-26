#!/usr/bin/env python3
"""Fail when a release build would sign with the debug key, or when key material is in the tree.

Two questions, both static, both about the tree rather than about a build:

1. Does the release build type sign with the app key rather than the debug key?
   The Flutter template ships `signingConfig = signingConfigs.getByName("debug")`
   in `release`, which builds, installs, and uploads nothing - Play rejects a
   debug-signed bundle, and a debug certificate cannot be replaced for an app
   already published under the real one. A release block that names no signing
   config at all, or names a `release` config nothing creates, is the same
   defect one step earlier: it either signs debug or fails at the last step of a
   release.

2. Is any keystore or key material committed? `.jks`, `.keystore`, `.p12`,
   `.pfx`, `.bks`, `.pem`, `.key`, `key.properties`, `keystore.properties`,
   `signing.properties`. A tracked file is tracked whatever `.gitignore` says,
   so both are asked: what is in the index, and would the keystore the release
   lane writes be caught by an ignore rule. `.gitignore` is read through
   `git check-ignore`, not by grepping it - `android/.gitignore` in the Flutter
   template already carries `key.properties`, `**/*.keystore` and `**/*.jks`,
   and a check that only read the root file would report eighty repos that are
   fine.

The keys are Muhammad's. This gate reads; it never generates, moves or rotates
one, and it never writes into the tree it is judging.

    python3 .github/scripts/signing_guard.py .            # judge this checkout
    python3 .github/scripts/signing_guard.py REPO REPO    # a census over checkouts
    python3 .github/scripts/signing_guard.py . --mode=audit
    python3 .github/scripts/signing_guard.py --selftest

Every run says how much it examined. A gate that reads no file and reports clean
is the defect this fleet has spent a week finding, so a run that finds no release
build at all exits 1 rather than printing a pass over nothing, and a repo with no
`android/` directory is a named skip that the run summary counts - not a silent
pass.

A conditional fallback - `signingConfig = if (keystorePropertiesFile.exists())
signingConfigs.getByName("release") else signingConfigs.getByName("debug")` - is
reported, not failed. In CI the release lane writes `android/key.properties`
before it builds, so the app key is what signs; the fallback only decides what
happens when that file is missing, and an app that also refuses a CI release
without a key is named separately from one that would quietly produce a
debug-signed artifact.
"""
import os
import re
import subprocess
import sys
import tempfile

GATE = "signing-guard"

# The paths the shared release lane writes before it builds (flutter-android-release.yml,
# "Prepare Android Signing"). These are the ones an ignore rule has to cover.
RELEASE_KEY_PATHS = ("android/key.properties", "android/app/upload-key.jks")

KEY_FILE = re.compile(
    r"(?:^|/)("
    r"key\.properties|keystore\.properties|signing\.properties"
    r"|[^/]*\.(?:jks|keystore|p12|pfx|bks|pem|key)"
    r")$", re.I)

SKIP_DIRS = {".git", ".shared-guard", "build", ".dart_tool", ".gradle", "Pods"}

SIG_REF = re.compile(
    r"""signingConfigs\s*(?:\.getByName\(\s*["'](?P<get>[^"']+)["']\s*\)"""
    r"""|\.\s*(?!getByName)(?P<dot>[A-Za-z_]\w*)"""
    r"""|\[\s*["'](?P<idx>[^"']+)["']\s*\])""")

NOT_MEASURED = os.environ.get("GATE_NOT_MEASURED", ".gate-not-measured.txt")


def line_of(text, index):
    return text.count("\n", 0, index) + 1


def block_at(text, index):
    """The brace-balanced block whose '{' is at or after index, as (start, end)."""
    i = text.find("{", index)
    if i < 0:
        return None
    depth = 0
    for j in range(i, len(text)):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                return i, j
    return i, len(text)


def code_lines(text):
    """Yield (line_no, line) for lines that are not comments."""
    in_block = False
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if in_block:
            if "*/" in s:
                in_block = False
            continue
        if s.startswith("/*"):
            if "*/" not in s:
                in_block = True
            continue
        if not s or s.startswith("//") or s.startswith("#") or s.startswith("*"):
            continue
        yield n, line


def configs_named(fragment):
    names = set()
    for m in SIG_REF.finditer(fragment):
        names.add(m.group("dot") or m.group("get") or m.group("idx"))
    return names


def signing_configs_created(text):
    """The signing configs this file creates: create("release") or release { ... } inside signingConfigs."""
    m = re.search(r"\bsigningConfigs\s*\{", text)
    if not m:
        return set()
    span = block_at(text, m.start())
    if not span:
        return set()
    body = text[span[0]:span[1] + 1]
    names = set(re.findall(r"""create\(\s*["']([^"']+)["']""", body))
    names |= set(re.findall(r"(?m)^\s*([A-Za-z_]\w*)\s*\{", body))
    return names


def git(root, *args):
    return subprocess.run(["git", "-C", root] + list(args),
                          capture_output=True, text=True)


def tracked_paths(root):
    r = git(root, "ls-files", "-z")
    if r.returncode != 0:
        return None
    return [p for p in r.stdout.split("\0") if p]


def walk_paths(root):
    out = []
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            out.append(os.path.relpath(os.path.join(base, f), root))
    return out


def ignore_rules(root):
    """(path, patterns) for every .gitignore in the tree, for the no-git fallback."""
    rules = []
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        if ".gitignore" in files:
            p = os.path.join(base, ".gitignore")
            rel = os.path.relpath(base, root)
            try:
                pats = [l.strip() for l in open(p, encoding="utf-8", errors="replace")
                        if l.strip() and not l.strip().startswith("#")]
            except OSError:
                pats = []
            rules.append((rel, pats))
    return rules


def ignored_without_git(root, relpath, rules):
    """Would these .gitignore files exclude relpath? Used only when git cannot answer."""
    import fnmatch
    parts = relpath.split("/")
    for base, pats in rules:
        baseparts = [] if base == "." else base.split("/")
        if parts[:len(baseparts)] != baseparts:
            continue
        local = "/".join(parts[len(baseparts):])
        for pat in pats:
            negate = pat.startswith("!")
            if negate:
                continue
            p = pat.lstrip("/")
            if p.endswith("/"):
                p = p[:-1]
            if fnmatch.fnmatch(local, p) or fnmatch.fnmatch(os.path.basename(local), p) \
                    or fnmatch.fnmatch(local, p.replace("**/", "*")):
                return pat
    return None


def ignore_status(root, relpath, rules):
    """(ignored, how). git check-ignore is authoritative; the rules are the fallback."""
    r = git(root, "check-ignore", "-q", "--no-index", "--", relpath)
    if r.returncode == 0:
        return True, "git"
    if r.returncode == 1:
        return False, "git"
    pat = ignored_without_git(root, relpath, rules)
    return bool(pat), ("rule %r" % pat if pat else "no git, no rule")


def analyse_release(text):
    """Classify how the release build type signs. Returns (state, line, detail)."""
    m = re.search(r"\bbuildTypes\s*\{", text)
    if not m:
        return "NO_BUILDTYPES", None, "no buildTypes block"
    span = block_at(text, m.start())
    body = text[span[0]:span[1] + 1]
    rm = re.search(r"\brelease\s*\{", body)
    if not rm:
        return "NO_RELEASE_BLOCK", None, "buildTypes has no release block"
    rspan = block_at(body, rm.start())
    rel = body[rspan[0]:rspan[1] + 1]
    rel_line = line_of(text, span[0] + rspan[0])

    sig = [(n, l) for n, l in code_lines(rel) if "signingConfig" in l]
    named = configs_named(" ".join(l for _n, l in sig))
    created = signing_configs_created(text)

    if not sig:
        # A signing config set on defaultConfig is inherited by release, so it counts.
        dm = re.search(r"\bdefaultConfig\s*\{", text)
        if dm:
            dspan = block_at(text, dm.start())
            dbody = text[dspan[0]:dspan[1] + 1]
            dsig = [(n, l) for n, l in code_lines(dbody) if "signingConfig" in l]
            dnamed = configs_named(" ".join(l for _n, l in dsig))
            if dnamed and "debug" not in dnamed:
                return "APP_KEY_DEFAULT", rel_line, "defaultConfig signs with %s" % ", ".join(sorted(dnamed))
            if "debug" in dnamed:
                return "DEBUG_ONLY", rel_line, "defaultConfig signs with the debug key"
        return "UNSIGNED", rel_line, "the release block sets no signingConfig"

    first_line = sig[0][0] + rel_line - 1
    if named == {"debug"}:
        return "DEBUG_ONLY", first_line, "release signs with the debug key"
    if "debug" in named and "release" in named:
        if created and "release" not in created:
            return "CONFIG_UNDEFINED", first_line, "release names a config nothing creates"
        return "CONDITIONAL", first_line, "app key when key.properties exists, debug otherwise"
    if "release" in named:
        if created and "release" not in created:
            return "CONFIG_UNDEFINED", first_line, "release names a config nothing creates"
        return "APP_KEY", first_line, "release signs with the release config"
    if named:
        return "NAMED_OTHER", first_line, "release signs with %s" % ", ".join(sorted(named))
    return "OTHER", first_line, "signingConfig set to something this check cannot read"


def ci_refusal(text):
    """Whether this file fails a CI release build that has no key.

    A throw somewhere in the file is not enough: every one of these files also
    throws over an empty AdMob id, and reading that as a signing guard would pass
    an app that falls back to debug silently. The throw has to sit in a condition
    that names the key and the CI it is running on.
    """
    lines = list(code_lines(text))
    for idx, (_n, l) in enumerate(lines):
        if re.search(r"throw\s+(new\s+)?GradleException|GradleException\(|\berror\(", l):
            window = " ".join(x for _m, x in lines[max(0, idx - 8):idx + 4])
            if re.search(r"key|keystore", window, re.I) and \
                    re.search(r"isCi|GITHUB_ACTIONS|System\.getenv|\bCI\b", window):
                return True
    return False


def scan_repo(root):
    """Return dict(findings, counts, skip). finding = (severity, code, where, message)."""
    name = os.path.basename(os.path.abspath(root))
    res = {"repo": name, "findings": [], "files": 0, "tracked": 0, "skip": None,
           "state": None}
    if not os.path.isdir(os.path.join(root, "android")):
        res["skip"] = "no android/ directory"
        return res

    gradle = None
    for cand in ("android/app/build.gradle.kts", "android/app/build.gradle"):
        if os.path.isfile(os.path.join(root, cand)):
            gradle = cand
            break
    if not gradle:
        res["skip"] = "no android/app/build.gradle(.kts)"
        return res

    path = os.path.join(root, gradle)
    text = open(path, encoding="utf-8", errors="replace").read()
    res["files"] += 1
    state, line, detail = analyse_release(text)
    res["state"] = state

    if state in ("DEBUG_ONLY",):
        res["findings"].append(("error", "RELEASE_SIGNS_DEBUG", "%s:%s" % (gradle, line),
                                "the release build type signs with the debug key (%s)" % detail))
    elif state == "UNSIGNED":
        res["findings"].append(("error", "RELEASE_UNSIGNED", "%s:%s" % (gradle, line),
                                "the release build type sets no signingConfig (%s)" % detail))
    elif state == "CONFIG_UNDEFINED":
        res["findings"].append(("error", "RELEASE_CONFIG_UNDEFINED", "%s:%s" % (gradle, line),
                                "release names a signing config this file never creates (%s)" % detail))
    elif state == "CONDITIONAL":
        if ci_refusal(text):
            res["findings"].append(("note", "CONDITIONAL_REFUSES_ON_CI",
                                    "%s:%s" % (gradle, line),
                                    "release falls back to debug when the key is absent, and a CI "
                                    "release without a key fails the build instead"))
        else:
            res["findings"].append(("warning", "SILENT_DEBUG_FALLBACK",
                                    "%s:%s" % (gradle, line),
                                    "release falls back to the debug key when android/key.properties "
                                    "is absent, and nothing here refuses a CI release without a key"))
    elif state in ("NO_BUILDTYPES", "NO_RELEASE_BLOCK", "OTHER"):
        res["findings"].append(("warning", "RELEASE_NOT_READABLE", gradle,
                                "%s, so this check cannot say which key signs a release" % detail))

    # 2. key material in the tree
    tracked = tracked_paths(root)
    rules = ignore_rules(root)
    res["files"] += len(rules)
    if tracked is None:
        files = walk_paths(root)
        tracked = files
        res["tracked"] = len(files)
        for f in files:
            if KEY_FILE.search(f):
                res["findings"].append(("error", "KEY_MATERIAL_IN_TREE", f,
                                        "key material sits in the tree and this is not a git checkout, "
                                        "so it is in whatever gets committed next"))
    else:
        res["tracked"] = len(tracked)
        for f in tracked:
            if KEY_FILE.search(f):
                res["findings"].append(("error", "KEY_MATERIAL_TRACKED", f,
                                        "key material is tracked in git; a .gitignore rule cannot "
                                        "untrack it"))

    for rel in RELEASE_KEY_PATHS:
        if any(t == rel for t in tracked):
            continue  # already a tracked-material finding above
        ignored, how = ignore_status(root, rel, rules)
        if not ignored:
            res["findings"].append(("error", "KEY_PATH_NOT_IGNORED", rel,
                                    "the release lane writes this path and no ignore rule covers it "
                                    "(%s), so the next `git add -A` commits the keystore" % how))
    res["files"] += len(RELEASE_KEY_PATHS)
    return res


def note_not_measurable(gate, subject, what, why):
    try:
        with open(NOT_MEASURED, "a", encoding="utf-8") as fh:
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
    errors = warns = notes = skips = measured = 0
    files = tracked = 0
    for r in results:
        files += r["files"]
        tracked += r["tracked"]
        if r["skip"]:
            skips += 1
            print("skip  %-40s %s" % (r["repo"], r["skip"]))
            if annotate:
                note_not_measurable(GATE, r["repo"], r["skip"],
                                    "reads android/app/build.gradle(.kts) and the ignore rules "
                                    "that cover the keystore")
            continue
        measured += 1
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
            subject = where
            if named:
                msg = "[%s] %s" % (r["repo"], msg)
            if annotate:
                print("::%s file=%s::%s %s - %s" % (level, subject, GATE, code, msg))
            else:
                print("expected red (self-test): %s %s - %s" % (GATE, code, msg))
    print("%s: %d repo(s) examined, %d file(s) and %d tracked path(s) read - "
          "%d with a release build, %d skipped (named above), %d defect(s), "
          "%d advisory, %d note(s)"
          % (GATE, len(results), files, tracked, measured, skips, errors, warns, notes))
    if measured == 0:
        print("%s: no release build was examined at all, so a clean result here would mean "
              "nothing" % GATE)
        return 1
    if errors and mode == "block":
        return 1
    return 0


# --- self-test -------------------------------------------------------------

GRADLE_OK = """android {
    signingConfigs {
        if (keystorePropertiesFile.exists()) {
            create("release") {
                keyAlias = keystoreProperties["keyAlias"] as String
                storeFile = file(keystoreProperties["storeFile"] as String)
            }
        }
    }
    buildTypes {
        debug {
            applicationIdSuffix = ".debug"
        }
        release {
            isMinifyEnabled = true
            signingConfig = if (keystorePropertiesFile.exists()) {
                signingConfigs.getByName("release")
            } else {
                signingConfigs.getByName("debug")
            }
        }
    }
}
"""

GRADLE_DEBUG = GRADLE_OK.replace(
    """            signingConfig = if (keystorePropertiesFile.exists()) {
                signingConfigs.getByName("release")
            } else {
                signingConfigs.getByName("debug")
            }""",
    """            // TODO: Add your own signing config for the release build.
            signingConfig = signingConfigs.getByName("debug")""")

GRADLE_UNSIGNED = GRADLE_OK.replace(
    """            signingConfig = if (keystorePropertiesFile.exists()) {
                signingConfigs.getByName("release")
            } else {
                signingConfigs.getByName("debug")
            }
""", "")

GRADLE_UNDEFINED = GRADLE_OK.replace('create("release")', 'create("upload")')

GITIGNORE = """key.properties
**/*.keystore
**/*.jks
"""


def make_tree(tmp, name, gradle=None, gitignore=GITIGNORE, keystore=None, use_git=True):
    root = os.path.join(tmp, name)
    if gradle is None and gitignore is None:
        os.makedirs(os.path.join(root, "lib"), exist_ok=True)
        if use_git:
            git(root, "init", "-q")
        return root
    os.makedirs(os.path.join(root, "android", "app"), exist_ok=True)
    if gradle is not None:
        open(os.path.join(root, "android", "app", "build.gradle.kts"), "w").write(gradle)
    if gitignore is not None:
        open(os.path.join(root, "android", ".gitignore"), "w").write(gitignore)
    if keystore:
        open(os.path.join(root, "android", "app", "upload-key.jks"), "wb").write(b"\x00keystore")
    if use_git:
        git(root, "init", "-q")
        git(root, "add", "-A", "-f")
    return root


def selftest():
    fails = []
    tmp = tempfile.mkdtemp()
    os.chdir(tmp)

    def expect(label, cond, detail=""):
        if not cond:
            fails.append("%s%s" % (label, ": " + detail if detail else ""))

    def codes(r):
        return [f[1] for f in r["findings"]]

    clean = scan_repo(make_tree(tmp, "clean", GRADLE_OK))
    expect("a tree that signs release with the app key is clean",
           not [f for f in clean["findings"] if f[0] == "error"], str(clean["findings"]))
    expect("a clean tree still reports the conditional fallback as advisory",
           "SILENT_DEBUG_FALLBACK" in codes(clean), str(codes(clean)))

    debug = scan_repo(make_tree(tmp, "debug", GRADLE_DEBUG))
    expect("release signed with the debug key goes red", "RELEASE_SIGNS_DEBUG" in codes(debug),
           str(codes(debug)))
    where = [f[2] for f in debug["findings"] if f[1] == "RELEASE_SIGNS_DEBUG"]
    debug_line = next(i for i, l in enumerate(GRADLE_DEBUG.splitlines(), 1)
                      if 'getByName("debug")' in l)
    expect("the debug-signing finding names the file and the line",
           bool(where) and where[0].endswith(".kts:%d" % debug_line), str(where))

    unsigned = scan_repo(make_tree(tmp, "unsigned", GRADLE_UNSIGNED))
    expect("a release block with no signingConfig goes red", "RELEASE_UNSIGNED" in codes(unsigned),
           str(codes(unsigned)))

    undefined = scan_repo(make_tree(tmp, "undefined", GRADLE_UNDEFINED))
    expect("a release naming a config nothing creates goes red",
           "RELEASE_CONFIG_UNDEFINED" in codes(undefined), str(codes(undefined)))

    committed = scan_repo(make_tree(tmp, "committed", GRADLE_OK, keystore=True))
    expect("a committed keystore goes red", "KEY_MATERIAL_TRACKED" in codes(committed),
           str(codes(committed)))
    expect("the committed keystore is named",
           any(f[1] == "KEY_MATERIAL_TRACKED" and f[2].endswith("upload-key.jks")
               for f in committed["findings"]), str(committed["findings"]))

    unignored = scan_repo(make_tree(tmp, "unignored", GRADLE_OK, gitignore="# nothing here\n"))
    expect("a keystore path no ignore rule covers goes red",
           "KEY_PATH_NOT_IGNORED" in codes(unignored), str(codes(unignored)))
    expect("the unignored path is named",
           any(f[2] == "android/key.properties" for f in unignored["findings"]),
           str(unignored["findings"]))

    no_android = scan_repo(make_tree(tmp, "noandroid", gradle=None, gitignore=None))
    expect("a repo with no android/ is a named skip", no_android["skip"] is not None,
           str(no_android))

    # The counts: a run over one android-less tree must not print a pass.
    empty = report([no_android], "block", annotate=False)
    expect("a run that examined no release build exits 1", empty == 1, str(empty))

    # ...and a skip beside a measured repo is a skip, not a failure.
    mixed = report([no_android, clean], "block", annotate=False)
    expect("a skip beside a measured repo is not a failure", mixed == 0, str(mixed))

    # ...and a real defect fails the run.
    red = report([clean, debug], "block", annotate=False)
    expect("a defect fails the run", red == 1, str(red))
    audit = report([clean, debug], "audit", annotate=False)
    expect("audit mode reports the same defect without failing", audit == 0, str(audit))

    if fails:
        for f in fails:
            print("::error::signing-guard selftest failed: %s" % f)
        return 1
    print("signing-guard self-test: a debug-signed release, an unsigned release, a release naming "
          "a config nothing creates, a committed keystore, an uncovered keystore path, a named "
          "skip and a run over nothing all behave, and a clean tree with the conditional "
          "fallback reports advisory only")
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
