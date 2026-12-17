# store-sheet

The store sheet every RoidNet app inherits: one template, one palette loader, one
counts contract, one set of gates. An app supplies its palette names, its copy and
its captures, and nothing else.

    # in the app repo
    python3 store/make_art.py          # renders every size the two stores take

`store/make_art.py` is a dozen lines that call `sheet.render.run(ROOT, CONFIG)`.
`store/sheet_config.py` holds the app's own copy and its palette constant names.
`store/counts.json` is written by the app's own test. `store/captures.json`
declares each capture's state. `store/seeded.json` names any frame that shows a
value the app does not own.

## Adding an app

Two lines go in the app's `.gitignore` before the first render:

    __pycache__/
    *.pyc

`store/make_art.py` imports `sheet`, so Python writes `store/__pycache__/` on
every run. That directory was committed twice by accident on this fleet because
nothing ignored it, and a compiled file in a store repo is noise that never
needs to be there.

## What the kit refuses to do

Four gates, each one paid for by a defect that shipped or nearly did:

1. **Palette.** Colours are read from the named constants in the app's own theme
   file. A name that is missing stops the render. A sheet cannot wear another
   app's palette, and an app cannot inherit one by default.
2. **Counts.** Every number is filled from `store/counts.json`, which the app's
   test writes from the app's content. A placeholder with no value stops the
   render.
3. **Screens.** A capture must be declared `ok` in `store/captures.json`. An
   error, empty or loading screen in a frame reads as a broken app; the kit
   refuses it rather than trusting whoever captured it to notice.
4. **Prices.** A frame that shows a price must record where it came from in
   `store/seeded.json`, with what has to be re-verified before submission. A
   store screenshot showing a price the app does not charge is a false listing.

## Frame limits

Play takes eight phone screenshots, Apple ten per size. The renderer enforces
both, so the count is not something someone remembers. Apple's Arabic folder is
`ar-SA`; Play's is `ar`; the kit writes each to its own.

## Sizes written

    1320x2868 and 1179x2556 phones, 2064x2752 iPad   fastlane/screenshots/<loc>/...
    1080x1920 (first eight frames)                  fastlane/metadata/android/<play>/images/phoneScreenshots
    3840x1646 header, 3840x2560 search              fastlane/screenshots/<loc>/designed
    1024x500 feature graphic                        fastlane/metadata/android/<play>/images
