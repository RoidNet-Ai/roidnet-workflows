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

## store-art/

The central store-art contract (42 core + 40 extra files across ar/en) and
its local validator: result folder + source manifest in, technical/visual
report out, with source and generator SHAs pinned per task. See
`store-art/README.md`. It validates locally only; it does not capture,
upload or publish anything.
