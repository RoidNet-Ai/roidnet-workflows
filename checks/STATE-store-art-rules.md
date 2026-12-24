# State: the store-art rules job

Branch `checks/store-art-rules`. Started 2026-12-22.

## Done
- `checks/store-art-rules.md`: the three rules that have bitten (crop boundary, capture size,
  declared frame count), each with the incident that put it there, and a line on what a script can
  and cannot check.

## Done since
- `checks/verify_rules.py`: hashes each repo's copy against the canonical file; accepts
  `store/screenshots/RULES.md` or, for a repo whose set lives under fastlane/, `store/RULES.md`.
- Copies in the eleven repos whose sets are mine: citation, renovationledger, pregnancy,
  rentledger, renewalguard, movingday, emergencybinder, homevault, coparenting, giftplanner, and
  pelvicfloortrainer (at store/RULES.md). ibsdiary, kneerehab and menopausetracker are another
  agent's sets and were left alone; they need the copy when that agent picks them up.
- The verifier has been shown to fail: one line appended by hand to citation's copy made it report
  DRIFTED and exit 1; restoring the copy made it report clean.

## The copies, and the one that would not go in
Ten of the eleven copies are pushed to their repo's main. homevault's is committed locally
(`72e9e2d`) but the push was rejected and merging origin/main hit an add/add conflict in
`store/screenshots/tools/set_config.py` - origin/main now carries its own copy of that file - so the
merge was aborted rather than resolved in a hurry. Resolve it by diffing the two set_config.py files
against the frames the merged tree renders, then push. Re-run
`python3 checks/verify_rules.py --fleet /tmp/repos` to see where the fleet stands: it also reports
MISSING for the repos that have no copy yet (asvabprep, collage.arabic, ehliyetsinav, ibsdiary,
kneerehab, menopausetracker, petrecords). Three of those are another agent's sets; collage.arabic is
mine and its copy is still to add.

## The frame-count rule, and the self-hash that went with it
- `check_frames.py` now counts a set against the frames its own `set_config` declares, per store and
  language, and fails with the missing file names. A set with no config to read is skipped, not
  failed.
- The self-hash guard is gone. `verify_check_frames.py` does the same job from outside and names the
  drifted copy instead of making every copy refuse to run, so keeping both made every canonical
  change a fourteen-repo wave for no gain. A canonical change is now one commit and a verifier run.
- Run over the whole fleet before the copies were pushed: every repo's set matches its declared
  count. It also caught homevault's `graphics/<locale>/search.png`, a 1290x2796 creative left in the
  feature-graphic slot when SEARCH was emptied; those files are deleted and the 22 real files
  re-render byte-identical (`2047875`).

## Not done
3. The frame-count rule in `check_frames.py`: read `store/screenshots/tools/set_config.py`, count
   the frames it declares per store per language, compare with the files present, and fail with the
   missing names rather than a count. Needs a `--repo` mode since the config lives in the repo.
4. Re-prove the verifier: break a copy on purpose, watch it fail, restore it.
5. Wire `verify_rules.py` into the same app workflow that runs `verify_check_frames.py` (see
   `a33000f` for the pattern), so a drifted copy fails CI rather than waiting for a reader.

## Why it stopped here
The run's time budget ran out. The doc is the part that had to be written by hand; the rest is
mechanical and safe to finish on this branch.

## Process, learned the hard way on 24 December

An agent pushes a branch and merges it; it never edits a file straight to a
default branch. On 24 December a seed line was removed from neetmcq by a
line-based deleter that mis-tracked a multi-line list, the broken commit went
straight to main because main is that repo's default, and it had to be reverted
there. On a branch the same mistake is a branch nobody merges; on main it is in
the history of a repo everyone reads. The tool was wrong - exact block
replacement plus a readback is the right one - but the route made it visible.
