# Three notes from 24 December 2026, none of them tonight's work

Written down so they are there when someone has a week rather than an hour.

## 1. Does every caption in a set have a frame that satisfies it?

Measured on seven repos with duplicate frames: five of the seven had a caption promising a screen the set never photographs. realestateprep's frame said "588 questions across 7 rooms" over a question screen; satprep's said "revisit your mistakes" over a quiz; zakatcalculator's said "share your summary as an image" over the result screen. None of those is a duplicate in the 0.00% sense - each is a picture that does not support its own headline.

The duplicate check only finds this class when the wrong screen happens to be used twice. A check that would find it properly has to know what each caption claims and what each frame shows, which is a much bigger problem than comparing pixels: the caption is text, the frame is an app screen, and nothing in the repo links them except the compositor's own list. Worth doing, not tonight.

## 2. When a check's comment and its predicate disagree

check_frames.py said the Flutter debug ribbon is "about rgb(244, 67, 54)" and tested `r > 200 and g < 90 and b < 90`. dgsprep's brand orange rgb(201, 83, 34) passes that, so four correct Arabic frames were refused as carrying a DEBUG banner. The comment and the code disagreed and nothing compared them, so the check passed its own review while being wrong.

Fixed to closeness to 0xF44336, with a test that proves the narrowing both ways: the brand orange returns None and a synthetic ribbon drawn at the real colour is still caught. Any narrowing of a predicate should ship with that pair.

## 3. Duplicate detection flags state changes

The duplicate rule compares the middle band of two frames, so a frame that differs only by a typed query or a toggled control reads as 99.3% identical and is refused. Measured: real duplicates are 0.00%, state changes are 0.4-0.8%. smallbusinessdeductions' 10-search is the example - the query "المسافات" typed over the category section, which the app does filter (deductions_tab.dart:40).

Nothing changed here on purpose, and a threshold is the wrong instrument: the percentage does not separate the two classes. agecalculator's real duplicates differed by 1.6-1.9% because the caption differed, while smallbusinessdeductions' 10-search differs by 0.4-0.8% and is a true state. A threshold above 0.8 lets agecalculator's duplicates through; one below 1.6 flags every state change in the fleet. What separates them is whether the picture shows what the caption promises - the test a person applied by hand seven times in one night and got right seven times. So the pair stays a signal and a human resolves it.

CONSEQUENCE worth knowing: the rule currently blocks - check_frames.py:165 NEAR_DUP_BLOCKING = True, and :326 returns 1 when dups and that flag. So a set that keeps a true state-change pair stays red until someone decides, which is the price of the signal being real.

## A pair is a capture failure until proven otherwise (07:50)

Five same-screen pairs measured tonight, and four of them were one broken capture rather than a
redundant slot: realestateprep 06, satprep 09, zakatcalculator 06_result2, and smallbusinessdeductions
family.png - which was not a redundant frame at all but the full-library screen whose capture came
back as the home screen in both languages. Only learnarabic's 0.00% pair was a genuinely unnecessary
slot, and one of the two captions there was lying about what it showed.

The default the other way round is what produced a dropped frame on 24 December: the pair was read as
"two slots, one redundant", family.png was deleted as the redundant one (cbe90a1), and the screen it
was supposed to show went with it. store/art_config.json still declares family, which is the correct
state - the config wants the screen, the capture is what is broken.

So the rule now sits next to the stale-exemption rule in check_frames.py: a pair means the screen is
missing until the caption and the picture prove the slot itself is unnecessary. The re-shoot that
restores family also fixes smallbusinessdeductions' fastlane ar-SA slot 10, which is the same screen
failing the same way.

## A check's scope is part of its answer (07:46)

smallbusinessdeductions' frame check reported 2 pairs on store/frames and 2 more on fastlane/screenshots,
because the caller passes no store_sets and the shared workflow's default directory does not exist, so
the step falls back to discovery and measures two trees. Reporting "2 pairs" without naming the
directory was wrong for the repo even though it was right for the tree - the same defect as a fill
number quoted without the row it was measured on.

## Glyph coverage: the code points, read from the run logs (08:46)

The guard fails with the file and the code point, so no dispatch was needed to get the list. Read
from the failing step logs of the last red run in each repo:

- nclexrn (run 51371180159, job 158716174402): lib/core/answer_layout.dart U+011F U+0131;
  lib/core/widgets/roidnet_settings_section.dart U+011F U+0131 U+015F; lib/core/questions.dart U+2260.
- series7series63 (run 51371243482, job 158716394936): lib/features/quiz/results_page.dart U+2713 U+2717.
- yds (run 51371284477, job 158716546003): lib/features/quiz/results_page.dart U+2713 U+2717.

Two different faults under one label. U+011F, U+0131 and U+015F are Turkish letters: the app ships a
Latin face without the extended set, so it draws boxes on its own locale's alphabet. U+2713 and U+2717
are icons typed as characters - the fix is Icons.check and Icons.close, not a font hunt. U+2260 is a
comparison symbol in a string, which wants the same treatment.

smallbusinessdeductions no longer reproduces: its last three Check runs have the glyph step at
success (51512888382, 51511842672, 51510450401). The population is three repos, not four, and a count
taken before those runs would have sent someone to fix a repo that is already green.

## The same symptom has a different cause depending on how the frame was made (08:49)

A duplicate frame means one thing off an emulator and another out of a widget test.

An emulator pass that repeats a frame failed to navigate or failed to wait: the screen it owed was
never photographed, and a re-shoot is the fix. A widget-test golden that repeats a frame pumped the
boundary it was handed and drew the same thing twice, so there is no previous screen and no timing to
fail: a parameter did not change what was drawn, and a re-shoot reproduces it exactly.

smallbusinessdeductions is the second kind. The family slot is `DeductionsTab(store: store,
initialGroup: 'gifts')` against slot 01's `DeductionsTab(store: store)`; deductions_tab.dart:35 reads
initialGroup into _group and :40 filters on it; the two frames measure 0.00% apart at 1320x2868. The
fix is in the app or in the shot's arguments - and per the parent's rule, pick the change that makes
the frame useful rather than the one that merely makes it different.

The refusal already happens at the moment of production, which is where it belongs: the capture lane
runs capture_moved.py on the frames before the compositor, so a widget-test generator that writes two
identical frames is refused before any art is composed. Proven on the two real files: SUSPECT, 0.00%,
exit 1.
