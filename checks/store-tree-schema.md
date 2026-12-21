# The store tree has no schema, and every way it goes wrong still uploads

Found 21 December 2026 while checking the eight approved apps. None of these is a
style opinion: each one reaches a store and each one is wrong.

- `store/screenshots/graphics/en/search.png` at 1290x2796 - a phone frame in the
  feature-graphic folder, under the name of an App Store search asset. Upload that
  folder and a 1290x2796 image becomes the feature graphic. Four of the eight had
  this: ibsdiary, medicationreminder, petrecords, weddingledger.
- `store/screenshots/app-store/en/feature.png` at 1024x500 - the reverse, a feature
  graphic inside an App Store screenshot folder (kneerehab, in a duplicated `out/`
  tree).
- `store/screenshots/google-play/ar` with one frame - Play requires at least two, so
  the listing cannot be saved (ibsdiary).
- A second fastlane tree inside `store/` at a different canvas - yds carries its live
  Play listing at 1080x1920 in `fastlane/` and a stale copy at 1170x2532 in
  `store/fastlane/`. Someone will edit the copy that is not live.
- A set that lives in `test/screenshots` at 1170x2532 and nowhere else - postpartumrecovery
  has no Play set in the repo at all.
- Ten frames in a Play folder - Play takes at most eight (ehliyetsinav).

## The rule the check enforces

    store/screenshots/google-play/<locale>/     1080x1920 only, 2 to 8 frames
    fastlane/metadata/android/<locale>/images/phoneScreenshots/
                                                same rule
    store/screenshots/app-store/<locale>/       1290x2796 or 1320x2868, 3 to 10
    fastlane/screenshots/<locale>/              same rule
    fastlane/screenshots/<locale>/ipad13/       an iPad canvas (2048x2732, 2064x2752)
    store/screenshots/graphics/<locale>/        exactly the 1024x500 feature graphic
    store/captures/, test/screenshots/, test/goldens/, .../raw/, .../captures/
                                                any size, never uploaded
    store/fastlane/...                          a second copy of the live tree

A repo that carries store art at all must carry both a Play folder and an App Store
folder with at least one frame in each. An app whose only set is in `test/screenshots`
is an app with no Play set, and that is a finding rather than a pass.

Dimensions are read from the PNG header, not inferred from the folder name, because
the folder name is what is wrong.

## Running it

    python3 checks/check_store_tree.py <repo-dir> [<repo-dir> ...]
    python3 checks/check_store_tree.py --self-test

Exit 0 when nothing is reported, 1 when anything is, 2 when the self-test fails. The
self-test builds a fixture tree per rule, asserts each violation is reported, asserts a
clean tree reports nothing, and asserts a repo with no images at all is a note rather
than a pass. It is the first thing to run after touching this file: a checker that
silently passes on nothing is the defect it exists to catch.
