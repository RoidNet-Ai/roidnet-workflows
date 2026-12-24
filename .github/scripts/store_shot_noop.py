#!/usr/bin/env python3
"""Fail an app whose store-shot test can pass without comparing a frame.

`test_truth.py` reads the run's report and fails when the report says a test was
skipped. That covers budgetplanner (11 skipped behind QA_SHOTS=1, STORE_FRAMES=1,
STORE_SHOTS=1). It cannot cover nclexrn, and no report-reading gate can:

    final enabled = Platform.environment['STORE_SHOTS'] == '1';   // line 113
    testWidgets('screenshots $lang', (tester) async {
      if (!enabled) return;                                       // line 121

The test is declared, it is not skipped, and without the flag its body returns
before it draws anything. So it reports as PASSED, and the log is telling the
truth about what it ran: one test, passed, in 0 ms, having compared no frame.
Measured on 24 December, the whole suite:

    00:28 +43: All tests passed!          exit 0, 0 skipped
    test_truth.py --mode=block            "the report matches what ran", exit 0

The green tick is real at every layer and the pixel check did not happen.

So this gate does not read the report. It reads the test sources, which is the
only place the intent is written down, and it fails when a store-shot test can
reach its end without an assertion:

  silent   the test returns early, or its file returns before registering the
           tests, under a flag read from the environment. Nothing is reported as
           skipped, so test_truth cannot see it. This is the failure.
  visible  the same guard written as `skip:` or `markTestSkipped`, which the run
           does report. Named, and deliberately not failed here: test_truth owns
           it, and an app that fails both gates for one defect learns to read
           neither.
  clean    a store-shot file whose tests cannot return early.

What counts as a store shot: the file name (qa_, store_, shot, frame, screenshot,
capture) or its content (matchesGoldenFile, toImage, RepaintBoundary,
store/frames). What counts as a flag: a value read from Platform.environment or
fromEnvironment, either inline in the guard or hoisted into a variable first -
the hoisted form is the one a scan for `if (Platform.environment[...]) return`
misses, and it is the form nclexrn uses.

Modes. `--mode=audit` (the default, and what STORE_SHOT_NOOP sets) reports a
silent return as a warning and exits 0, so the gate can land and be measured on
the fleet before it reds anything. `--mode=block` makes it an error. A test
directory this gate cannot read is fatal in every mode: a gate that cannot see
its input must not report clean.

Usage:
    store_shot_noop.py [ROOT]            # defaults to the current directory
    store_shot_noop.py ROOT --mode=block
    store_shot_noop.py --selftest
"""
import os
import re
import sys

STORE_NAME = re.compile(r"(?:^|/)(?:qa_|store_|shot|frame|screenshot|capture)", re.I)
STORE_CONTENT = re.compile(r"matchesGoldenFile|toImage\s*\(|RepaintBoundary|store/frames|store_shots")

# A flag read from the environment: inline, or hoisted into a variable.
ENV_READ = re.compile(
    r"Platform\.environment\s*\[\s*['\"]([A-Za-z0-9_]+)['\"]"
    r"|(?:bool|String)\.fromEnvironment\s*\(\s*['\"]([A-Za-z0-9_]+)['\"]")
HOISTED = re.compile(
    r"(?:final|const|var|late\s+final)\s+(?:bool\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*[^;]*?"
    r"(?:Platform\.environment\s*\[|fromEnvironment\s*\()")

# A return guarded by something. The condition is kept so the evidence can name
# the flag rather than the variable, and so `if (!mounted) return;` - which is
# ordinary Flutter, not a gate - is never read as one.
RETURN_GUARD = re.compile(
    r"if\s*\(([^)]{0,200})\)\s*(?:\{[^{}]{0,300}?\}\s*)?return\s*;")
# `return\s*;` and not `return\b`: a guard that returns a VALUE - a default Size
# chosen from an SHOT_SIZE define - is not skipping a test, and reading it as one
# flagged three apps for a helper that computes a size.
BARE_RETURN = re.compile(r"^\s*return\s*;\s*$")

