# Seven steps that could not tell "nothing to do" from "could not do it"

All seven were found on 23 December, in one afternoon, in seven different files.
They are one defect wearing seven coats: a step reports success whether it did
its job or not, and the failure surfaces later as art, or as a green run, that a
person has to find by eye.

Written down because the individual fixes are small and the pattern is not, and
because a list of instances is the only thing that makes the next one visible
before it ships.

## The shape

A step has three possible outcomes: it did the work, there was nothing to do, or
it could not do the work. The third must be loud. Every instance below collapses
the second and third into a success.

## The instances

1. **`has_store_set` counted zero frames and exited 0.**
   A repo with a store set that rendered nothing read as a repo with nothing to
   render. *Fix:* the count is compared against what the set declares.

2. **`verify_rules.py` was written and called by nothing.**
   A check that exists, passes when run by hand, and is in no workflow. Green
   because nobody asks it. *Fix:* the step that calls it, and the drift step that
   names every copy.

3. **`record_insets` wrote a 0-byte sidecar behind `|| true`.**
   `adb shell dumpsys window | grep ... > file || true` matched nothing on the
   emulator, so 64 sidecars shipped empty and the composer fell back to its pixel
   guess on every frame. *Fix:* an empty sidecar stops the run and says which of
   the two it is - the query matching nothing, not a bar of zero rows.

4. **`hide_system_bars` wrote the immersive policy and never read it back.**
   Called on every run, the bars were in every capture. *Fix:* read
   `settings get global policy_control` and stop if it is not what was written.

5. **The drift verifier ran `--warn` under a step named as an assertion.**
   "Every copy of the frame check matches the canonical one" over a command that
   exits 0 whatever it finds. The log said `1 repos, 1 not identical or missing
   (warnings, not failures)` and the step was green. *Fix:* the step is named
   what it does - "Report any copy ... that differs".

6. **The composer cleared its destination and printed green.**
   A capture lane that shot fewer screens than the composer expected deleted the
   difference from the repo: 22 frames composed against 32 committed, ten frames
   gone, every line in the log about the frames it did write. *Fix:* refuse if it
   would write fewer frames than are committed (`ALLOW_SHRINK=1` to override),
   and write into `<dst>.staging`, swapping only when the set is whole.

7. **The capture lane's failure went through a pipe.**
   `bash tool/tablet_capture.sh 2>&1 | tee run.log` exits with `tee`'s status, so
   a script that stopped at its first frame with a loud message of our own making
   reported a green job and uploaded one frame as a set. *Fix:* `bash -o pipefail
   -c '... | tee run.log'`.

## The counter-example, from the same evening

The fix for "it cannot fail" is **not** "make every path fatal". The bills screen
in budgetplanner's capture lane has two markers - the title "Monthly bills", or
failing that the body line under it, because the Arabic app bar truncates the
title at 720dp - and the walk writes `expect_screen A || expect_screen B`. Making
`expect_screen` fail the run on a miss ended the process at A, so B was never
read. A fallback that cannot be reached is not a fallback, and it broke the one
screen the earlier runs had already proved needed two markers.

So a guard in a chain needs three outcomes, not two: this marker missed (return,
try the next), every marker missed (stop), and no fallback exists (stop). The
shape is `soft` then `hard`, per marker, and it generalises to every `||` chain
in the fleet - including the ones in the workflows.

## The rule this leaves

A step that measures something must state what it measured, and a step that
cannot measure must fail. Where a step is deliberately advisory - a report rather
than a gate - its name says "report", never "matches" or "passes".

## The step that shows green while the gate recorded failure

A gate can fail without its own step saying so, and then the run's step list is the
wrong place to look. travel.packinglist, 25 December: the Check run's step list shows
"Every shipped character exists in the app's fonts" as success, while the aggregate
step one later prints `7 gate(s) recorded, 1 not successful` and `gate-6 -> failure`,
and the job goes red. The gate writes its outcome to the shared JSON and the step's
exit code does not carry it, so a reader scanning green ticks finds nothing wrong and
a reader scanning the summary finds a failure with no failing step above it.

This is the same class as the `| tee` case, on the other axis: there the step said
green because the failure was swallowed, here the step says green while the summary
says failed. Either way the two disagree, and the reader trusts whichever they opened.

The instance, so it can be reproduced rather than believed:

- Workflow: `.github/workflows/flutter-check.yml` in this repository, gate `gate-6`,
  step name "Every shipped character exists in the app's fonts" (grep the id, not a
  line number - the file moves).
- Runs: RoidNet-Ai/travel.packinglist Check 51752977882 on `4f9063f` is green;
  51752352905 on `2517299` and 51752060157 on `a12139a` are the reds, and in both the
  step list shows that step as success while the aggregate reports `gate-6 -> failure`.
- What the gate found: `lib/main.dart`, the share string in `listText()`, carried
  U+2714 (a heavy check mark) and no shipped face has that codepoint. Fixed by making
  the markers ASCII, `[x]` and `[ ]`, in commit `4f9063f`; the gate was not exempted
  and it passes now.

So when a run is red and no step is: read the aggregate step's log for
`gate-N -> failure`, then find that gate's name in the workflow file rather than in
the step list. The number in the message is the gate id, not the step number, and the
two do not line up once a job has steps that are not gates.

## The grep this implies

`| tee` is how a long command gets logged, and every use of it turns a failing
step into a passing one. `|| true`, `2>/dev/null`, `|| exit 0`, `continue-on-error`
and a `--warn` flag under an asserting name are the same shape. Any workflow
whose step cannot fail is worth naming, and the check inventory owns that grep.
