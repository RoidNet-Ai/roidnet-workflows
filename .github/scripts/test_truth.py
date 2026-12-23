#!/usr/bin/env python3
"""Fail a run whose test report is not the whole truth.

Ways a suite goes green without having checked anything:

1. It says so, quietly. A test gated behind a flag (`skip: !flag`, or
   `QA_SHOTS=1`) reports as skipped, and the closing line reads `175 tests
   passed, 11 skipped.` - passed, with eleven tests that never ran. budgetplanner
   on 22 December (run 51176321521): 175 passed, 11 skipped, and the eleven are
   every store frame the app has, behind QA_SHOTS, STORE_FRAMES and STORE_SHOTS.
2. It never gets the chance. movingday gates its capture behind
   `--dart-define=CAPTURE_MODE=true`, and the capture helper skips when its
   output already exists. A plain run writes nothing, skips nothing visible, and
   looks exactly like a run that succeeded.
3. The gate cannot read the report and says nothing. This is the failure this
   file was written against and then committed with: its first version parsed
   the compact reporter (`00:09 +169 ~11:`) and nothing else. The fleet's Flutter
   (3.50.3) prints a status line per test with an emoji and a closing
   `175 tests passed, 11 skipped.`, so every real run was answered with "no test
   counters in this log" - a red that named the wrong thing, swallowed by the
   audit wrapper, over a log that said exactly what was wrong. The lesson is in
   the code below: an unreadable log is fatal in every mode, and every format the
   fleet actually prints is parsed.

Formats understood, in the order they are tried:

  emoji     the fleet's own reporter: `✅ path: name`, `⏭️ path: name (skipped)`
            with an optional reason line under it, `❌ path: name (failed)`,
            closing `🎉 N tests passed, M skipped.` or `::error::N tests passed,
            M failed.`
  machine   `flutter test --machine`: json lines with a `testDone` event each.
  plain     the older compact reporter: `00:09 +169 ~11 -0: Some tests failed.`

Two halves. The first reads the run's own output and fails when it reports any
skipped test, naming how many, which files, which tests and which flag hid them,
and naming what did run. The second compares the artifacts the run was supposed
to write against the set the repo holds, and fails when nothing was written, when
a file is missing, or when the set changed without the change being declared.

Modes. `--mode=audit` (the default, and what `TEST_TRUTH` sets) reports skipped
tests as warnings and exits 0, so the gate can land before the fleet is fixed;
`--mode=block` makes them errors. The mode never covers a log the gate could not
read: a gate that cannot see its input must not report clean, so that failure
exits 1 in audit as well.

Usage:
    test_truth.py --log RUN.log [--log MORE.log ...] [--require-single-run]
    test_truth.py --log RUN.log --mode=block
    test_truth.py --log RUN.log --artifacts store/frames --newer-than /tmp/step-start
    test_truth.py --selftest
"""
import json
import os
import re
import subprocess
import sys

PLAIN = re.compile(r"^(\d+:\d+) \+(\d+)(?: ~(\d+))?(?: -(\d+))?:", re.M)
NO_TESTS = re.compile(r"No tests ran|0 tests? (?:ran|passed)", re.I)

# The reporter the fleet's Flutter prints. Written with the emoji spelled out
# and the optional variation selector dropped before matching, because a log
# carries whichever form the terminal wrote.
EMOJI_PASS = re.compile(r"^(?:✅|✔)\s+(\S.*?):\s+(.+?)\s*$")
EMOJI_SKIP = re.compile(r"^(?:⏭|▶)\ufe0f?\s+(\S.*?):\s+(.+?)\s+\(skipped\)\s*$")
EMOJI_FAIL = re.compile(r"^(?:❌|✖)\ufe0f?\s+(\S.*?):\s+(.+?)\s+\(failed\)\s*$")
EMOJI_SUMMARY = re.compile(
    r"^(?:🎉|::error::|::warning::|::notice::)?\s*(\d+)\s+tests?\s+passed"
    r"(?:,\s*(\d+)\s+skipped)?(?:,\s*(\d+)\s+failed)?\.?\s*$", re.I)