# What the file does when it does run: a frame compared, or a widget drawn.
ASSERTION = re.compile(r"matchesGoldenFile|expectLater|expect\s*\(|toImage\s*\(")
# A capture is proved by the file, not by the widget: a test that asserts the
# frame it asked for exists, and is newer than the run, has said out loud what a
# returning helper otherwise hides. Those files are read as already carrying the
# check, so the helper return is not the finding there.
CAPTURE_PROOF = re.compile(r"expect\s*\([^;]{0,300}(?:existsSync|lastModifiedSync)")
# Where a unit of work starts: a test, a group, or a function. A guard is silent
# when it returns before the assertions of ITS OWN unit, not before some earlier
# test's - the file-wide reading let every test after the first assertion in a
# file pass, which is how travel.packinglist's snap() went unseen.
UNIT = re.compile(
    r"testWidgets\s*\(|test\s*\(|group\s*\("
    r"|setUpAll\s*\(|setUp\s*\(|tearDownAll\s*\(|tearDown\s*\("
    r"|(?:Future(?:<[^>]{0,40}>)?|void)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(")
# Setup is not a capture: a setUpAll that returns when the flag is off is loading
# no fonts for a run that draws nothing, which is what it should do.
# A skip the run does report.
VISIBLE_SKIP = re.compile(r"skip\s*:\s*[^,\n]*|markTestSkipped\s*\(")


def strip_comments(text):
    """The same text with comments blanked, so a comment is never the evidence.

    A comment that explains the fix - `// the body used to start if (!enabled)
    return;` - is exactly the kind of line this gate would read as the defect it
    was written to catch. Quotes are tracked so a `//` inside a string (a URL, a
    golden path) does not swallow the rest of the line; offsets are preserved, so
    every line number stays the line number in the file.
    """
    out = list(text)
    i, n = 0, len(text)
    quote = None
    while i < n:
        c = text[i]
        if quote:
            if c == "\\":
                i += 2
                continue
            if c == quote:
                quote = None
            i += 1
            continue
        if c in "'\"":
            quote = c
            i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                out[i] = " "
                i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "*":
            while i < n and not (text[i] == "*" and i + 1 < n and text[i + 1] == "/"):
                if text[i] != "\n":
                    out[i] = " "
                i += 1
            for j in (i, i + 1):
                if j < n:
                    out[j] = " "
            i += 2
            continue
        i += 1
    return "".join(out)


def flag_of(condition, hoisted):
    """The environment flag a guard condition tests, or None.

    `Platform.environment['STORE_SHOTS'] == '1'`, `!enabled` where enabled was
    hoisted from one, and `CAPTURE_MODE != 'true'` all name a flag. `!mounted`
    does not, and returns None so ordinary Flutter is never mistaken for a gate.
    """
    m = ENV_READ.search(condition)
    if m:
        return m.group(1) or m.group(2)
    for name in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", condition):
        if name in hoisted:
            return hoisted[name]
    return None


def line_of(text, index):
    return text.count("\n", 0, index) + 1


