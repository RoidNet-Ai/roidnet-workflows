# The store-art rules every set is held to

These are the rules that have actually bitten, kept here rather than in one repo's notes so every
app gets them. Each repo carries a byte-identical copy at `store/screenshots/RULES.md`, verified
against this file by `checks/verify_rules.py`; the repo's own `MEASUREMENTS.md` stays hand-written,
because that is where the geometry of that app is measured.

## 1. A crop boundary must not fall inside a paragraph

The first visible line of every card must start a sentence and the last must end one. A card that
continues past the frame edge reads as a scroll and is fine; a sentence cut at either edge reads as
a broken app.

This is an eye check. No checker you have will say a word: every pixel it measures is fine, the
card starts in a gap, nothing is sliced through its middle. renovationledger's Apple frame 2 shipped
a round opening on the orphan line "pending ones do not." because the app's own scroll had already
clipped that paragraph's first line and the crop landed inside it.

Check both languages, and do not treat clean Arabic as evidence: both bites so far were English
only, because a longer English paragraph overflows a card that Arabic's shorter copy leaves room in.

## 2. Shoot the documented capture size, and only that

Each store has exactly one documented capture pass, written in that repo's `MEASUREMENTS.md`. Two
numbers are in play and they are not the same number: the **capture window** is the size the widget
test shoots at, and the **shipped frame** is the size of the PNG that goes to the store.

- Apple, capture window: 1170x2900 in every repo. This is a harness window, not a store size.
- Apple, shipped frame: 1290x2796, which is what every Apple set in the fleet actually renders.
- Play, capture window: per repo (renovationledger 1170x1640 through CAPTURE_SUBDIR and SHOT_SIZE;
  giftplanner 1080x1920).

Apple's own screenshot specifications (App Store Connect Help, "Screenshot specifications",
https://developer.apple.com/help/app-store-connect/reference/screenshot-specifications/, read
2026-12-22) list 1290x2796 as an accepted portrait size for iPhone with Dynamic Island (large
display), alongside 1260x2736 and 1320x2868, and 1179x2556 for the medium display, which is the one
required class. The page's display-scaling note says a set uploaded at the highest resolution is
scaled down for smaller device sizes. 1170x2900 appears in no class on that page, which is why it
must never be mistaken for the shipped size: it is the window the capture is taken through.

A capture size that is not the documented one silently changes the set. Shooting renovationledger's
Play pass at 1080x1920 instead of 1170x1640 moved four of five frames while the harness, the
captions and every check stayed green. So: a re-shoot that changes frames you did not mean to touch
means the capture pass moved, not the app. Stop and find out which.

## 3. Count the set against what the config declares, not what is on disk

A harness that dies mid-set leaves something that looks like a set. homevault's render died after
English and before Arabic because an empty FEATURE block raised, and the half-set was not noticed
until later. The number of frames in `app-store/<lang>/` and `google-play/<lang>/` must equal the
number the app's `set_config` declares for that store and language.

A renderer must also refuse rather than skip: an optional block that is empty is optional, and a
block that is missing from the config is a configuration error, not an empty set.

## 4. A pinned day is only pinned if the capture runs the pin

seatingplan had a date seam before 22 December and it was inert. The seam took the real day unless
`CAPTURE_MODE` was defined, and nothing in the repo documented that define, so every plain capture
run drew the real day and nothing said so. Three of its goldens moved the moment the day was pinned,
which is how long they had been pictures of the day the test ran rather than of the app.

A seam that only fires under an undocumented define is not a seam, it is a switch nobody knew to
flip. Two things follow, and both are cheap:

- the pin must be settable from a test with no define and no environment variable, and the shot test
  must set it. seatingplan's is `Clock.debugPinNow`, set in the shot test; lessonplanner's is
  `package:clock` with `withClock`, which never needs an exemption because the direct read is gone.
- the day a shot is pinned to is a human choice, written next to the capture pass where the
  documented size already lives. It is not a value the test computes, because a value the test
  computes moves with the day it runs.

The screen most exposed to a drifting date is usually the one nothing photographs. examcountdown's
dial printed a countdown from the real day and had no capture at all, so no per-frame check could
have seen it. That is why the fleet gate for this class - `clock_seam.py` in roidnet-workflows, wired
into flutter-check - reads `lib/` for a direct `DateTime.now` instead of comparing goldens: a screen
with no picture has nothing to compare and everything to drift.

