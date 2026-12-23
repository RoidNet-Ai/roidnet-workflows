# Private repos cannot start a job: the account's billing, not the code

Written 2026-12-23. Read this before triaging a red check on a private repo in
RoidNet-Ai.

## What happens

Every workflow run on a **private** repo in this org creates its jobs and the
jobs never start: `runner_name` is empty, `steps` is empty, there is no log
blob, and the run fails within seconds. The annotation GitHub puts on the job
is the whole answer:

> The job was not started because recent account payments have failed or your
> spending limit needs to be increased. Please check the 'Billing & plans'
> section in your settings

Confirmed verbatim on public runs in this org on 22 December, where the run
pages are readable: RoidNet-Ai/asvabprep runs 51110022819 (16:29),
51175908894 (21:35) and 51176303523 (21:37). The same shape - job created, no
runner, zero steps, no log - is what every private repo shows.

## When it started

- Last successful run on any private repo: 2026-12-11T03:56:57Z (cmvbasics,
  gates.yml).
- The next run in that repo, 2026-12-11T04:01:03Z, failed with zero steps.
- Nothing private has started a job since. 1041 of the 1079 private repos have
  never produced a job at all; the other 38 last did before that timestamp.

Public repos keep running because public minutes are free. They are not
immune while the account is in the bad state: asvabprep (public) was blocked on
four runs between 15:25 and 21:37 on 22 December and ran normally at 00:22 on
23 December.

## What this means for a red check

A red "Check" on a private repo in this window is this block, not an analyze
error, not a failing test, and not a guard that needs an allow. Do not add
allows for it and do not "fix" the repo. The same applies to release workflows:
a build on a private repo cannot run until billing is settled.

## What fixes it

Billing on the org (Settings -> Billing & plans): a payment method that works
and a spending limit above zero, or the repo made public if its code may be
public. Nothing in a repo's settings is involved - `actions/permissions` shows
`enabled: true, allowed_actions: "all"` and the workflow files sit on the
default branch.
