# A check is tested by the way it is actually called

Written 26 December 2026, after three measurements in two days were wrong in the
same way. Each one was a true reading of something other than the thing being
measured, and each was reported as a fact before anyone else saw it.

## The three

**The wrong box.** A token copy was looked for in one sandbox's `/home`; the
vault was mounted in the other. `ls` returned nothing, and "the copy fails" was
reported three times across an afternoon. The token had been there the whole
time, and five patches went to another lane to be pushed.

**The stale clone.** A repo was reported to have no `store/` directory at all,
and therefore a check that could never pass. The clone was stale; the API said
the file was there at main and at the commit CI ran on. A shallow fetch that
silently fails looks exactly like a repo without the directory.

**The wrong invocation.** A probe of the gates passed every checker a repo path.
gate-23 does not take one: its workflow step asks `has_store_set` for the set
directories and calls the checker once per directory. Called the probe's way it
compared 0 screens and exited 0, and the probe called that blindness - "49 of 84
repos blind", which had to be retracted an hour later. Called the way CI calls
it, the same repo compared 11 screens.

## The rule

A check is tested by the way it is actually called, not by the signature it
appears to have.

Before reporting that something cannot see, cannot run, or is missing:

- run it from the place CI runs it, with the arguments the workflow passes, not
  the arguments its `--help` suggests;
- if the answer is "nothing there", ask what would have to be true for the
  instrument to be wrong, and check that first;
- prefer the source that owns the fact - the API over the clone, the mounted
  path over the assumed one - and say which one was read.

## And the reading side: parse a summary by its shape, not by one phrase

Three variants of the same mistake turned up in one morning:

- a parser that matched `(\d+) failed` and not `none failed`, so every healthy
  line in a gate's own summary parsed as "no measurement" - 84 repos reported as
  0 frames when the gate had measured 332;
- a count read from the wrong box, where the vault was mounted in the other one;
- a budgeted pass that began at the same alphabetical prefix every run, so it
  measured the same eight repos three times and each run reported progress.

A gate's summary line is a sentence with a shape. Parse the shape - the number,
the word that stands where a number can stand, the total - and when a line does
not match, say so rather than reading it as zero.

## The other half: make every gate say what it could not read

The class this was hunting is real even though the probe's number was not.
gate-21's own comment records the instance: pelvicfloortrainer writes `fastlane/`,
and a default of `store/screenshots` printed "no store set" for a repo with 200
frames in it - a green that meant nothing. The store-art lane's frame gate built
its list from one config key and printed "checked 0 frames" on a repo with 24
committed frames.

The shape every gate should have is the one gate-17 and gate-20 already print:

    not measurable here: 2 frame(s) in fastlane/metadata/android/en/images

It names what it looked for, where it looked, and that it did not measure. That
is a rule that needs no probe to apply: a gate that finds nothing says so, by
name and path, and never reports the nothing as a pass.

The probe is still worth building - a program notices what a person reading a log
does not. But it has to be built to the first rule before its verdicts can be
believed, which is what its own first run taught.

The rule now runs in three gates, and each of them prints three counts on every
run so a wall of greens cannot be totalled into a fleet that was checked:

    seed ids: 0 failed, 2 measured, 82 not measurable (22 no seed file, 60 whose
              seeds name no content id)
    zero seed: 0 failed, 13 measured, 71 not measurable (22 no seed file, 49 whose
              seeds carry no progress signal)
    empty state: 0 failed, 79 measured, 5 not measurable (4 not Flutter trees, 1
              with no home screen it can find)

The second count is the one worth reading. Before this, all three gates printed a
clean line for a repo they had not judged, and 84 of those lines added up to a
fleet nobody had checked - seed_ids had exercised its rule on two repos.

Eight of empty_state's thirteen came back on the first pass as a resolver bug, not
a repo fact: `=> const HomePage(` had the modifier read as the widget name, so the
walk started on 'const', found no such file and stopped. A gate that stops on a
name it misread and then reports that it found nothing is the whole of this
lesson. The selftest now fails without that fix.

One denominator note to keep beside these numbers: the 84 clones are 84 trees,
not 84 apps. exam-gates, omar2-audit-board, roidnet-dashboard and
roidnet-workflows-selftest are not Flutter apps, so any fleet figure that divides
by 84 divides by a number that counts tools as apps.