## 5. A frame is only as current as the capture it was cut from

Re-render before signing a set off, and compare at the canvas the set already ships at. A capture
that comes back byte-identical does not mean the frames do: ibsdiary's seam pinned the clock and the
captures reproduced exactly, and four frames still read 21 Dec, 20 Dec, 19 Dec while the capture
behind them read 22 Dec, 21 Dec, 20 Dec. They had been cut from an earlier day's capture and never
re-rendered, so the store art carried a date the app no longer produces, in both languages.

A set may ship at an older canvas the store still accepts - 1290x2796 and 1080x1920 here - and the
renderer's default moving to a newer size is not a reason to re-render. When the canvas is older
than the renderer's default, render at the shipping canvas for the comparison: the layout is
proportional, so the profile for that size is the same composition scaled. A comparison against a
frame at the wrong size says nothing about the frame that ships.

## 6. No dimension pinned to a device that can differ

The canvas numbers were the first case: a frame layout keyed to one phone's pixel size draws the
wrong composition on another, so every offset is measured on this app's own capture and written down
with the head it was solved on. The capture pass is the same rule and it bites harder, because a
capture that photographs the wrong screen still produces real pixels.

movingday and emergencybinder both placed their navigation taps at a hardcoded 390x844 - the size of
the Apple pass. The Play pass shoots at 360x640, so the tap landed below the app, hit nothing, and
five of the nine Play captures came back byte-identical to the home screen. Nothing failed: the
captures were real, the frames were real, and two of the five carried captions describing a screen
the picture did not show. The defect was found by reading a caption against its frame.

So: every coordinate a harness uses to reach a screen is read from the view it is shooting, never
from the device the file was first written for. `tester.view.physicalSize / devicePixelRatio` is the
size that pass actually has.

The general form, which is the whole lesson of this pass: a capture pipeline that silently
photographs the wrong screen passes every check that only asks whether the pixels are real. A set of
screenshots is a set of different screens, so two frames that show the same screen are a caption
with a lie on it - `check_frames.py` reports them as pairs (audit, not yet failing). It compares the
screen box rather than the file, because the captions differ while the screen underneath does not;
a byte hash of the whole frame does not catch this case at all.

## 7. A value that can be absent, defaulted or clamped will be all three

The general form of the day this file grew section 6. A number that may be missing gets a default; the
default gets a floor; the floor and the ceiling get a clamp; and by then the number is no longer the
thing it was measured from, while every frame it produces is made of real pixels. Nothing fails,
because nothing was ever asked to refuse.

Both halves of it shipped in the same fleet, in the same line: `phone_h = min(max(phone_h, floor), cap)`
in the canvas. The floor padded every Apple card by 22 px of blank paper. The cap cut the bottom fifth
off every Play frame - the tab bar and the last row were outside the card - and the check that found
it was written an hour earlier, by the person who shipped the frames.

The fix is never a better default. It is to refuse: a requested height is used as given, and a card
that does not fit is refused with the width that would fit it, so the next canvas change cannot
silently fit again. The same shape appears in a render output directory that nobody meant to commit:
`git add -A store` swept it in twice in one day, so the directory now writes a `.gitignore` for itself
and the fix does not depend on anyone remembering.

Two consequences worth carrying:
- A sweep that searches for the line as you remember writing it will miss the repo that wrote it
  differently. citation had the identical clamp with a local `floor` variable, so a fleet search for
  `pr["floor"]` reported "no clamp here" and it was correct only by seven pixels of headroom.
- A number with several sources has to be checked at each of them. Four renderers take the crop's
  bottom from a per-frame value, an app constant, or a row span; the crop is the same code, the
  number is not, and a fix wired to one variable name travels to one renderer.

## 8. A check that agrees with a renderer is not evidence

Both can compute the same wrong expression from the same assumption. `card_fill` looked for the card
where the renderer had placed it, and both used `phone_inset` - which is centred only while
`inset * 2 + phone_w` equals the canvas, and which flips sides in Arabic. A card 24 px off centre
survived the check because the check asked "is the card where the renderer put it" rather than "is the
card centred". Ask the second question: derive the position from the canvas and the card's own size,
and let the check and the renderer call the same function so they cannot diverge.

Two things that belong with it, from the same episode:
- a check that reports the position it expects is only as good as where that expectation came from.
  An expectation copied out of the renderer inherits the renderer's bug.
