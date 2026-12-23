# Two strings, two units: the two port bugs that copy cleanly

Both of these were found in kneerehab on 2026-12-22, and both would have been
copied into the next port by the pattern rather than by intent. `shot_units.py`
in this directory fails an app that has either.

    python3 checks/shot_units.py --root /path/to/clones

## The locale is a language; the prefix is a file name

The capture loop builds a file prefix, `ar`, `ar_tablet`, `home_ar_tablet`, and
it is tempting to hand that same string to the app as its locale. It is not a
locale. kneerehab had

    final lang = (arabic ? 'ar' : 'en') + layout.suffix;   // 'ar_tablet'
    ...
    locale: Locale(lang)

so every Arabic tablet capture drew an **English screen inside an RTL layout** -
"Add entry", "Pain before the session", right-aligned. Nothing failed. The run
was green, the check job was green, and the picture was wrong: a frame that reads
as a broken translation in an app that has none.

An unknown locale makes the app fall back to its default language while the
`textDirection` stays what the harness set. The two are separate decisions and
must come from separate values: the language code goes to `Locale`, the prefix
goes to the file name.

The ports do not share a Dart helper - six separate capture tests, each with its
own boot function - so the rule lives in the guard rather than in a shared
function. Any value built out of `'ar'`/`'en'` plus something else that reaches
`Locale(...)` or `'locale':` fails.

## An offset's unit is the mechanism that applies it

Same word, two units:

| app | mechanism | unit |
| --- | --- | --- |
| kneerehab | `im.crop((0, off, ...))` on the capture | a **capture row**, used as measured |
| medicationreminder, menopausetracker, petrecords | same | capture row |
| ibsdiary, attendance, postpartumrecovery | `margin-top:-Npx` inside a scaled card | a **logical pixel** of the profile's `screen_w` - half a capture row at ratio 2.0 |
| weddingledger | crop on the iPad profile, CSS shift on the phone profile | one of each, declared per profile |

kneerehab's tablet offsets were first written as logical px, from the ibsdiary
habit. On a 2064-row capture drawn at 1032 logical the number landed 45 rows
above its band, so the frame opened inside the app bar in one language and in the
gap above it in the other. Only the band measurement caught it.

So `set_config.py` declares `OFFSET_UNIT`, and `render.py` must apply the offset
the way that unit says: a capture row goes through a crop, a logical pixel goes
through a CSS shift. The guard checks the declaration against the mechanism, so a
number measured in one unit cannot be pasted into the other.

A band measurement is the only thing that reads the right unit out of the pixels:
a row differs from its median by more than 6, measured from that capture's own ink
profile, per language.

## A slice is decided at full resolution, never in a preview

Three frames were flagged as sliced in one afternoon, in both languages, and all
three were whole: the promo line on the home card, the entry form's heading, and
the trends disclaimer. At 928 px wide a line of Arabic anti-aliases into
something that looks cut off at the edge; at 2064 it sits inside the card with a
blank band above it.

The rule, then, is about the instrument and not the eye:

- A cut, a heading, a glyph, a descender, a letter sitting on an edge - every one
  of them is judged on a **full-resolution crop of the card's top edge**: the
  frame as it will ship, pixels at 1:1, taken from the composed PNG.
- A preview, a thumbnail or a downscale is for composition - where the card sits,
  whether a band is clean, which screen to look at next. It is never a verdict on
  whether text is whole.
