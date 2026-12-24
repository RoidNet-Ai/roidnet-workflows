# A witness that cannot run must fail the run

Written 2026-12-24. Read this before adding a check that depends on a library,
a binary or a device.

## The shape

A check that cannot measure has three ways to behave, and only one of them is
safe:

- return "clean", which is a lie that compounds;
- return nothing and let the caller carry on, which is the same lie with fewer
  words;
- refuse, loudly, and mark the thing it was supposed to measure as UNVERIFIED.

The failure this note is about is the second one. An import that never fires, a
tool missing on the runner, a decode that throws inside a `try` that swallows
it - each produces a check that runs, prints something plausible, and measures
nothing.

## The rule

"I could not measure this" and "I measured it and it is cut" are different
findings and must never produce the same output. An unmeasurable frame keeps
its place in the set and is marked UNVERIFIED; the run fails. A frame measured
and found cut is deleted. If those two end up in the same branch, the lane
starts deleting frames it never looked at.

Put a guard at the top of the lane that asserts every witness is available -
the decoder, the library, the tool - and fail the run at the start rather than
per frame at the end, when the run has already spent forty minutes and half the
set is written.

## The proof

Give every check a `--selftest` that exercises each witness on the machine that
will use it, and run it first. budgetplanner's `check_bar_slice.py --selftest`
decodes a png, measures the geometry, judges ink and parses a dump; it prints
one line per witness and the lane treats a missing line as a failed run. Before
that existed, a run went green with the frame check blind: 34 frames, zero
measured, and a report that would have called them clean.