- an error message that names a value without naming which instance of it sends the reader to the
  wrong one. It cost five tuning cycles on a profile the failing frame never read.

The refactor this implies - one function computing the card's centre, imported by both the renderer and
the check - has to live in `canvas2`, which every app carries its own copy of, so `card_fill` importing
it fails on every repo that has not been updated. A `getattr` fallback that quietly uses the old
expression is worse than the failure. It is a coordinated change across the canvas2 copies and the
check, and it belongs at the start of a run, not the end of one.

## What is checked by a script and what is not

Scriptable: rule 7's card-height refusal and the crop gap assertion (in the renderer, where the crop and the capture are both in hand), rule 6's duplicate-screen audit (`near_duplicates` in `check_frames.py`), rule 2 (the documented size is a number in the config), rule 3 (declared count vs files
present), the banner and misfiled-graphic checks in `check_frames.py`, the card-edge strip in
`card_fill.py`, and the source half of rule 4: a repo with a golden at all and a direct
`DateTime.now` under `lib/` (`clock_seam.py` in roidnet-workflows, which fails the migrated repos and
warns on the rest until they are migrated).

A limit of that gate, worth knowing before anyone reads it as coverage: `clock_seam.py` looks for a
golden and for a direct date read under `lib/`. A repo whose store captures are pinned by the shot
test rather than by a golden reports "no golden, so nothing in it can drift with the day" - which is
true of its goldens and says nothing about its store captures. ibsdiary and menopausetracker read
exactly that way today. The captures are pinned by the harness, and no source scan can see a pin that
lives in a `--dart-define`.

Not scriptable: rule 1, and the other half of rule 4 - whether a seam that exists is a seam that
fires. Nothing in the source tells a live seam from an inert one; the repo's own shot test is what
proves it. Rule 1 is the reason every set is looked at frame by frame, in both languages, before it
is called done.

## Open question, not a fact: does a large-display upload fill the medium slot?

Apple's page says a set uploaded at the highest resolution is scaled down for smaller device sizes,
which reads as yes: one 1290x2796 set per language covers the required medium-display class too. It
is a submission-time behaviour, so it stays an open question until the first Apple upload through
our own hands settles it. If that upload asks for a 1179x2556 file of its own, the answer is one
more render pass at that size for whichever apps go to Apple, not a redesign.

## 9. A seeded state must be one the running app could reach

A store frame may show a populated app. What it may not show is a state the app
has no path to, and the seed in the capture harness is where that happens: the
harness calls `SharedPreferences.setMockInitialValues({...})` and the widgets
then draw whatever that map says, whether or not any sequence of taps could have
written it.

Two shapes of it, both real:

- realestateprep's harness builds its own answer maps in a loop and seeds them
  into `progress_v1`: fifty attempts, an exam 42/50 taken today, a daily count of
  14. The app's own writer bumps `attempts`, `correct`, `missedStreak` and
  `daily` together, once per answer (`recordAnswer`, app_state.dart:289), and
  `recordExam` writes only the result. So the seeded state is one the app cannot
  hold: fifty attempts means fifty answers, which means the day map totals
  fifty, not fourteen, and eight wrong answers leave eight entries in the missed
  queue, not two. Every number is individually plausible and the combination is
  impossible.
- movingday and emergencybinder seed `records` from a list the harness writes by
  hand. The app's own first run seeds a worked example from `assets/spec.json`
  (`seedExampleFor`), marks every record it writes with `example: true`, and sets
  `example_seeded` and `example_active` together; `clearExample()` removes
  exactly those records and sets `example_active` false (data/store.dart:147-205).
  The seed carries example content with `example_active: false`, which is the one
  combination the app cannot produce: the only route to that flag is the call
  that empties the records. To see this frame a user would have to clear the
  example and retype ten identical boxes.

The rule, in terms a generator can apply without asking:

1. **A seeded key must be a key the app writes.** A key the app only reads (or
   never mentions) means the frame draws a default while the harness believes it
   set something.
2. **A seeded value must be in the domain the app's writer produces**: a literal
   its writer stores, a number inside its clamp, an id that exists in its own
   content.
3. **A seeded blob must satisfy the arithmetic the app applies while writing
   it.** Where the app bumps two counters together, the seed's totals must agree.