- The dangerous direction is the same mistake: a dimension check that passes a
  frame whose pixels are clipped, and a preview that condemns a frame that is
  fine. Both come from reading at the wrong scale. The check needs the pixels at
  1:1 plus the crop rule (above the first heading, per language, measured from
  that capture's own ink profile).

Measured, not remembered: a 2064-wide frame downscaled to the width of a chat
pane loses about 55% of its columns, and an Arabic letter joins to its neighbour
in a way that reads as truncation when the join is simply compressed.

## Two checks, not one: a check against history cannot see the present

`check_captures` compares the working tree against `captures_commit`. That
catches a capture that was swapped or never committed, because the bytes differ
from what that commit holds. It cannot catch a lib or harness commit that landed
after the stamp: the captures still match the commit they came from, because that
commit is in the past, and the tree that commit names is no longer the tree the
frames would ship from.

So the two checks are not the same check and neither stands in for the other:

- `check_captures` - provenance of the pixels: are these the bytes that commit
  holds, in this tree?
- `check_freshness` - currency of the tree: has anything landed since that stamp
  on the paths that can move a pixel?

ibsdiary and medicationreminder had the first and not the second, and the first
looked sufficient for exactly that reason. A check that compares against history
cannot see the present.

## The pixel-path list names what feeds the frame, not the frame itself

`check_freshness` counts commits after the stamp on a fixed list of paths. The
list has to name the things that feed a frame - `lib`, `pubspec.yaml`,
`pubspec.lock`, `assets`, the capture harness - and never the captures
themselves, because the capture workflow commits the set on top of the head it
ran on. Counting the captures makes every freshly shot set look stale, and the
only way past the gate is to bypass it.

The golden-file repos hide the same trap in a new place: their captures live
under `test/screenshots/`, so a pixel-path list that names `test/` counts the
frames and refuses the workflow it prescribes. There the harness file has to be
named on its own and the goldens dir excluded.

## The sign-off is card_fill, and it runs before the report

A set is not done when it renders, and it is not done when a 1:1 look finds no
slice. It is done when `checks/card_fill.py` has been run over its frames and
the pass count is in the report:

    python3 checks/card_fill.py --repo /path/to/clone --set store/screenshots/ipad
    # 8 frame(s), 0 failed

`card_fill` measures the card, not the file: paper-only columns at the card's
inner left or right edge wider than 100 px, and a card narrower than the width
its capture is drawn at (`screen_w * phone_scale`). It was validated against
both failures before it was committed - it passes the 54 frames of the seven
tablet sets checked at 1:1, fails four frames rendered from the pre-fix
menopausetracker canvas2 ("blank strip 965 px at the end edge"), and fails two
frames rendered with the card narrowed to 1180 px ("card is 1180 px wide, the
capture is drawn at 1600.0 px").

This cannot be a CI gate: the private repos cannot start Actions, so nothing
runs there. It is the renderer's own step, in the same place as the 1:1 look,
and a report that says "set done" without a card_fill pass count has not been
signed off.

What it deliberately does not fail: blank paper above or below the card's
content. A card ending on its own paper is a composition decision, and a person
made it.

## A set is at a size the store accepts, not at the size the renderer would pick

The store's page is the source for what it accepts, and it accepts more than one
size. Five sets in this fleet are still at 1290x2796 and 1080x1920 while their
renderer now draws 1320x2868 and 1350x2400. Those frames are not wrong: both
stores accept them, and re-rendering 60 frames that already pass would risk new
defects in art nobody asked to change.

So: a set is re-rendered when it is being changed for a real reason - a new
screen, a fixed defect, a new size the store now requires - and not because the
renderer's default moved. A size check should ask the store's page, not compare
the set against `canvas2.PROFILES`.

## An hour's gap cannot see a day boundary

The clock seam was proved on medicationreminder with two runs at different real
hours, and that proof was then used to clear ibsdiary - which was wrong. A run
six hours after its captures came back 12 for 12 identical, so the hour did not
reach its frames. A run the next morning came back 8 for 12: the four patterns
captures had moved, and the changed region was the day column on the chart's
axis, 22 December becoming 23 December. The screen renders a relative period, so
it asserts the day it was shot.

The lesson is about the instrument, not the app: an hour's gap tests the hour.
Any screen that renders a relative period - a last-N-days axis, a countdown, a
"prepared on" line, a streak - needs the seam test to cross midnight, not just
an hour, and the cheap test is the one that answers half a question. Same shape
as every other check that passed because the thing it could not see did not
happen during the run.

So: two runs at different hours prove the hour; the day needs a run on the other
side of midnight, and a set is not called reproducible until both have run.
