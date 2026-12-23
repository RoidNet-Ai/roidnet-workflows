# The store-frame checklist

Given by the user through main on 22 December 2026, after two delivered sets were
rejected. Every frame of a set is checked against this at full size before the set
is posted - every frame, not a sample, and not by file size or hash. A frame that
fails is fixed or named before posting. A set that arrives clean the first time is
worth more than three that come back rejected.

1. **No commercial wording.** No price, "free", discount, sale or paywall wording
   anywhere, including inside the photographed screen.
2. **Latin digits only.** Never Arabic-Indic digits.
3. **Nothing cropped or covered.** No title, row, card or chip cut by a frame edge,
   the bottom bar or the bezel.
4. **No duplicated word, no box or tofu glyph** where a character failed to render.
5. **No phone number and no RoidNet name** in any image.
6. **Every figure matches the real app.** If the app would compute 350/400, the
   frame says 350/400.
7. **iPad frames fill width and height** with a real tablet layout: no narrow
   column, no stretched phone layout, no large empty area at the bottom.
8. **Exact counts and sizes** for the platform and the language.
9. **Real screens from the current build**, and the screen's own language matches
   the set's language.
10. **Each title matches the screen it sits above**, and no screen is used twice in
    one set.
11. **No visible text cursor**, no empty form field in a frame that shows a form.
12. **No direction-garbled text.** No ".cents", no reversed fragments, no link
    truncated with an ellipsis.
13. **A state label agrees with the noun it sits on.** If one label serves more
    than one noun, the key carries the noun: «مدفوعة» on إيصال, "Pagada" on
    "Recibo", "Payée" on "Reçu" is the defect this line catches. The durable fix,
    for whoever builds the next app: a key like statusPaid with the noun supplied
    by the caller will always do this, so the template either keys per
    state-and-noun or uses a form that carries no gender.
14. **Header and search:** both phones fully inside the image, nothing cut at the
    edge.
15. **The card is never shorter than the crop it holds.** A frame's card height is
    the crop's own height, `phone_h = max(crop_height, shared_bottom - phone_top)`,
    never a shared bottom line that overrides it. A shared value that wins over the
    thing it was meant to hold clips the last row of the screen, which reads as a
    card cut at the frame edge.
16. **Every privacy answer appears twice, and the two agree.** The sheet carries the
    answer as prose and again in the paste-ready block, written at different times
    from the same facts, so the two are compared row by row, in both languages,
    before a package is called finished - not skimmed, compared. The dashboard's
    dated line ("Checked 2026-12-19: Tracking 0, Linked 0, Not Linked 9") is the
    authority; the prose is what gets corrected to match it. It has shipped once
    already: attendance, citation, ibsdiary, kneerehab, medicationreminder,
    menopausetracker, postpartumrecovery and the three ledgers each said, in Arabic,
    that device identifiers and purchases are linked to the user, against a paste
    block ticking zero linked boxes and nine not linked; petrecords,
    renovationledger and weddingledger carried "not linked: no" directly above that
    list of nine. A reviewer does not have to prove which answer is wrong; noticing
    that the two disagree is enough.
17. **Every caption's claim is visible in the frame it sits on.** A caption naming a
    feature the captured screen does not show is a defect, however clean the crop,
    correct the text and right the size - it is only wrong against its own words,
    so no size, colour or banner check can catch it. The claim is checked against
    the pixels inside the card, not against the app: if the caption promises export
    and the frame stops above the export card, the frame is wrong, not the caption.
    Shipped once already: rentledger's Arabic Play settings frame was cut at a band
    above the Your-data card and carried "دفترك يخرج ملفاً تملكه" (your ledger leaves
    as a file you own) over a screen showing only language and currency. Caught on
    the last read of the sixteen, by reading each caption back against its frame.

## Musa's five rejections, mapped to what runs now

Written 23 December 2026, after five rejections that each named a defect our own check had passed:
clipped rows, covered rows, hidden titles, empty space, duplicate frames. The rule from that was that
every set is audited frame by frame against these criteria before it is posted. A rule that depends on
someone remembering is worth nothing, so this is what actually stops each one today.

