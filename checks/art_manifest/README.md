# The art manifest test, once

Five repos carried this check as five copies of the same file, differing only in
one function. This is the file, with that function moved out.

## Adopt it in three steps

1. Copy `art_manifest_test.dart` to `test/art_manifest_test.dart`.
2. Copy `art_bank.dart` to `test/art_bank.dart` and write `bankCount()` - the one
   thing that differs between repos. Read the bank from the app's source or
   assets, never from the manifest.
3. Have the repo's art writer print a `# writer: <path>` line into
   `store/art_manifest.txt`. The failure messages name that script, so a person
   who breaks the check is told to run a script that is in their repo.

Paths are not written into the test: the manifest names every shipping graphic,
so a repo with one locale and a repo with three use the same file.

## What it refuses

- a shipping graphic whose sha256 is not what the manifest recorded: the art
  changed without the writer, or a stale copy was left behind
- a graphic that paints a count the app's bank does not support
- a missing manifest, an empty one, or a malformed line
- and it pins the sha256 helper to the published value for "abc", because a hash
  function that is quietly wrong would pass every comparison above

## What it cannot do

It reads the bytes the store uploads. It cannot tell whether those bytes are
good art, and it cannot see a claim painted as an image rather than as text -
that is the count gate's job, and the two are complements, not substitutes.

## The template is checked before a repo copies it

`python3 checks/art_manifest/template_check.py` fails if the template has a
duplicate import. The first adoption found exactly that: four duplicate imports,
a fatal analyze warning, and a red in a repo whose two art tests passed. A
template that cannot pass analyze is worse than no template, because the first
repo to adopt it concludes the check is broken rather than the template.
