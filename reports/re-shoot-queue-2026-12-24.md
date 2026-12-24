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

## smallbusinessdeductions - NOT a re-shoot. Corrected 24 December 08:48.

This entry said the family capture "came back as the home screen". That reading does not survive the
evidence, and it is corrected here rather than left for someone to act on.

The frames are not captured off a device. test/store_frames_test.dart is a widget test: it pumps the
widget it is given and writes the boundary. There is no timing, no emulator and no previous screen to
photograph, so a widget-test capture cannot stall the way an emulator pass does. And the shot is
`DeductionsTab(store: store, initialGroup: 'gifts')` while slot 01 is `DeductionsTab(store: store)`;
lib/features/deductions_tab.dart:35 reads initialGroup into _group and :40 filters on it. So the two
frames are 0.00% identical while the only difference between them is a parameter that is read and
used. Either the filter renders the same first screen at 440x956, or the parameter does not reach the
state - and the frames are identical either way.

What that means: the fix is in the app or in the shot's arguments, not in a capture pass. A re-shoot
reproduces it. The next step is to render the two shots with a different initialGroup and compare, or
to assert in the test that the family frame differs from slot 01 by more than the pair threshold -
which is a test that would have caught this before it shipped.

Still true: the ar-SA fastlane slot 10 is pixel-identical to slot 01 while en-US slot 10 differs by
2.63%, and store/art_config.json correctly still declares family.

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
