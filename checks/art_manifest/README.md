# The art manifest test, once

One file, copied into every app repo, and the same file everywhere. A repo
adopts it by copying it and editing one line.

## Why it exists

On 2026-12-14 `awscloudpractitioner`'s shipping feature graphic still said 1,107
questions against a bank of 1,247. The generator's own output was current;
nothing had copied it to the path the store uploads. No text gate can see paint,
so the claim survived every check the repo had.

The same shape covers a screenshot: a stale frame, a half-run capture, or a frame
whose number moved reaches a store page with only a person looking.

## Adopt it

1. Copy `art_manifest_test.dart` to `test/art_manifest_test.dart`.
2. Edit the one line marked `THE ONE LINE`: how this app's bank is counted.
   - `'none'` - the art states no number, and every painted count must be 0
   - `'json:<dir>'` - sum of question entries in the JSON files under `<dir>`
   - `'const:<file>#<name>'` - a `const <name> = <int>;` in the Dart source
   - `'count:<file>[+<file>]#<regex>'` - regex matches across the named sources
3. Nothing else. The manifest names the paths, so a repo with one locale and a
   repo with three use this same file.

`store/art_manifest.txt` is written by the repo's art writer (or by
`.github/scripts/art_manifest.py --write` in this kit). If a manifest carries a
`# writer:` line, the failure messages name that script; a person told to run a
script that is not in their repo learns to ignore the check.

## What it refuses

- a shipping graphic whose sha256 is not what the manifest recorded
- a graphic the store uploads that the manifest does not name: it can change
  with nothing going red, which is the defect, not a technicality
- a graphic that paints a count this app's own bank does not support
- a manifest line missing from disk, an empty manifest, a malformed line
- and it pins the sha256 helper to the published value for "abc", because a hash
  function that is quietly wrong would pass every comparison above

The shipping set is the one `.github/scripts/art_manifest.py` writes - every
png/jpg/jpeg/webp under `store/`, `fastlane/screenshots/`, `fastlane/metadata/`
and `.github/store-icons/`, outside `assets/`, `android/`, `ios/`, `test/` and
`integration_test/` - so the writer and the check cannot disagree about what
ships. The one thing the check knows that the writer does not is which of those
files fastlane actually uploads: `supply` reads the files directly in
`images/<known screenshot dir>/`, `deliver` reads the locale directory, and a
screenshot's staging subdirectory (`designed/`, `ipad13/`, `raw/`) is a source
for the upload rather than the upload. Unlisted-but-uploaded is a failure;
unlisted-but-staged is a printed note and not a failure.

## What it cannot do

It reads bytes. It cannot tell whether they are good art, and it cannot see a
claim painted as an image rather than as text - that is the count-claims gate's
job, and the two are complements, not substitutes. It cannot see a graphic that
was never committed: a repo with no shipping graphic and no manifest is reported
by name as "not measurable here", not as clean.

## It never writes

Every read is a read. The one place it writes is a throwaway directory from
`createTempSync`, built by the self-test to prove the check can fail, and the
single writer in the file refuses any path inside the repo it is checking. The
last test stamps size and mtime of every shipping graphic before and after the
run and fails if any moved.

A test that rewrites shipped art as a side effect of running is the opposite
defect: `anxietytoolkit`'s capture test rewrote 38 committed PNGs on a plain
`flutter test` on 2026-12-26. This one reads and compares.

## The template is checked before a repo copies it

`python3 checks/art_manifest/template_check.py` fails if:

- the template cannot pass analyze: a duplicate import, a missing import
- it has more or fewer than one `const String artBank = ...` line, so an adopter
  cannot tell which line is theirs
- the only `writeAs` call is not inside `_write`, or `_write` no longer refuses
  a path inside the repo
- the not-writing test has been removed

`--selftest` breaks a copy of the template four ways in a temp directory and
fails if any break goes unnoticed, because a template checker that has been
blunted reports the template clean.

The first adoption of the two-file version of this template (`cdlprep`,
26 December) red on four duplicate imports: the two art tests passed, the
analyze gate is fatal on warnings, and the honest reading of that red was "the
shared check is broken". Nothing in the repo that copies the file can catch that
before it copies it, so this runs where the template lives.

## Measured coverage, 26 December 2026

Across the 85 public repos in `RoidNet-Ai`, 64 carry shipping art. Measured by
sparse clone of every one of them, with this file's own rules:

- 58 pass on the first run
- 6 fail, and the failures are real: `anxietytoolkit` 4 hash drifts, `ielts` 18,
  `budgetplanner` 44 uploaded graphics unlisted, `islamicquiz` 14,
  `securityplusprep` 11, `mealplangrocerylist` 10
- three of those six (`budgetplanner`, `islamicquiz`, `securityplusprep`) are
  live on Play, which is the point: the repos a shopper can see are the ones
  where an unmeasured graphic costs something

The five repos that carried the old hand-written copy of this check
(`awscloudpractitioner`, `budgetplanner`, `islamicquiz`, `mealplangrocerylist`,
`securityplusprep`) all pass on their manifest rows; four of the five fail the
coverage half, because their manifests name only the feature graphics while 10
to 44 uploaded screenshots go unnamed.