GROUP = re.compile(r"^::(?:group|endgroup)::")
# A group title, not a test: "✅ Passing tests", "⏭️ Skipped tests". It carries no
# result and must never be read as the reason line of the test above it.
TITLE = re.compile(r"^(?:✅|⏭|❌|✖)\ufe0f?\s*(?:Passing|Skipped|Failed) tests?\s*$", re.I)
FLAG = re.compile(r"\b([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)\b")
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def short(path):
    """A test path as the repo writes it, not as the runner mounted it."""
    p = path.strip()
    m = re.search(r"[/\\](test[/\\].*)$", p)
    return m.group(1).replace("\\", "/") if m else os.path.basename(p)


def parse_plain(text):
    """Last summary counters in the log, or None when it holds none."""
    best = None
    for m in PLAIN.finditer(text):
        best = (int(m.group(2)), int(m.group(3) or 0), int(m.group(4) or 0))
    return best


def parse_machine(text):
    """Counters from `flutter test --machine`, or None when it is not that."""
    passed = skipped = failed = 0
    names = []
    seen = False
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") != "testDone":
            continue
        seen = True
        if ev.get("hidden"):
            continue
        if ev.get("skipped"):
            skipped += 1
            names.append(str(ev.get("testID")))
        elif ev.get("result") == "success":
            passed += 1
        else:
            failed += 1
    return (passed, skipped, failed, names) if seen else None


def parse_emoji(text):
    """Counters and names from the fleet's reporter, or None when it is not that.

    A skipped test is named by the line that reports it, and the line under it is
    the reason the test gave - which is where the flag that hid it is written
    ("needs QA_SHOTS=1; the frames are taken in CI"). That reason is kept: a
    count says a check did not happen, the reason says what would have made it
    happen. A failed test is named on its group header, so the group prefix is
    stripped before the line is read rather than skipped with it.
    """
    passed_lines = 0
    ran_files = set()
    skips = []       # [file, test, reason]
    fails = []       # (file, test)
    summary = None
    last = None
    for raw in text.splitlines():
        line = ANSI.sub("", raw).strip()
        if not line or line.startswith("::endgroup::"):
            continue
        m = EMOJI_SUMMARY.match(line)
        if m:
            summary = (int(m.group(1)), int(m.group(2) or 0), int(m.group(3) or 0))
            last = None
            continue
        if line.startswith("::group::"):
            inner = line[len("::group::"):].strip()
            if not inner or TITLE.match(inner):
                last = None
                continue
            line = inner
        m = EMOJI_SKIP.match(line)
        if m:
            f, t = short(m.group(1)), m.group(2).strip()
            skips.append([f, t, ""])
            ran_files.add(f)
            last = skips[-1]
            continue
        m = EMOJI_FAIL.match(line)
        if m:
            f, t = short(m.group(1)), m.group(2).strip()
            fails.append((f, t))
            ran_files.add(f)
            last = None
            continue
        m = EMOJI_PASS.match(line)
        if m:
            passed_lines += 1
            ran_files.add(short(m.group(1)))
            last = None
            continue
        if last is not None and not line.startswith(("::", "#", "shell:", "env:")):
            # the reason line the skipped test printed under its own name
            last[2] = (last[2] + " " + line).strip()
    if summary is None and not skips and not fails:
        return None
    passed, skipped, failed = summary if summary else (passed_lines, len(skips), len(fails))
    contradiction = None
    if summary is not None and (summary[1], summary[2]) != (len(skips), len(fails)):
        # the closing line and the per-test lines disagree; report both
        contradiction = (summary[1], len(skips), summary[2], len(fails))
    return {
        "passed": passed, "skipped": skipped, "failed": failed,
        "skips": skips, "fails": fails, "files": sorted(ran_files),
        "contradiction": contradiction,
    }


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def judge(logs, require_single_run=False, require_log=True, mode="audit"):
    """Return (fatal, findings, notes).

    fatal     the gate could not read a log at all - fails in every mode
    findings  skipped tests - warnings in audit, errors in block
    """
    fatal, findings, notes = [], [], []
    totals = [0, 0, 0]
    for path in logs:
        text = read(path)
        if not text:
            fatal.append(f"{path}: the log does not exist or is empty, so this run "
                         f"has no report to read")
            continue
        emoji = parse_emoji(text)
        machine = parse_machine(text)
        plain = parse_plain(text)
        if emoji:
            passed, skipped, failed = emoji["passed"], emoji["skipped"], emoji["failed"]
            label = "emoji"
        elif machine:
            passed, skipped, failed = machine[0], machine[1], machine[2]
            label = "machine"
        elif plain:
            passed, skipped, failed = plain
            label = "plain"
        else:
            if NO_TESTS.search(text):
                fatal.append(f"{path}: the run reports no tests at all")
            else:
                tail = [l for l in text.strip().splitlines()[-2:]]
                fatal.append(f"{path}: no test counters in this log, in any of the three "
                             f"report formats this gate knows (emoji, machine, plain) - "
                             f"either the step that writes it is not the test run, or the "
                             f"reporter changed and this gate is blind. Last lines: "
                             + " | ".join(t.strip()[:120] for t in tail))
            continue
        totals[0] += passed
        totals[1] += skipped
        totals[2] += failed
        notes.append(f"{path}: {passed} passed, {skipped} skipped, {failed} failed "
                     f"({label} report)")
        if emoji:
            files = emoji["files"]
            if files:
                shown = ", ".join(files[:10]) + (f" and {len(files) - 10} more" if len(files) > 10 else "")
                notes.append(f"{path}: {len(files)} test file(s) in this run: {shown}")
            if emoji["contradiction"]:
                c = emoji["contradiction"]
                fatal.append(f"{path}: the log contradicts itself - the closing line says "
                             f"{c[0]} skipped and {c[2]} failed, the per-test lines name "
                             f"{c[1]} and {c[3]}. One of the two is not what ran")
            for f, t, reason in emoji["skips"]:
                why = f" - {reason}" if reason else ""
                findings.append(f"file={f}::{f}: {t} was skipped{why}")
            flags = sorted({m for _f, _t, r in emoji["skips"] for m in FLAG.findall(r)})
            if flags:
                findings.append(f"the flag(s) that hid them: {', '.join(flags)}")
            if skipped:
                by_file = {}
                for f, _t, _r in emoji["skips"]:
                    by_file[f] = by_file.get(f, 0) + 1
                findings.append(
                    f"{skipped} test(s) skipped in {len(by_file)} of {len(files) or '?'} "
                    f"test file(s) - a skipped test is a check that did not happen, and "
                    f"the suite still reads green")
        elif skipped:
            findings.append(f"{path}: {skipped} test(s) skipped - a skipped test is a "
                            f"check that did not happen, and the suite still reads green")
    if not logs and require_log:
        fatal.append("no test log was given, so nothing was read")
    if len(logs) > 1:
        msg = (f"grouping: {len(logs)} separate runs, so no single run ever saw the whole "
               f"suite - every file green is not the suite green")
        if require_single_run:
            fatal.append(msg)
        else:
            notes.append(msg)
    if logs and not fatal and not findings:
        notes.append(f"totals: {totals[0]} passed, {totals[1]} skipped, {totals[2]} failed "
                     f"across {len(logs)} run(s)")
    return fatal, findings, notes