| Criterion | Gate | Where it runs | State |
| --- | --- | --- | --- |
| Clipped rows | `card_fill.py` **width**: the card measured against `screen_w * phone_scale`, failing a card narrower than the capture it holds | `card_fill_gate.py` in the shared `flutter-check.yml`, every app | audit by default (`CARD_FILL=block` flips it); the top and bottom bands are *reported, not failed* |
| Clipped rows, the crop decision | none - a crop that stops mid-row is a choice the person who made it judges | - | **eyes**, see rule 1 and rule 15 |
| Covered rows | none | - | **eyes**: no pixel test tells a row the app's own bar covers from a screen that is correct |
| Hidden titles | none | - | **eyes**: a title cut by an edge is the same ink-at-the-edge question as a clipped row |
| Empty space | `card_fill.py` **strip**: a run of paper columns beside the capture, over half the card's width | `card_fill_gate.py` in the shared `flutter-check.yml` | audit by default; a blank band at the *bottom* is reported, not failed |
| Empty space, the bottom band | none | - | **eyes** |
| Duplicate frames | `check_frames.py` `near_duplicates`: two frames in one set whose screen box matches, now blocking | the render, which refuses to finish; **not in CI** | blocking since `eb22ae0` |

Two things this table makes plain, and they are the gap rather than the checklist:

1. **`check_frames.py` never runs over a committed set in CI.** `flutter-check.yml` runs
   `verify_check_frames.py`, which proves the repo's *copy* of the check matches the canonical one -
   it does not run the check on the frames. So the duplicate-screen rule, the banner check, the
   declared-frame count and the misfiled-graphics check all fire only when a person runs the render.
   The rule is blocking and the surface it runs on is a local command.
2. **A commit that touches only `store/screenshots/` triggers no check at all.** The app's
   `check.yml` filters on `ios/`, `android/`, `lib/`, `test/`, `pubspec*` and
   `analysis_options.yaml`; frames alone match none of those paths, so the store gates in the shared
   workflow do not run for the commit that changes the store art. This is the shape of the
   `prices`/`free` defect that shipped in a dozen apps: the gate existed and the commit that needed
   it did not run it.

For the two habits that a script could cover, this is the gate that would cover them, named and not
built: an ink-at-the-edge test on the card's inner boundary - fail when the first or last row of the
card's content area carries ink that continues past the edge, which is one test for both a clipped
row and a hidden title, and it is the measurement `card_fill.py` already takes of those bands, turned
from a report into a verdict. The bottom-band share is the same shape and could ride the same change.

Covered rows stay a person's question. So do the two criteria that no pixel test reaches at all:
whether a caption's claim is visible in the frame under it (rule 17) and whether the screen's own
language matches the set's.

## The header placement

The header is the first marketing line a store shows, and it is a designed image rather than a crop,
so it has its own rules. `checks/make_header.py` makes one in every locale a listing carries, from the
listing's own copy, and refuses to draw anything if the copy trips the banned-token gate.

- **The pill carries the app's store title, shortened to the part that identifies it - never an
  invented label.** The listing title sits directly above the header on the store page, so repeating
  it in full is redundant as well as too long: invoice's title is "Invoice Generator & Receipt" and its
  pill reads "Invoice Generator"; realestateprep's is "House Tour: Real Estate Exam" and its pill reads
  "House Tour". A pill that says something the listing does not is a mismatch a reviewer notices.
- **The headline is the app's own reviewed copy, and once the description is more than one sentence it
  is the description's first clause.** Never a line written for the image: inventing a punchier
  headline in seven languages is where a mistranslation comes from.
- **The ground comes from the app's own palette**, and where the icon and the field disagree the field
  moves, because the icon's colour is fixed by the app. discountcalc's first header put a saturated
  blue icon on the app's saturated red field and read as two brands; the field is now a deep shade of
  the icon's own hue with the red kept as the accent rule. Where the app already names a header colour
  - realestateprep's `emeraldDeep`, labelled "header / blueprint bg" in its theme - use it.
- **Copy passes the banned-token gate before anything is drawn**, the same rule the frames are held to,
  because a header sits exactly where a store shows a marketing line.

Two exemptions, and they are different questions rather than one:

**The title is a name, not a claim.** An app may be *named* something the gate refuses - "Discount
Calculator" trips *discount* - because a name is an identity rather than an attribute. `make_header.py`
checks the title against a narrower rule (a price, "free", a trial, premium, subscription, #1, best)
and the headline against the full gate.

**A string may carry a functional word, but only as an exact string somebody read.** A discount
calculator computes a final price and a saving, so "Saving and final price for any percent, plus a
table of cuts." and its Arabic are allowed - as an allowlist entry keyed on the exact string, naming
the app, the string and why the word is computational there. Not a word-level carve-out: the moment
*price* is allowed as a word, "the price is free" passes, and that is the sentence the rule exists to
stop. A new string is refused by default and a person adds it deliberately. Keep the list short, and
review it whenever this checklist changes - an allowlist that grows quietly is how a gate stops
meaning anything.

## Export sizes

Read from the stores' own pages. A frame that is not one of these sizes is not a
store asset, however good it looks.

**Google Play, phones**
- 9:16 or 16:9 only. 2 to 8 screenshots.
- Each side 320 to 3840 px, file under 8 MB.

**Google Play, tablet and Chromebook**
- At least 4 screenshots. 1080 to 7680 px per side. 9:16 or 16:9.

**Google Play, shared assets**
- Feature graphic 1024x500.
- Icon 512x512 PNG.

**Apple, iPhone**
- 1320x2868 portrait. 1260x2736 and 1290x2796 are also accepted.
- No alpha channel.

**Apple, iPad 13-inch**
- 2064x2752 portrait.

**The rule when a canvas does not fit:** recompose the canvas at the size the
store wants and extend the background sideways. Never stretch the frame and never
crop the app to make it fit. A capture that is 9:20 (1080x2400, for example) is
not a Play asset as it stands: rebuild the canvas at 1350x2400 with the
background extended, and render Apple at 1320x2868 from the same capture.

Check it per file, not per repo: one canvas size in the harness does not prove
every PNG in the set is that size, and a hand-placed frame can differ.

## No debug banner, and a check that proves it

Flutter draws a debug banner in a debug build: a red-bordered white ribbon across
a top corner, with the word DEBUG on it, rotated 45 degrees and half covered by
its own ribbon. It is not part of the app and it must never be in a store frame.
It is the first thing a reviewer sees and it marks the image as unfinished.

- The app usually turns it off. `MaterialApp(debugShowCheckedModeBanner: false)`
  in `lib/app.dart` is the app's job.
- A capture harness that builds its own `MaterialApp` has to set the same flag.
  A harness that forgets it produces frames that are correct in every other way
  and fatal in this one. It only shows on a frame that starts at the app's row 0,
  which is usually the home frame, so a set can look clean and still carry one.
- A flag can be dropped again by the next person, so the render checks pixels:
  `store/screenshots/tools/check_frames.py <out dir>` fails when it finds the
  ribbon's border, a thin line of saturated red at 45 degrees at least 140 px
  long. The render calls it and refuses to finish when it flags a frame.

Check it per file, on the rendered PNG, not on the harness source.

## How this sits next to the other checks

- `store-art-findings-2026-12-21.md` section 10 is the crop standard: nothing may be
  cut, and a tight frame is reported rather than failed.
- Section 11 is the clock and the branch: a frame that reads the wall clock is only
  correct on the day it was shot, and `captures_commit` must be the head the
  captures reproduce at.
- This list is what a person sees. The other two are what a program can prove. A
  set needs both, and passing the program does not excuse failing the eye.

## The crop starts above the first heading, not under the brand line

Every frame crops the capture at a row so the card opens on the page's own heading
with nothing sliced above it. The rule is not "just under the brand line" - that is
only what it looks like on a page that carries the brand line, where the heading is
the second band of ink.

Read the capture's ink bands before choosing the row. The bands are the groups of
rows that carry ink, in order, and the crop goes in the gap above the first band that
belongs to the page's content:

- A page with the brand line: band 1 is the brand line, band 2 is the heading. Crop
  in the gap between them, a few pixels under the brand line's last row.
- A page with no brand line - a settings page whose own title replaces the app bar is
  the common one: band 1 *is* the heading. Crop above it, or the card edge lands
  inside the title or inside the first row under it, and the frame opens on a sliced
  word.

Measure the bands in the capture's own pixels, per language. Arabic rows are a
different height, so one language's number lands inside a row in the other. Scaling
a phone offset up for the tablet canvas does not work either: the tablet layout puts
the heading and the caption at different rows, so the scaled value lands between them.

Then look at the card's top edge at 3x before calling it done. A heading sitting 13 px
inside the edge is fine and reads as the approved phone sets do; a heading whose top
row is missing is not, and a downscaled thumbnail cannot tell the two apart.

## A frame does not sell

A settings page usually carries the app's purchase card - an unlock button, the
one-payment line, a privacy paragraph that names the unlock. Store frames carry no
purchase, free-tier or limitation language, so a frame that would show that section
stops before it: crop the card's bottom edge into the blank band above the purchase
card, and let the page read as continuing below the frame. Choose a frame whose
caption is carried by what remains - export and backup rows under "your budget leaves
as a file you own" - rather than one that needs the selling card to make sense.

## The edge rule cannot see what the edge sits on

The bottom-edge rule asks whether the screen area's last row lands on a boundary
rather than through content. On 2026-12-23 it passed thirty composed frames whose
boundary was below the Android taskbar: the canvas began cleanly, just not under
the app. A frame can satisfy every edge rule we own and still carry a launcher,
because the rules measure where the picture stops and not what the picture is of.
That is the capture's job, and it is now a pixel probe in the lane
(budgetplanner's tool/bar_probe.py) rather than an inference from dumpsys - the
immersive setting read back correctly for thirty-two captures while the taskbar
was drawn in every one of them.
