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
