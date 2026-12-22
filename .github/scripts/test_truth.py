#!/usr/bin/env python3
"""Fail a run whose test report is not the whole truth.

Two ways a suite goes green without having checked anything:

1. It says so, quietly. A test gated behind a flag (`skip: !flag`, or
   `QA_SHOTS=1`) reports as skipped, and the summary line reads `+169 ~11: All
   tests passed!` - passed, with eleven tests that never ran, all eight of them
   golden comparisons. budgetplanner on 22 December: 169 passed, 11 skipped,
   every golden failure behind QA_SHOTS.
2. It never gets the chance. movingday gates its capture behind
   `--dart-define=CAPTURE_MODE=true`, and the capture helper skips when its
   output already exists. A plain run writes nothing, skips nothing visible, and
   looks exactly like a run that succeeded. Two defensible behaviours producing a
   confident green over a directory that was never written.

So the gate has two halves. The first reads the run's own output and fails when
it reports any skipped test, naming how many and in what grouping. The second
compares the artifacts the run was supposed to write against the set the repo
holds, and fails when nothing was written, when a file is missing, or when the
set changed without the change being declared.

Usage:
    test_truth.py --log RUN.log [--log MORE.log ...] [--require-single-run]
    test_truth.py --log RUN.log --artifacts store/frames --newer-than /tmp/step-start
    test_truth.py --selftest

A run's log is whatever `flutter test` printed; both the plain summary and
`--machine` json lines are understood.
"""
import json
import os
import re
import subprocess
import sys

PLAIN = re.compile(r"^(\d+:\d+) \+(\d+)(?: ~(\d+))?(?: -(\d+))?:", re.M)
NO_TESTS = re.compile(r"No tests ran|0 tests? (?:ran|passed)", re.I)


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


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def judge(logs, require_single_run=False, require_log=True):
    """Return (failures, notes)."""
    fails, notes = [], []
    totals = [0, 0, 0]
    for path in logs:
        text = read(path)
        machine = parse_machine(text)
        plain = parse_plain(text)
        if machine:
            passed, skipped, failed = machine[0], machine[1], machine[2]
            label = "machine"
        elif plain:
            passed, skipped, failed = plain
            label = "plain"
        else:
            if NO_TESTS.search(text):
                fails.append(f"{path}: the run reports no tests at all")
            else:
                fails.append(f"{path}: no test counters in this log - the step that "
                             f"writes it is not the test run, or the run died before reporting")
            continue
        totals[0] += passed
        totals[1] += skipped
        totals[2] += failed
        notes.append(f"{path}: {passed} passed, {skipped} skipped, {failed} failed ({label} summary)")
        if skipped:
            fails.append(f"{path}: {skipped} test(s) skipped - a skipped test is a check "
                         f"that did not happen, and the suite still reads green")
    if not logs and require_log:
        fails.append("no test log was given, so nothing was read")
    if len(logs) > 1:
        msg = (f"grouping: {len(logs)} separate runs, so no single run ever saw the whole "
               f"suite - every file green is not the suite green")
        if require_single_run:
            fails.append(msg)
        else:
            notes.append(msg)
    if logs and not fails:
        notes.append(f"totals: {totals[0]} passed, {totals[1]} skipped, {totals[2]} failed "
                     f"across {len(logs)} run(s)")
    return fails, notes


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
    want = {os.path.relpath(os.path.join(directory, b) if not os.path.isabs(b) else b, directory)
            for b in base}
    notes.append(f"artifacts {directory}: {len(got)} written by this run, {len(want)} committed")
    if want and not got:
        fails.append(f"artifacts {directory}: the run wrote nothing. Either the step that "
                     f"writes these did not run, or it decided it had nothing to do - both "
                     f"read as success and neither wrote a frame")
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

CLEAN_PLAIN = "00:01 +0: loading test/a_test.dart\n00:09 +42: All tests passed!\n"
SKIPPED_PLAIN = "00:01 +0: loading test/a_test.dart\n00:09 +169 ~11: All tests passed!\n"
FAILED_PLAIN = "00:09 +40 -2: Some tests failed.\n"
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

    f, _ = judge(logs_of({"a.log": CLEAN_PLAIN}))
    expect("a clean plain run passes", not f, str(f))

    f, _ = judge(logs_of({"a.log": SKIPPED_PLAIN}))
    expect("a plain run reporting ~11 skips fails", any("skipped" in x for x in f), str(f))

    f, _ = judge(logs_of({"a.log": FAILED_PLAIN}))
    expect("a plain run that ran at all passes the skip half", not f, str(f))

    f, _ = judge(logs_of({"a.log": CLEAN_MACHINE}))
    expect("a clean machine run passes", not f, str(f))

    f, _ = judge(logs_of({"a.log": SKIPPED_MACHINE}))
    expect("a machine run with a skipped test fails", any("skipped" in x for x in f), str(f))

    f, _ = judge(logs_of({"a.log": HIDDEN_ONLY}))
    expect("hidden skipped events are not counted", not f, str(f))

    f, notes = judge(logs_of({"a.log": CLEAN_PLAIN, "b.log": CLEAN_PLAIN}))
    expect("per-file grouping is named", any("grouping" in n for n in notes), str(notes))
    f, _ = judge(logs_of({"a.log": CLEAN_PLAIN, "b.log": CLEAN_PLAIN}), require_single_run=True)
    expect("per-file grouping fails when a single run is required",
           any("grouping" in x for x in f), str(f))

    f, _ = judge(logs_of({"a.log": "nothing here\n"}))
    expect("a log with no counters fails", bool(f), str(f))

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
    expect("writing nothing fails", any("wrote nothing" in x for x in f), str(f))

    os.remove(os.path.join(d, "03.png"))
    f, _ = judge_artifacts(d, marker, baseline=base)
    expect("a missing artifact fails and is named", any("03.png" in x for x in f), str(f))

    open(os.path.join(d, "04.png"), "w").close()
    f, _ = judge_artifacts(d, marker, baseline=base)
    expect("an extra artifact fails and is named", any("04.png" in x for x in f), str(f))
    f, _ = judge_artifacts(d, marker, baseline=base, allow_extra=["04.png"])
    expect("a declared extra artifact passes", not any("04.png" in x for x in f), str(f))

    f, _ = judge_artifacts(d, os.path.join(tmp, "no-marker"), baseline=base)
    expect("a missing marker fails", any("does not exist" in x for x in f), str(f))

    if fails:
        for x in fails:
            print(f"::error::test truth self-test failed: {x}")
        return 1
    print("test truth self-test: a skip fails in both report formats, grouping is named, "
          "and an unwritten, missing or undeclared artifact fails")
    return 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    logs, artifacts, allow_extra = [], [], []
    marker = None
    baseline = None
    require_single = "--require-single-run" in argv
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
        i += 1
    fails, notes = judge(logs, require_single, require_log=not artifacts)
    for n in notes:
        print(f"note: {n}")
    for d in artifacts:
        f2, n2 = judge_artifacts(d, marker, baseline, allow_extra)
        for n in n2:
            print(f"note: {n}")
        fails += f2
    if not fails:
        print("test truth: the report matches what ran")
        return 0
    for x in fails:
        print(f"::error::{x}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
