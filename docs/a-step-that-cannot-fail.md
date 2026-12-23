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