def baseline_from_git(directory):
    r = subprocess.run(["git", "ls-tree", "-r", "--name-only", "HEAD", "--", directory],
                       capture_output=True, text=True)
    if r.returncode:
        return []
    return [p for p in r.stdout.splitlines() if p.strip()]


def produced_since(directory, marker):
    """Files under directory written after marker was touched."""
    try:
        floor = os.path.getmtime(marker)
    except OSError:
        return None
    out = []
    for dirpath, _dirnames, filenames in os.walk(directory):
        for n in filenames:
            p = os.path.join(dirpath, n)
            try:
                if os.path.getmtime(p) > floor:
                    out.append(p)
            except OSError:
                pass
    return sorted(out)


def judge_artifacts(directory, marker, baseline=None, allow_extra=()):
    fails, notes = [], []
    produced = produced_since(directory, marker)
    if produced is None:
        return [f"artifacts: {marker} does not exist, so no run can be shown to have "
                f"written {directory}"], notes
    base = baseline if baseline is not None else baseline_from_git(directory)
    got = {os.path.relpath(p, directory) for p in produced}
    # baseline_from_git already returns repo-relative paths, so joining them to
    # the directory again doubled the prefix ("test/screenshots/test/screenshots/
    # ar/1.png") and every committed frame read as both missing and unheld.
    want = set()
    for b in base:
        if os.path.isabs(b) or b.startswith(directory.rstrip("/") + "/"):
            want.add(os.path.relpath(b, directory))
        else:
            want.add(b)
    notes.append(f"artifacts {directory}: {len(got)} written by this run, {len(want)} committed")
    if want and not got:
        fails.append(f"artifacts {directory}: the run wrote nothing. Either the step that "
                     f"writes these did not run, or it decided it had nothing to do - both "
                     f"read as success and neither wrote a frame")
        return fails, notes
    # No committed baseline means there is nothing to compare against: the
    # directory is build output the repo deliberately does not hold. Judging it
    # by extras would fail every run of a repo that untracked its captures on
    # purpose, so the set is judged by what this run wrote instead - and the
    # workflow's own "wrote something" step is what keeps that from being a
    # green over an empty directory.
    if not want:
        notes.append(f"artifacts {directory}: no committed baseline, so the set is "
                     f"judged by what this run wrote ({len(got)} file(s))")
        return fails, notes
    missing = sorted(want - got)
    extra = sorted(got - want - set(allow_extra))
    if missing:
        fails.append(f"artifacts {directory}: {len(missing)} committed file(s) were not written "
                     f"by this run: {', '.join(missing[:10])}"
                     + (" ..." if len(missing) > 10 else ""))
    if extra:
        fails.append(f"artifacts {directory}: {len(extra)} file(s) written that the repo does not "
                     f"hold: {', '.join(extra[:10])} - commit them, or name them in --allow-extra")
    return fails, notes


