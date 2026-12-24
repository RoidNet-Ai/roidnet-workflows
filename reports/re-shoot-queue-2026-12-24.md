# Re-shoot queue, 24 December

Three repos where a capture pass photographed the wrong thing. Each entry is one re-shoot, and in
each case one run clears two reds: the shared frame check on the committed set, and (where it is
wired) the repo's own duplicate gate. This is the list to work from; the per-repo detail lives in
the repo itself.

Verify any entry with the canonical check, run bare so the exit code is the check's:

    python3 checks/check_frames.py --only=shipping <store dir>
    python3 .github/scripts/capture_moved.py <store dir>

STALLED means the two files are the same bytes and cannot be exempted. SUSPECT means they are
near-identical pixels, and the caption test decides whether a slot is redundant or a screen is
missing.

## walkingplan

`fastlane/screenshots` (discovery returns that one directory). 5 STALLED, 2 SUSPECT.
- STALLED: en-US/raw 01, 08 and 09 are one 132,494-byte file three times; en-US/raw 03 and 10 are
  one file twice; ar-SA/raw 01 and 09 are one file twice.
- SUSPECT: ar-SA/raw 02/06 at 1.60%, ar-SA/designed-1179x2556 05/09 at 1.00%.

The repo's own `docs/capture-lane-open-defect.md` records the Arabic pass losing the app after the
disclaimer, with the resume steps. It also claimed the English pass was clean; that is corrected in
the file, because five of the ten English slots are one file written twice.

Two reds: the shared frame check on the committed set, and `gates.yml`'s "The committed store frames
are not one picture twice" (check_shots.py --recursive --duplicates-only), which names the same five
files. One re-shoot of the raw pass, with capture_moved in the lane so a stalled shot is refused as
it is taken, clears both.

## smallbusinessdeductions

The family slot is the full-library screen. Its capture came back as the home screen in both
languages, pixel-identical to 01-deductions, and the ar-SA fastlane slot 10 failed the same way
(en-US slot 10 differs by 2.63% and shows the library screen properly). `store/capture_repairs.md`
records it; `store/art_config.json` still declares family, which is correct - the config wants the
screen, the capture is what failed.

Reds: `fastlane/screenshots` ar-SA/designed/10 and designed-1179x2556/10 are pixel-identical to slot
01 (2 pairs, unexempted). `store/frames` is green: the two search pairs are SUSPECT and named in
`store/frame_exemptions.txt`. One re-shoot of the family screen clears the fastlane red and brings
family.png back into store/frames.

## realestateprep

`store/screenshots/en` (6 frames) has one SUSPECT pair: 04.png and 06.png at 0.43%. At that distance
the two frames are the same screen with slightly different content, so one of the two captions is
promising a screen that was never photographed. Read 04 and 06 against their captions before deciding
whether a slot is redundant or a capture is missing; if the caption test says the pair is two true
states, it is named in `store/frame_exemptions.txt` like any other. One re-shoot, or one exemption
with its evidence, clears it.

## Same class, not yet confirmed

satprep slot 09 (1.9%) and zakatcalculator 06_result2 were both read as capture failures earlier on
24 December. Neither is measured here with the STALLED/SUSPECT distinction yet, so neither is on the
queue as an entry - they are the next two to check, not two more entries to act on.
