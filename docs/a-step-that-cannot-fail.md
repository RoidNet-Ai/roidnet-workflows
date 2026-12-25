# A step that cannot fail

Written 2026-12-23, after a day of finding the same defect in seven different
coats. Read this before writing a `run:` block that pipes anything.

## The shape

A pipeline reports the exit status of its **last** command. `cmd 2>&1 | tee log`
exits with tee's status. tee succeeds having read nothing, so the step reports
success and the log holds the failure message nobody reads.

    set -o pipefail; false | tee log   # exits 1
    false | tee log                    # exits 0

That is the whole defect. It has been found in capture lanes that stopped after
one frame, in audits that failed while reporting the fleet clean, in a simulator
build that failed and left the next step screenshotting whatever was on disk, and
in a weekly sweep that compared nothing.

## The worked example

canadacitizenshiptest, workflow_dispatch of screenshots.yml, run 51341715870 on
sha a8488c8. The step "Capture and frame every language" pipes its test into tee,
and the frame build comes after it in the same block:

    ✅ store screenshots light
    store shots: lang=en frames=12 dir=/tmp/storeshots
    🎉 1 test passed.
    ##[group]frame en
    Traceback (most recent call last):
      File ".../tools/build_frames.py", line 7, in <module>
        from PIL import Image, ImageDraw, ImageFont, ImageFilter
    ModuleNotFoundError: No module named 'PIL'
    ##[error]Process completed with exit code 1

The test passed and wrote twelve captures; the frame builder then died on a
missing dependency. Before `set -o pipefail`, that pipeline exited with tee's
status and the step reported success. It was also the only run of that workflow
in the repo's recent history: the lane had never run, and if it had run it would
have said it worked.

Two classes in one place - a step that cannot fail, and a lane nobody triggers.

## The funnel

Do not sweep. Narrow, and write the numbers down at each step so somebody else
can check them:

1. **Total hits.** Every `run:` block with a pipe and no pipefail. Grep finds
   these, YAML finds them better: read the block, not the line.
2. **Capable of being a defect.** Is the left side a real command? `echo ... |
   sudo tee /etc/udev/...` cannot fail on the left and is not a defect. On the
   public fleet this step took 701 hits to 507.
3. **The reader that hides a failure.** tee, head, tail, cat, sort, wc, sed, awk,
   cut, tr all exit 0 having read nothing. grep does NOT: it exits 1 when it
   matches nothing, which is why `unzip -p ... | strings | grep -c key` is a
   working check with no pipefail. This step took 507 to 301.
4. **Whether the pipeline's status is what the step reports.** A pipeline inside
   `$(...)` feeds a variable; a pipeline followed by more statements is not the
   block's verdict; a printing step's last line is a print. This step took 301
   to 23.
5. **Whether anything depends on it.** Of the 23, one was a build whose failure
   was swallowed and 22 were steps that print what they found. This step took 23
   to 1.

## Rules that came out of it

- Fix with `set -o pipefail` at the top of the block, or `shell: bash`, which
  implies it. Never `|| true`: that is the same defect wearing the fix's clothes.
- Leave `echo | sudo tee` alone. It cannot fail on the left.
- Leave a pipeline whose last command is grep alone, and say why in a comment, so
  the next person does not "tidy" it into head and break a working check.
- A step in a `workflow_dispatch`-only workflow is latent: the fix is real and
  the proof needs a deliberate run. Say so when you land one.

## What this is not

It is not a reason to add pipefail everywhere. `cmd | head -1` in a substitution
is often deliberate and pipefail can change behaviour for the worse. The defect
is narrow: the pipeline IS the check, and its last command cannot fail.

## Five times in three days, and the paragraph that stops the sixth

The pipefail sweep was the first instance, not a special case. Between 23 and 25
December the same defect turned up five times in this fleet, each time inside
something that was supposed to catch it:

1. **A step that reports the last command's status.** `cmd | tee log` exits with
   tee's, so 29 steps across 12 repos and the shared workflow were green while
   the log underneath them said the tests failed. Fixed with `set -o pipefail`,
   and now guarded by `.github/scripts/tee_pipefail.py`, which is blocking and
   counts an `echo | sudo tee` as a write rather than an offence.
2. **A rule that enforces its own mirror image.** travel.packinglist's test
   required every intl format to carry 'en', to keep the digits Latin. It did,
   and it would have passed an Arabic screen saying "Dec" forever. Replaced by
   `.github/scripts/date_locale.py`.
3. **A guard whose own test was red.** `gate_wiring.py` joined a gate to GATES on
   24 December and did not add it to its hand-written fixture, so the selftest
   failed on main for a day and every app's "the guard still catches what it is
   for" step went red with it. The fixture now names a missing gate instead of
   reporting the workflow as unwired.
4. **A step that stops the ones behind it.** `dart format --set-exit-if-changed`
   failed first in travel.packinglist's fast lane, so `flutter test` and the
   analyze count never ran, and an analyzer info sat behind it unrecorded. A
   failing early step is not a green later step; read the whole job.
5. **A step that cannot fail on the thing its name suggests.** The shared
   Analyze step runs `--no-fatal-infos` with `continue-on-error`, so "Analyze:
   success" said nothing about infos. A commit was reported as green with
   "1 issue found" in its own log. It is now named for what it checks and prints
   the count without gating it.

The pattern is one sentence: a green that does not mean what its name says.
Every one of the five was found by reading the step rather than the summary, and
none of them would have been found by a run that passed. When a check is added,
say what it does not look at, and when a green is read, ask which command's
status it is.