def scan_text(path, text):
    """(verdict, [finding]) for one test file.

    A finding is (kind, line, flag, detail) where kind is 'silent' or 'visible'.
    """
    if not (STORE_NAME.search(path) or STORE_CONTENT.search(text)):
        return "clean", []
    text = strip_comments(text)
    hoisted = {}
    for m in HOISTED.finditer(text):
        # the flag name is written just past the `Platform.environment[` the
        # hoist pattern stops at, so the window has to reach past the match
        read = ENV_READ.search(text[m.start():m.end() + 80])
        hoisted[m.group(1)] = (read.group(1) or read.group(2)) if read else m.group(1)

    starts = [u.start() for u in UNIT.finditer(text)]

    def unit_start(i):
        prior = [x for x in starts if x < i]
        return prior[-1] if prior else 0

    findings = []
    silent_at = None
    for m in RETURN_GUARD.finditer(text):
        flag = flag_of(m.group(1), hoisted)
        if not flag:
            continue
        # Does this unit assert anything before it returns? If it does, the guard
        # is a late exit after real work. If it does not, the return pre-empts
        # every assertion the unit has, and nothing is compared.
        before = text[unit_start(m.start()):m.start()]
        if ASSERTION.search(before):
            continue
        silent_at = line_of(text, m.start())
        us = unit_start(m.start())
        if re.match(r"(?:setUpAll|setUp|tearDownAll|tearDown)\s*\(", text[us:us + 14]):
            continue
        body = bool(re.match(r"(?:testWidgets|test)\s*\(", text[us:us + 40]))
        # The two shapes need different repairs, so the finding says which one it
        # is: a test that returns is fixed by making the skip reported; a helper
        # that returns leaves the test doing real work with the capture gated
        # off, and that is the one case where only "the flag was on and nothing
        # was written" can decide it.
        findings.append(("silent", silent_at, flag,
                         "the test returns before it compares a frame" if body else
                         "a helper returns before it captures the frame and the test "
                         "carries on, so the test passes having captured nothing"))
        break
    if silent_at is None:
        for m in BARE_RETURN.finditer(text):
            # `return;` on its own, with no assertion above it in its own unit, is
            # a test that ends without checking anything.
            if not ASSERTION.search(text[unit_start(m.start()):m.start()]):
                flag = next(iter(hoisted.values()), None)
                findings.append(("silent", line_of(text, m.start()), flag or "?",
                                 "the file returns before any assertion"))
                break
    if not findings:
        for m in VISIBLE_SKIP.finditer(text):
            guard = m.group(0)
            if ENV_READ.search(guard) or any(n in guard for n in hoisted):
                fm = ENV_READ.search(guard)
                flag = (fm.group(1) or fm.group(2)) if fm else next(
                    (hoisted[n] for n in hoisted if n in guard), "?")
                findings.append(("visible", line_of(text, m.start()), flag,
                                 "the test is skipped by a flag, which the run reports"))
                break
    verdict = "clean"
    if findings and CAPTURE_PROOF.search(text):
        # the file proves its own captures; a helper that returns is then a
        # decision the run can afford, because the frame is asserted afterwards
        findings = [(k, ln, fl, d + " (the file asserts its captures, so this is "
                                      "reported by the test itself)")
                    for k, ln, fl, d in findings]
    if any(f[0] == "silent" and "asserts its captures" not in f[3] for f in findings):
        verdict = "silent"
    elif findings:
        verdict = "visible"
    return verdict, findings


def test_files(root):
    out = []
    for dirpath, _dirs, names in os.walk(os.path.join(root, "test")):
        for n in sorted(names):
            if n.endswith(".dart"):
                out.append(os.path.join(dirpath, n))
    return sorted(out)