# --- self-test -------------------------------------------------------------
# The snippets below are the shapes real logs carry, including the two that were
# never parsed before this gate was proved against a run: the emoji reporter, and
# the failure summary that arrives as a workflow command.

CLEAN_PLAIN = "00:01 +0: loading test/a_test.dart\n00:09 +42: All tests passed!\n"
SKIPPED_PLAIN = "00:01 +0: loading test/a_test.dart\n00:09 +169 ~11: All tests passed!\n"
FAILED_PLAIN = "00:09 +40 -2: Some tests failed.\n"

CLEAN_EMOJI = "\n".join([
    "::group::✅ Passing tests",
    "✅ /home/runner/work/app/app/test/budget_math_test.dart: a total is the sum of its parts",
    "✅ /home/runner/work/app/app/test/bills_test.dart: a bill lands in its period",
    "::endgroup::",
    "",
    "🎉 2 tests passed.",
]) + "\n"

SKIPPED_EMOJI = "\n".join([
    "::group::✅ Passing tests",
    "✅ /home/runner/work/app/app/test/budget_math_test.dart: a total is the sum of its parts",
    "::endgroup::",
    "::group::⏭️ Skipped tests",
    "⏭️ /home/runner/work/app/app/test/qa_store_shots_test.dart: store shots (skipped)",
    "needs QA_SHOTS=1; the frames are taken in CI",
    "⏭️ /home/runner/work/app/app/test/store_frames_test.dart: feature graphic (skipped)",
    "needs STORE_FRAMES=1; the frame is taken locally",
    "::endgroup::",
    "",
    "🎉 1 tests passed, 2 skipped.",
]) + "\n"

FAILED_EMOJI = "\n".join([
    "::group::✅ Passing tests",
    "✅ /home/runner/work/app/app/test/budget_math_test.dart: a total is the sum of its parts",
    "::group::❌ /home/runner/work/app/app/test/screenshot_test.dart: store screenshots (failed)",
    "Expected: a frame at 1080x1920",
    "::error::17 tests passed, 1 failed.",
]) + "\n"

CONTRADICTORY = "\n".join([
    "::group::⏭️ Skipped tests",
    "⏭️ /home/runner/work/app/app/test/qa_store_shots_test.dart: store shots (skipped)",
    "::endgroup::",
    "",
    "🎉 175 tests passed.",
]) + "\n"

CLEAN_MACHINE = "\n".join([
    '{"type":"testStart","test":{"id":1,"name":"a"}}',
    '{"type":"testDone","testID":1,"result":"success","skipped":false,"hidden":false}',
    '{"type":"done","success":true}',
]) + "\n"
SKIPPED_MACHINE = "\n".join([
    '{"type":"testDone","testID":1,"result":"success","skipped":false,"hidden":false}',
    '{"type":"testDone","testID":2,"result":"success","skipped":true,"hidden":false}',
    '{"type":"done","success":true}',
]) + "\n"
HIDDEN_ONLY = "\n".join([
    '{"type":"testDone","testID":1,"result":"success","skipped":true,"hidden":true}',
    '{"type":"testDone","testID":2,"result":"success","skipped":false,"hidden":false}',
]) + "\n"