4. **The harness may not author state.** A value the test computes itself - a map
   built in a loop, a hand-written list of records - is a fiction by
   construction, even when every field is plausible. If a frame needs populated
   state, the app ships the seeder (budgetplanner's `capture_seed.dart` writes
   through the app's own `Entry`, `Bill`, `SavingsGoal` and `Debt` types, gated on
   `AdConfig.captureMode`), and the harness calls it. Then the state is reachable
   by the only definition that matters: the app's own code produced it.
5. **A language pass is not a fiction.** Choosing which translation the frame is
   shot in is a capture decision, not a state the user had.

What a script can check, and what it cannot: `.github/scripts/seed_reach.py` reads
the seed and the app's write sites and fails on a key the app does not use, a key
only read, a blob field nothing reads, a literal contradiction, and a blob the
harness computes itself. It cannot prove reachability - a seed of literals can
still be a history nobody had - and it cannot evaluate arithmetic the harness
performs, so it fails those by construction instead of guessing. The rule that
covers what the script cannot is rule 4: state comes from the app, not from the
test.

The check counts a key as dead on strict absence only: the literal must appear
nowhere under `lib/` - not as a constant, not as a parameter, not as an
interpolation prefix. A reader that cannot see every write must not claim a key
is unused, so a key that appears anywhere in the app is not a finding. That
leaves the class small and certain, which is what a gate in audit mode over a
thousand repos needs.

Two things the check deliberately does not call defects. A map keyed by an id the
app generates - `tasks.t1`, `daily.2026-12-13`, `flags.due_date` - is reachable
by construction: the app makes those ids itself, so a seed that names ids is a
choice of which ones, not a state it cannot hold. And a seed in a test that never
draws a picture is a fixture, not a frame; the rule is about store art, so only
harnesses that render are judged.

Measured on 24 December over all 893 apps that carry a SharedPreferences seed:
630 clean, 261 with findings, 2 with no seed at all. 259 of the 261 carry only
`computed_seed` - a demo state the harness builds itself - which is a standard,
not a defect, and is not being swept.

The defect class came to eight apps: three are fixed, four are notes, and one
turned out to be this reader rather than the app (einbuergerungstest writes its
keys through a store wrapper, `s.set('exam_date', ...)`, which the reader did not
recognise until it was taught to).

- neetmcq `upsc_acc`, physicsformulas `x` and rosaryapp `nov_holy_spirit` seeded
  a key that appears nowhere in the app. Removed; the seeds now hold only keys
  the apps read.
