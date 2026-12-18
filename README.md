# Shared workflows

One place for the workflows the app repos call instead of copying.

## flutter-android-release.yml

Android release for a Flutter app. Call it from a repo:

```yaml
name: Android release
on:
  workflow_dispatch:
    inputs:
      version_name: {required: true, default: '1.0.0'}
      version_code: {required: true, default: '1'}
permissions:
  contents: write          # the called workflow asks for this; a caller
                           # that grants less fails at startup with no jobs
jobs:
  release:
    uses: RoidNet-Ai/roidnet-workflows/.github/workflows/flutter-android-release.yml@main
    with:
      version_name: ${{ inputs.version_name }}
      version_code: ${{ inputs.version_code }}
      build_type: both
      key_in_build: true
    secrets: inherit
```

It refuses to build an app that would ship without a RevenueCat key: the
preflight job fails when `RC_ANDROID_KEY` is empty and the caller did not set
`key_in_build: true`. When the secret is set it is passed as a dart-define;
when it is empty nothing is passed, so a key built into the app's source is
never blanked by an empty define.

`key_in_build: true` means the app carries its own public key in source, so no
secret is needed. Set it false (the default) for an app that reads the key only
from the build, and then the secret must exist.

Callers must grant `permissions: contents: write`, because the called workflow
publishes a GitHub release. A caller that grants less makes GitHub fail the run
at startup with no jobs, which is a confusing failure to debug.

## glyph-coverage.yml

The glyph guard, for every app. A character no shipped font carries draws an
empty box (`.notdef`): invisible in review, obvious to a user, and no other gate
sees it. One app shipped a U+2190 arrow joining two cards, in both languages,
and it survived until the store art was read at full size.

The guard is `checks/glyph_coverage_test.dart`. It parses the `cmap` table of
every font the theme draws with and fails on any character the app can show that
no font carries, naming the file and the code point. It reads the families from
the theme's own `fontFamily` and `fontFamilyFallback` rather than from the font
list in `pubspec.yaml`, because a declared-but-unused family does not draw
anything; and a character counts only when one whole family carries it in every
weight, since Flutter picks the weight file before the fallback family.

```yaml
jobs:
  glyphs:
    uses: RoidNet-Ai/roidnet-workflows/.github/workflows/glyph-coverage.yml@main
```

The workflow copies the guard into the app's `test/` directory for the run, so a
repo that has no copy still gets checked. The scaffold in `RoidNet-Ai/skills`
(`flutter/reference/templates/glyph_coverage_test.dart`) ships the same file, so
a new app also fails locally.
