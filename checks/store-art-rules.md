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

## What is checked by a script and what is not

Scriptable: rule 2 (the documented size is a number in the config), rule 3 (declared count vs files
present), the banner and misfiled-graphic checks in `check_frames.py`, and the card-edge strip in
`card_fill.py`.

Not scriptable: rule 1. It is the reason every set is looked at frame by frame, in both languages,
before it is called done.

## Open question, not a fact: does a large-display upload fill the medium slot?

Apple's page says a set uploaded at the highest resolution is scaled down for smaller device sizes,
which reads as yes: one 1290x2796 set per language covers the required medium-display class too. It
is a submission-time behaviour, so it stays an open question until the first Apple upload through
our own hands settles it. If that upload asks for a 1179x2556 file of its own, the answer is one
more render pass at that size for whichever apps go to Apple, not a redesign.