- kpssales, learnarabic and series7series63 seed `locale`, a key their app never
  reads: the language lives in the progress blob as `localeCode`. No listed image
  is affected - the Play sets come from a different harness that seeds the app's
  own blob - so this is a note, not an edit: whoever next shoots
  `build/pw/paywall.png` by hand (or learnarabic's `saved_ar.png`) gets the
  device language, because the seed they think sets Turkish or Arabic does
  nothing.
- emeklilikhesap seeds `retAsOf`, which its `asOfProvider` reads and nothing
  writes; the provider's own comment says "overridden in tests", so the honest
  fix is the provider override the app was designed around, not a pref key.

The `examples_seeded` seeds removed on 24 December (coparenting, renovationledger,
giftplanner, six files) were removed on a static basis - no code under `lib/`
reads that key - and frame-neutrality has not been observed, because the machine
that made the change has no Flutter SDK. They were also, on the frame rule, in
unit tests rather than capture harnesses, so they were never frame defects. The
empirical answer arrives with giftplanner's next capture: if its frames come back
byte-identical the removal was free, and if they move, the reader was wrong and
one render said so.

## 10. A frame that could not be measured is not a clean frame

Three outcomes, three different outputs. A frame measured clean stays. A frame measured with a cut
is re-cut or deleted. A frame that could not be measured keeps its pixels, is marked `UNVERIFIED`,
and fails the run. The middle case must never be reported as the first: "14 of 15 pass" is a
sentence that names what was measured, not what was skipped.

Why it is a rule and not a preference, from 25 December:
- the composer's ink rule is `luma < 200`, and the row icons in these apps are luma 216. A gap in
  ink can hold five rows of the next icon, so "no ink at the edge" answered a question nobody asked.
  The container question - does the surface under the last row close - is a pixel test on the last
  twelve rows plus an eye on the frame.
- three of five real cuts that day were content *continuing* past the edge, which a line test
  passes. A check that only asks "is the last row complete" reports them clean.
- two absence claims were nearly made on one source. An absence needs two: the git tree for a path,
  pagination to exhaustion for a list, and the method named in the sentence.
- the same day, an Arabic frame was reported fixed from a composite panel in which the next panel's
  heading sat where the frame's bottom edge should have been. The rule that catches it: read the
  committed png, find the last row inside the card that carries text, name that text, and count the
  paper under it. A heading or a title as the last text means the frame is not fixed.

Scriptable: the twelve-row pixel strip and the paper count under the last text row, per frame, in
both languages, on the committed file rather than the render. Not scriptable: whether the last text
is a heading, a title or a finished sentence - which is why the count and the name are reported
together.

## 11. A render is not proof until it repeats

One render proves a frame was drawn once. It does not prove the frame is what the config produces,
and it does not prove it is not damaged.

Incident, 25 December, menopausetracker: a full render drew `app-store/ar/03` with a white block
below the card - about card-width, flush to the canvas's bottom edge, on the frame's own background.
The frame's config had not been touched in that run. The same config re-rendered byte-identical to
the committed frame, and six narrower runs of the same five frames were identical to it too. One
glitch in three full renders, so far.

Cause: `chrome --headless=new --screenshot` with `--virtual-time-budget=1500` takes the picture when
*virtual* time expires, which does not wait for an image decode or a compositor paint. A layer that
has not painted is simply absent from the picture. A white block is visible and got caught. The same
fault dropping a text layer produces a frame that is missing a line and looks like a perfectly
legitimate crop - that is the version that ships.

What to do:
- the composer passes `--run-all-compositor-stages-before-draw`, which forces every compositor stage
  to finish before the screenshot. Proved frame-neutral on the full set: byte-identical to the
  committed frames with and without it.
- a set that will ship is rendered three times, and all three must be byte-identical.
- bytes are not the whole test: the number of text rows per frame must also be identical across the
  three runs, because a dropped text layer changes the count without changing the rest.
- a run that disagrees with the others is discarded, not committed, and the frame it disagreed on is
  named in the report.

## 12. An offset must land in a band that is blank in the capture

A frame's offset is a row in the capture, and it is usually chosen by eye. The eye picks a row that
looks blank in the region it is looking at, which is not the same as a row that is blank in the
capture.

Incident, 25 December, petrecords: five of twenty-four frames began on a half-glyph. `app-store/en/04`
and `google-play/en/04` opened with "Setup" cut through; `app-store/ar/04` and `google-play/ar/04`
with "الإعدادات" cut through; `ipad/ar/01` with "خط الصحة" cut through. The offsets for those captures
landed inside the screen's own title. The title is the topmost ink in the capture, so the only blank
band above it is the screen's own top margin - every other candidate is blank only because the ink
that belongs there is above the crop.

Why it survived: every check in this lane read the bottom of the card. A slice at the top of a card
reads as a deliberate bleed - store art often bleeds the app under the headline - so the eye accepts
it and the measurement never looked.

What to do:
- choose the offset from the capture's own ink bands, computed, not by eye.
- read the TOP of every frame as well as the bottom: the first row inside the card that carries text,
  and what it says. A half-glyph there is a defect, not a bleed.
- when the offset is 0, say so and mean it: the card then starts at the screen's top edge and the
  screen's own title is in the frame.

## 13. The card is the canvas's visible line, not the composer's cap

A card's height comes from the composer's cap, but the canvas can cut the card before the cap is
reached, so the rows a frame actually shows are `min(card cap, canvas height - card top)`.

Incident, 25 December, petrecords: after sizing cards to the cap, `ipad/en/02` still ended on a sliced
"Weight check" row, because the iPad canvas cuts the card 48px before the card's own cap. Sizing to
the cap alone leaves the clip 48px below where the frame really ends.

Two more shapes of the same mistake, both measured on the same set:
- passing the image's height as the card height without the profile's `phone_scale` made every card
  clamp to the profile's floor: 454px of bare canvas under every frame.
- passing it with the scale but no crop put the card's bottom 453px short of the canvas on
  `app-store/en/03` - a slice traded for a hole, and neither is a frame.

What to do:
- read the cap back from the composer (`data-card-cap` in the HTML) rather than estimating it per
  profile: the cap moves with the headline, because the card's top is clamped to a band.
- compute the visible line, cut the capture to a blank row just above it, and pad the band's own
  dominant colour up past it, so the clip lands in paper. One pixel is not the band: sampling the
  centre pixel of a row a table crosses painted a dark olive strip under a card.
- measure the committed png: the card must reach the canvas's last row, and the last row carrying
  ink must have paper under it.

## 14. "Dead space under the card" is not a signal until it has been read

A scan that finds the card's bottom by walking the frame's centre column upward from the last
light row reports two different things as one: bare canvas under a card that closed, and a dark
app surface (a tab bar, a filled panel) sitting where the card continues. The second reads as
canvas, so the number is not a defect count.

Measured on 26 December, fourteen repos, 290 committed frames: the scan flagged 190 of them for
"dead Npx under the card", from 9px to 642px. Read at 1:1, one flagged frame was real -
kneerehab `google-play/ar/06`, where the card's rounded bottom edge is visible and about 240px of
uniform navy canvas sits below it - and the mode is known to be false on frames whose bottom is a
dark app surface.

What to do:
- use the paper count, not this: the number of rows between the last row carrying text and the
  card's bottom. 0 to 8 rows is the slice signature and produced four real defects in one
  morning; 40 or more is a clean end.
- a dead-space number is a question to ask of that frame, never a verdict. Read the frame, then
  say which of the two it was.
- where the canvas is dark and the card's paper ends, the card's own rounded edge is the witness:
  if it is visible, the card closed and what follows is canvas.

## 15. Two ways a frame can end, and only one of them is a defect

A frame that ends on a card has two shapes, and they must not be treated alike.

- **Sliced through content is a defect.** A text row, a glyph or a control with its bottom taken
  off by the frame's edge. The reader cannot tell what the row said, and the frame looks like a
  mistake even when the pixels above it are perfect. Fix the cut.
- **A whole last row with the surface continuing is not a defect.** The last text row is complete
  and the card, list or panel runs past the edge. A continuing surface is a normal scroll cue: the
  frame is honest that there is more below. Ruled on 25 December for a list card and confirmed on
  26 December for 34 attendance frames and both of ibsdiary's re-cut frames.

So the nearest blank row is the right place to end a crop even when it sits inside a panel's
padding, provided the content above it is whole. Do not hunt for a gap wide enough to be a
"real" gap between elements: that chases a shape the standard does not require, and on the
attendance set it would have re-cut 34 frames to satisfy a rule nobody had asked for.

The check that separates them is the paper count, not the shape of the surface: 0 to 8 rows
between the last inked row and the card's edge is a slice; 27 or more is a clean end.

### The app's own viewport is not the crop

Ruled on 31 December, for movingday's google-play/06, and the line that set was cut to.

**A row sliced by our crop is a fail. A row clipped by the app's own scroll viewport is the app.**

The test is the row's text, not the row's height. If the letters themselves are sliced, the crop is
wrong and the frame does not ship. If the row's text is whole and only its bottom padding runs past
the list's edge, inside a card that carries on - its own field, its Add button, its rounded bottom,
page paper under it - then the app is showing a list with more below it, which is what it is, and
the frame stays.

The case: google-play/06. The "Later" card's last visible row, B-04, has its text whole and only
its padding clipped by the list's own edge; the card continues and ends on its rounded bottom with
canvas under it. That frame ships. The counter-example was a row cut by a panel's bottom edge with
the card ending at that same edge, so nothing in the picture said "more below" - that one reads as
broken and does not ship. Every other cut in that set lands in a page-level paper row between two
cards, which is the stricter rule and stays the default.

### Incident: the band has to be blank, not white

Measured on attendance, 26 December. The first version of its composer port required the crop to
end on a row whose own colour was paper. Three frames had no white row within 700 rows of their
visible line, because the app's own screens are tinted there, so the search fell back to the last
white row it could find and cut those frames 700 to 1200 px early. The result looked deliberate -
a card closing well above the bottom edge, with a large empty band under it - which is exactly the
shape that survives review.

A blank band is the requirement; its colour becomes the padding. After the change every one of the
34 frames ended within two rows of its visible line, and the padding matched the section it
continued.

## 16. A verdict is a claim about the bands that were read, and the record names them

A frame is read at its two edges: the card top (200 px on a phone frame, 420 px on an iPad frame,
where 200 px is only ~129 logical px) and the card bottom (170-200 px). The band between them is
not read frame by frame; it is app content, and the size gate measures it.

- The read record (per repo, `store/screenshots/READS.md`) carries a `read` column naming those
  bands for every frame, so a verdict can be audited later instead of trusted.
- The crops are cut at full resolution and displayed scaled to 860 px wide - 0.65x for a phone
  frame, 0.42x for an iPad frame. That shows a glyph or a control with its edge taken off; it is
  not a 1:1 pixel read and the record must not say it is.
- **clean** means both bands are whole and the surface closes; **continuing** means both bands are
  whole and the surface runs past the bottom edge (rule 15); **sliced** means a row, glyph or
  control with its bottom or top taken off - a defect; **unread** means no line.

Why the two edges and not the whole frame: every defect this lane has found has been at an edge -
five sliced tops in petrecords, the cut rows in attendance and ibsdiary - and a whole-frame read at
1:1 does not fit a 290-frame sweep. A whole-frame read is still the better read when a frame is
being judged on layout rather than on its edges.

### A test that was tried and did not become a rule

Measuring each frame's first ink row and the height of its first ink block, and flagging anything
under 30 px, was tried on 340 frames on 26 December. It flagged 253 of them, including frames that
had just been read clean by eye (attendance google-play/ar headlines measured as 5 px blocks). Too
noisy to stand behind, so it is not a rule and it counts as no coverage at all.

## 17. Write every claim from the command's output, not from the intent behind it

A commit message, a record or a report describes what the tool printed, never what the run was
meant to do. The gap between the two is invisible to everyone downstream: the message is what gets
read six weeks later, and it is believed.

Three instances, all mine, all the same shape:

- **ibsdiary b9dc8eb.** The message said the composer flag was in `shot()`. It was not: the diff
  did not contain it, and it had to be added in the follow-up 8470125, then verified frame-neutral
  (6 App Store frames byte-identical). The port itself was real; only the sentence about it was
  ahead of the code.
- **menopausetracker's read record.** The provenance line named head `7583dee` when the committed
  head was `8edf3cb`. Nothing was wrong with the frames; the record simply carried a sha written
  from memory of the run instead of read back from `git rev-parse`.
- **frame_gates.py's docstring.** It said the dimension gate "reads every committed frame". As
  shipped it printed "checked 0 frames" as a clean line for 10 of the 14 repos, because it keyed on
  a declaration most of them do not carry. A check that reads nothing and reports clean is the
  worst version of this defect, because it manufactures confidence.

The fix is mechanical, so make it a step rather than a habit:

- A sha in a record comes from `git rev-parse --short HEAD` run against the tree being described,
  in the same command that writes the line.
- A commit message sentence about code comes from reading the diff (`git show --stat`, then the
  diff itself) before the commit, not from the plan that produced it.
- A count in a record comes from the artifact - the list the command printed - and a row borrowed
  from an earlier run says so on the row.
- When a message turns out to be wrong after it is pushed, correct it in the next message and in
  the record, and say which sha the correction belongs to. Silent corrections leave two
  contradictory records and no way to tell which one is the truth.

## 18. A tablet crop can close on a different row than the phone one

The offset is not the only value a store can disagree about. The row that closes a phone crop can
land inside a row's ink on the tablet capture, because the tablet layout puts the same rows at
different heights.

kneerehab's ipad/en/02 is the case. It took the App Store's bottom, 2325, and 2325 sits inside the
ink band 2298-2333 - so the crop ended mid-row, the card was sized to that crop, and the card's own
bottom border cut the glyphs of "Straight leg raises ten, twice" at y=2689 of 2752, 63px above the
frame edge. Nothing in the frame said "crop": it read as a card one row too short, which is the kind
of defect that gets re-cut by hand and comes back.

The shape that closes it is the one already used for offsets - a per-store, per-language table read
by the renderer:

```python
IPAD_BOTTOMS = {
    ("ipad", "program", "en"): 2370,   # blank band 2334-2409, 37 rows clear above, 40 below
}
```

and in `frame()`, after the offset lookup:

```python
    if profile == "ipad":
        offset = getattr(cfg, "IPAD_OFFSETS", {}).get(key, offset)
        bottom = getattr(cfg, "IPAD_BOTTOMS", {}).get(key, bottom)
```

The rule for when a tablet bottom is needed: measure the tablet capture's ink bands around the phone
crop's closing row. If that row is not at least 13 rows clear of ink on both sides, the tablet crop
needs its own bottom. Measure the capture, never the frame - a frame whose card closes inside the
canvas looks deliberate until the row under the border is read.

## 19. The cap bleeds 31px past the canvas, and the crop has to pay for it

`canvas2` sizes the card's cap as `H - phone_top + int(30 * W / 1290)` - that last term is a bleed
that pushes the card's bottom edge 31px below the canvas on a 1350-wide phone profile. The bleed is
deliberate: a card whose rounded bottom corner is drawn on the frame's last row reads as an
unfinished screen, so the composer runs the card off the edge instead.

The cost is that a card sized to the cap loses its last 31px off-frame by construction. Whether that
matters depends entirely on what sits there:

- If the crop's last rows are paper, nothing is lost and the frame reads as ending in the app's own
  background. Most frames are this case.
- If a control or a line of glyphs sits there, the bleed cuts it, and the frame is a rule 15 defect
  that no amount of re-cropping at the same height will close. menopausetracker's google-play/en/01
  shipped that way: the "Set the start date" button's bottom edge was the 31px, and the crop ended 18
  rows under the button's fill - 18 rows of paper against a bleed that eats 31.

What a port must do: keep the bleed, and make the crop pay for it. The crop must end at least
`ceil(bleed / (phone_scale * screen_w / capture_w))` capture rows below the last ink, and when the
capture has less paper than that, the crop is padded to the cap's height with the colour of the band
it ends in. The numbers for menopausetracker: 31 frame px is about 31 capture rows at that profile's
scale, so the crop closed at 1897 - 42 rows under the fill - and its 1740 rows map to a card of
exactly 1756, the cap, with nothing overflowing.

Moving one frame's offset until it happens to clear the bleed is the workaround, not the fix: it
works for that frame, leaves the next one to be found by accident, and the number it lands on is a
property of the bleed that nobody wrote down. Every repo in this family runs the same `canvas2` and
therefore carries the bleed - all fifteen do - and 2 of the 300 frames in the 26 December read had
content in the bleed band. Two in three hundred is exactly the rate at which a latent defect
survives a review that looks at whole frames instead of at the last 31px.

The open question, stated rather than decided: whether the bleed belongs in the cap at all, or
whether the composer should draw the card to the canvas's visible line and accept a bottom corner on
the last row. Removing it changes the look of every frame in every repo, so it is a decision for the
whole family, not for one frame.

### The reserve rule, as a requirement for the next port

This is the shape a port should ship with, rather than a rule a person remembers to apply:

1. Read the bleed from the profile at render time. It is `int(30 * W / 1290)` for the canvas being
   drawn, which is 31px on a 1350-wide phone profile and 48px on the 2064-wide tablet one. A port
   that copies "31" out of a phone frame is copying the wrong constant, and the error only shows on
   the tablet set.
2. Convert it to capture rows for that frame: `ceil(bleed / (phone_scale * screen_w / capture_w))`.
   That number is the paper the crop owes the bleed.
3. Measure the last ink row of the crop. The crop must end at least that many rows below it.
4. Where the capture does not have that much paper, pad the crop to the cap's height with the colour
   of the band it ends in - the median of the crop's last rows - rather than extending the crop past
   the content or shrinking the card. Padding to the cap keeps the card's height at the cap, so the
   bleed falls inside the padding and nothing is cut.

Why a requirement and not a preference: a frame that violates it looks finished. The card closes, the
row above is whole, the band reads clean - and the last 31px of a control is simply not in the frame.
Two of the three hundred frames read on 26 December shipped that way, in two different apps, and both
were found by reading the bottom band, not by any check.

What is deliberately not in this rule: a re-render of the fifteen repos that already pass. The census
taken that night is the reason. Ninety of the three hundred frames have the card reaching the frame's
bottom edge, where the bleed is live; nineteen of those carry dark pixels inside the card's last 31px,
spread over six repos (attendance 6, menopausetracker 5, kneerehab 3, citation 2, ibsdiary 2,
petrecords 1). That measure cannot tell a divider line inside a panel that legitimately continues from
the bottom of a glyph, and those frames' band reads are what cleared them. Nineteen is a strip to
look at, not a defect count, and it is not a reason to re-render three hundred frames for a defect
they do not have. The rule binds the next port and every new frame; the existing sets stay as read.

A commit message is the one claim nobody diffs. It is written in a shell, where a backtick or a
`$( )` is expanded before the message exists, so the text can lose the very words it is quoting -
one 26 December message said `plain  fails all 19 tests` because the command inside backticks had
been run and replaced by nothing. Write the message to a file and commit with `-F`, or quote the
heredoc, and then read it back with `git log -1 --format=%B` before pushing. The same rule as the
sha and the count: the claim comes from the text that landed, not from the text you meant to write.