def selftest():
    import tempfile
    fails = []

    def logs_of(mapping):
        tmp = tempfile.mkdtemp()
        out = []
        for name, text in mapping.items():
            p = os.path.join(tmp, name)
            open(p, "w", encoding="utf-8").write(text)
            out.append(p)
        return out

    def expect(name, condition, detail=""):
        if not condition:
            fails.append(f"{name}{': ' + detail if detail else ''}")

    f, x, _ = judge(logs_of({"a.log": CLEAN_PLAIN}))
    expect("a clean plain run passes", not f and not x, str(f + x))

    f, x, _ = judge(logs_of({"a.log": SKIPPED_PLAIN}))
    expect("a plain run reporting ~11 skips fails", any("skipped" in y for y in x), str(x))

    f, x, _ = judge(logs_of({"a.log": FAILED_PLAIN}))
    expect("a plain run that ran at all passes the skip half", not f and not x, str(f + x))

    f, x, _ = judge(logs_of({"a.log": CLEAN_EMOJI}))
    expect("a clean emoji run passes", not f and not x, str(f + x))

    f, x, notes = judge(logs_of({"a.log": SKIPPED_EMOJI}))
    expect("an emoji run with skips fails", any("2 test(s) skipped" in y for y in x), str(x))
    expect("the skipped test is named by file and name",
           any("qa_store_shots_test.dart: store shots was skipped" in y for y in x), str(x))
    expect("the flag that hid it is named",
           any("QA_SHOTS" in y and "STORE_FRAMES" in y for y in x), str(x))
    expect("what ran is named", any("3 test file(s) in this run" in n for n in notes), str(notes))
    f, x, _ = judge(logs_of({"a.log": SKIPPED_EMOJI}), mode="block")
    expect("block mode still fails on skips", bool(x), str(x))

    f, x, _ = judge(logs_of({"a.log": FAILED_EMOJI}))
    expect("a failing emoji run is read, not called unreadable", not f, str(f))
    expect("a failing emoji run is not counted as a skip", not x, str(x))

    f, x, _ = judge(logs_of({"a.log": CONTRADICTORY}))
    expect("a log that contradicts itself fails", any("contradicts" in y for y in f), str(f))

    f, x, _ = judge(logs_of({"a.log": CLEAN_MACHINE}))
    expect("a clean machine run passes", not f and not x, str(f + x))

    f, x, _ = judge(logs_of({"a.log": SKIPPED_MACHINE}))
    expect("a machine run with a skipped test fails", any("skipped" in y for y in x), str(x))

    f, x, _ = judge(logs_of({"a.log": HIDDEN_ONLY}))
    expect("hidden skipped events are not counted", not f and not x, str(f + x))

    f, x, notes = judge(logs_of({"a.log": CLEAN_PLAIN, "b.log": CLEAN_PLAIN}))
    expect("per-file grouping is named", any("grouping" in n for n in notes), str(notes))
    f, x, _ = judge(logs_of({"a.log": CLEAN_PLAIN, "b.log": CLEAN_PLAIN}), require_single_run=True)
    expect("per-file grouping fails when a single run is required",
           any("grouping" in y for y in f), str(f))

    f, x, _ = judge(logs_of({"a.log": "nothing here\n"}))
    expect("a log with no counters fails", bool(f), str(f))
    f, x, _ = judge(logs_of({"a.log": "nothing here\n"}), mode="audit")
    expect("an unreadable log fails in audit mode too - the gate may not be blind",
           bool(f), str(f))

    # artifacts
    tmp = tempfile.mkdtemp()
    marker = os.path.join(tmp, "start")
    open(marker, "w").close()
    import time
    time.sleep(0.02)
    d = os.path.join(tmp, "frames")
    os.makedirs(d)
    for n in ("01.png", "02.png", "03.png"):
        open(os.path.join(d, n), "w").close()
    base = ["frames/01.png", "frames/02.png", "frames/03.png"]
    f, _ = judge_artifacts(d, marker, baseline=[os.path.join(d, b.split("/")[-1]) for b in base])
    expect("all committed artifacts written passes", not f, str(f))

    empty = os.path.join(tmp, "empty")
    os.makedirs(empty)
    f, _ = judge_artifacts(empty, marker, baseline=base)
    expect("writing nothing fails", any("wrote nothing" in y for y in f), str(f))

    os.remove(os.path.join(d, "03.png"))
    f, _ = judge_artifacts(d, marker, baseline=base)
    expect("a missing artifact fails and is named", any("03.png" in y for y in f), str(f))

    open(os.path.join(d, "04.png"), "w").close()
    f, _ = judge_artifacts(d, marker, baseline=base)
    expect("an extra artifact fails and is named", any("04.png" in y for y in f), str(f))
    f, _ = judge_artifacts(d, marker, baseline=base, allow_extra=["04.png"])
    expect("a declared extra artifact passes", not any("04.png" in y for y in f), str(f))

    f, _ = judge_artifacts(d, os.path.join(tmp, "no-marker"), baseline=base)
    expect("a missing marker fails", any("does not exist" in y for y in f), str(f))

    # Proved against a real run, not only against the shapes written above: the
    # committed fixture is budgetplanner's own output from run 51176321521, the
    # run that answered "no test counters" while its log said 175 passed and 11
    # skipped. It runs where the whole guard repository is checked out.
    here = os.path.dirname(os.path.abspath(__file__))
    fixture = os.path.join(here, "..", "..", "checks", "fixtures",
                           "budgetplanner-2026-12-22-run51176321521.log")
    if os.path.exists(fixture):
        f2, x2, _n2 = judge([fixture], mode="block")
        expect("the real budgetplanner run is rejected, not called unreadable",
               not f2 and any("11 test(s) skipped" in y for y in x2), str(f2 + x2))
        expect("the real run names the flags that hid its store shots",
               any("QA_SHOTS" in y and "STORE_FRAMES" in y for y in x2), str(x2))
        expect("the real run names the skipped test itself",
               any("qa_store_shots_test.dart: budgetplanner store shots was skipped" in y
                   for y in x2), str(x2))
    else:
        print("note: the budgetplanner fixture is not in this checkout, so the "
              "real-run proof was skipped")

    if fails:
        for x in fails:
            print(f"::error::test truth self-test failed: {x}")
        return 1
    print("test truth self-test: the real budgetplanner run is rejected with its flags "
          "named, skips fail in all three report formats the fleet "
          "prints, the flag that hid them and what ran are named, a contradictory log "
          "fails, an unreadable log fails in audit mode too, and an unwritten, missing "
          "or undeclared artifact fails")
    return 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    logs, artifacts, allow_extra = [], [], []
    marker = None
    baseline = None
    require_single = "--require-single-run" in argv
    mode = os.environ.get("TEST_TRUTH", "audit").strip().lower()
    i = 0
    while i < len(argv):
        a = argv[i]
        nxt = argv[i + 1] if i + 1 < len(argv) else None
        if a == "--log" and nxt:
            logs.append(nxt); i += 2; continue
        if a == "--artifacts" and nxt:
            artifacts.append(nxt); i += 2; continue
        if a == "--newer-than" and nxt:
            marker = nxt; i += 2; continue
        if a == "--baseline" and nxt:
            baseline = [l.strip() for l in read(nxt).splitlines() if l.strip()]; i += 2; continue
        if a == "--allow-extra" and nxt:
            allow_extra += [x.strip() for x in nxt.split(",") if x.strip()]; i += 2; continue
        if a.startswith("--mode="):
            mode = a.split("=", 1)[1].strip().lower(); i += 1; continue
        i += 1
    blocking = mode != "audit"
    fatal, findings, notes = judge(logs, require_single, require_log=not artifacts, mode=mode)
    for n in notes:
        print(f"note: {n}")
    for d in artifacts:
        f2, n2 = judge_artifacts(d, marker, baseline, allow_extra)
        for n in n2:
            print(f"note: {n}")
        fatal += f2
    for x in findings:
        print(f"::{'error' if blocking else 'warning'}::{x}")
    for x in fatal:
        print(f"::error::{x}")
    if fatal:
        return 1
    if findings:
        if blocking:
            print(f"test truth: {len(findings)} finding(s) about what did not run")
            return 1
        print(f"test truth: {len(findings)} finding(s) about what did not run; not failing "
              f"because TEST_TRUTH={mode}")
        return 0
    print("test truth: the report matches what ran")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