def judge(root):
    """(fatal, silent, visible, notes) for one app tree."""
    fatal, silent, visible, notes = [], [], [], []
    files = test_files(root)
    if not files:
        notes.append("no test/ directory: this app has no tests to read")
        return fatal, silent, visible, notes
    scanned = 0
    for p in files:
        rel = os.path.relpath(p, root).replace(os.sep, "/")
        try:
            with open(p, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError as e:
            fatal.append(f"{rel}: unreadable ({e.strerror}), so this file was not judged")
            continue
        verdict, findings = scan_text(rel, text)
        if verdict == "clean":
            continue
        scanned += 1
        for kind, line, flag, detail in findings:
            if kind == "silent" and "asserts its captures" not in detail:
                silent.append(
                    f"file={rel}::{rel}: a store-shot test can pass without comparing a "
                    f"frame - {detail}. The flag {flag} is read and the return is at line "
                    f"{line}; a returned test reports as passed, so the run is green and "
                    f"no frame was checked")
            else:
                visible.append(
                    f"file={rel}::{rel}: the store shot is switched off by {flag} at line "
                    f"{line}, and the run reports it as skipped - test_truth owns this "
                    f"one, not this gate")
    if not scanned:
        notes.append(f"{len(files)} test file(s) read, none of them a store shot")
    return fatal, silent, visible, notes


# --- self-test -------------------------------------------------------------
# Every snippet below is a shape a real file carries. The first is nclexrn's,
# reduced to the four lines that decide it.

NOOP_HOISTED = """\
import 'dart:io';
void main() {
  final enabled = Platform.environment['STORE_SHOTS'] == '1';
  for (final lang in ['en', 'ar']) {
    testWidgets('screenshots $lang', (tester) async {
      if (!enabled) return;
      await expectLater(find.byType(MaterialApp), matchesGoldenFile('screenshots/$lang/1.png'));
    });
  }
}
"""
NOOP_INLINE = """\
import 'dart:io';
void main() {
  testWidgets('store shots', (tester) async {
    if (Platform.environment['QA_SHOTS'] == null) return;
    await expectLater(find.byType(App), matchesGoldenFile('store/frames/1.png'));
  });
}
"""
VISIBLE_SKIP_TEXT = """\
import 'dart:io';
void main() {
  testWidgets('store shots', (tester) async {
    await expectLater(find.byType(App), matchesGoldenFile('store/frames/1.png'));
  }, skip: Platform.environment['QA_SHOTS'] == null);
}
"""
ORDINARY_FLUTTER = """\
void main() {
  testWidgets('a dialog inherits the direction', (tester) async {
    if (!mounted) return;
    await tester.pumpWidget(const App());
    expect(find.text('x'), findsOneWidget);
  });
}
"""
NOT_A_STORE_FILE = """\
import 'dart:io';
void main() {
  final enabled = Platform.environment['CI'] == '1';
  test('math', () {
    if (!enabled) return;
    expect(1 + 1, 2);
  });
}
"""


def selftest():
    fails = []

    def expect(name, condition, detail=""):
        if not condition:
            fails.append(f"{name}{': ' + detail if detail else ''}")

    v, f = scan_text("test/screenshot_test.dart", NOOP_HOISTED)
    expect("a hoisted flag with an early return is a silent no-op", v == "silent", str((v, f)))
    expect("the hoisted flag is named STORE_SHOTS",
           any(x[2] == "STORE_SHOTS" for x in f), str(f))
    expect("the return line is named", any(x[1] == 6 for x in f), str(f))

    v, f = scan_text("test/qa_store_shots_test.dart", NOOP_INLINE)
    expect("an inline environment return is a silent no-op", v == "silent", str((v, f)))

    v, f = scan_text("test/store_screenshots_test.dart", VISIBLE_SKIP_TEXT)
    expect("a skip: on an environment value is visible, not silent", v == "visible", str((v, f)))

    v, _f = scan_text("test/rtl_root_test.dart", ORDINARY_FLUTTER)
    expect("ordinary Flutter is not a store shot at all", v == "clean", v)

    commented = NOOP_HOISTED.replace(
        "      if (!enabled) return;",
        "      // the body used to start if (!enabled) return; - now a skip")
    v, f = scan_text("test/screenshot_test.dart", commented)
    expect("a guard that only exists in a comment is not evidence", v != "silent", str((v, f)))

    two_tests = """\
import 'dart:io';
void main() {
  final capture = Platform.environment['QA_SHOTS'] == '1';
  testWidgets('a real test', (tester) async {
    await tester.pumpWidget(const App());
    expect(find.text('x'), findsOneWidget);
  });
  testWidgets('the store shot', (tester) async {
    if (!capture) return;
    await expectLater(find.byType(App), matchesGoldenFile('store/frames/1.png'));
  });
}
"""
    v, f = scan_text("test/packing_test.dart", two_tests)
    expect("an earlier test's assertion does not launder a later silent guard",
           v == "silent", str((v, f)))

    proved = NOOP_HOISTED.replace(
        "  for (final lang in ['en', 'ar']) {",
        "  void check(String p) { expect(File(p).existsSync(), isTrue); }\n"
        "  for (final lang in ['en', 'ar']) {")
    v, f = scan_text("test/screenshot_test.dart", proved)
    expect("a file that asserts its captures is not the finding",
           v != "silent", str((v, f)))

    setup_only = """\
import 'dart:io';
void main() {
  final enabled = Platform.environment['SCREENSHOTS'] == '1';
  setUpAll(() async {
    if (!enabled) return;
    await loadFonts();
  });
  testWidgets('shots en', (tester) async {
    await expectLater(find.byType(App), matchesGoldenFile('screenshots/en/1.png'));
  }, skip: !enabled);
}
"""
    v, f = scan_text("test/screenshots_test.dart", setup_only)
    expect("a setUpAll that returns for fonts is not a capture guard",
           v != "silent", str((v, f)))

    sized = """\
import 'dart:io';
void main() {
  const shotSize = String.fromEnvironment('SHOT_SIZE', defaultValue: '');
  Size physicalSize() {
    if (shotSize.isEmpty) return const Size(390 * 3, 844 * 3);
    return const Size(1, 1);
  }
  testWidgets('capture en', (tester) async {
    await expectLater(find.byType(App), matchesGoldenFile('screenshots/en/1.png'));
  }, skip: Platform.environment['CAPTURE'] != '1');
}
"""
    v, f = scan_text("test/store_shots_test.dart", sized)
    expect("a guard that returns a value is not a skip",
           v != "silent", str((v, f)))

    v, _f = scan_text("test/budget_math_test.dart", NOT_A_STORE_FILE)
    expect("a non-store file is left alone even with a flag in it", v == "clean", v)

    # The gate over a tree, and the two failures a tree can have.
    import tempfile
    root = tempfile.mkdtemp()
    os.makedirs(os.path.join(root, "test"))
    open(os.path.join(root, "test", "screenshot_test.dart"), "w").write(NOOP_HOISTED)
    fatal, silent, visible, _n = judge(root)
    expect("a tree whose store shot can no-op fails", bool(silent) and not fatal, str(fatal + silent))
    expect("the finding names the file", any("screenshot_test.dart" in x for x in silent), str(silent))

    empty = tempfile.mkdtemp()
    fatal, silent, visible, notes = judge(empty)
    expect("a tree with no tests is not an offence", not fatal and not silent, str(fatal))

    clean = tempfile.mkdtemp()
    os.makedirs(os.path.join(clean, "test"))
    open(os.path.join(clean, "test", "rtl_root_test.dart"), "w").write(ORDINARY_FLUTTER)
    fatal, silent, visible, notes = judge(clean)
    expect("a clean tree passes and says what it read", not fatal and not silent, str(fatal + silent))

    if fails:
        for x in fails:
            print(f"::error::store shot no-op self-test failed: {x}")
        return 1
    print("store shot no-op self-test: a hoisted flag with an early return and an inline "
          "environment return both fail by file, line and flag; a skip: is named as the "
          "visible class and not failed here; ordinary Flutter and non-store files are "
          "left alone; a tree with no tests is not an offence")
    return 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    mode = os.environ.get("STORE_SHOT_NOOP", "audit").strip().lower()
    root = "."
    for a in argv:
        if a.startswith("--mode="):
            mode = a.split("=", 1)[1].strip().lower()
        elif not a.startswith("--"):
            root = a
    blocking = mode != "audit"
    fatal, silent, visible, notes = judge(root)
    for n in notes:
        print(f"note: {n}")
    for x in visible:
        print(f"note: {x}")
    for x in silent:
        print(f"::{'error' if blocking else 'warning'}::{x}")
    for x in fatal:
        print(f"::error::{x}")
    if fatal:
        return 1
    if silent:
        if blocking:
            print(f"store shot no-op: {len(silent)} store-shot test(s) can pass without "
                  f"comparing a frame")
            return 1
        print(f"store shot no-op: {len(silent)} finding(s); not failing because "
              f"STORE_SHOT_NOOP={mode}")
        return 0
    print("store shot no-op: every store-shot test in this app asserts something before it "
          "can return")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
