# The bank order is frozen the moment a version ships

In asvabprep a learner's answered history is stored as **bank indexes** - the
state file's own comment is "Bank indexes answered wrong and not yet fixed". The
index is the identity of a question. That has one consequence that has already
cost a commit:

**Once a bank has shipped, its order cannot change.** No reordering, no inserting
a question in the middle, no deleting one. A new question appends to the end.

Any of those silently repoints every saved answer after the change. The learner
then sees their history attributed to questions they never answered, and nothing
in the app reports it: the review list simply shows the wrong questions, and the
stats frame counts answers against material the learner has not seen.

## What this costs when you forget

A generator change looked harmless - raise the answer range of a question family
from 2-6 hours to 3-7 so three wrong values fit below the answer. Same family,
same count, same position in the bank, different numbers. That is still a text
change under an index, so every saved answer at and after that index refers to a
question the learner was never shown.

The fix is not to freeze generators in amber. It is to solve the problem without
touching the question: the rank was fixed in the pool instead, with fractional
values a learner could plausibly be wrong about (1.5 hours, 2.5 hours), and the
question text did not change.

## Before changing any question that has shipped

- Adding a question: append it. Never insert.
- Removing one: leave a hole rather than closing it, or version the bank.
- Rewriting the text of one: the index now means a different question. Either
  accept that and version the store, or change only the parts the learner never
  answered to.
- Reordering a bank that has already shipped: this is a defect to find and
  report, not a refactor. Check whether any of the six exam apps did it.

## Two holes left open on purpose

**nclexrn's progress keying is unknown.** Its bank grew only ever upward
(190 -> 340 -> 540 -> 1,328), so nothing has been repointed yet, and no
`questionId` appears anywhere in its `lib`. Whether it keys by index or by id
could not be established. That matters the day someone deletes a question from
it, and not before - so read this before deleting one.

**faadroneprep's screenshots workflow fails in seconds with an empty log
archive.** A workflow that completes in seconds with no log reads like a passing
workflow in every summary that does not look closely - the same shape as a green
tick over a step that never ran. It is not a render that fails; it is a workflow
that does not run, and it needs its own look before anyone counts it as a route
to a new frame.
