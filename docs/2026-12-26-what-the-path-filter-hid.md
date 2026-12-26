# What the path filter hid

On 26 December 2026, 46 of the 80 repos that call the shared check did not check
the Android build script on a pull request. The `pull_request` path filter in
their `shared-check.yml` listed the Dart, test, store and workflow paths and not
`android/**`, while the `push` filter in the same file did list it. A pull
request that changed only `android/app/build.gradle.kts` - the build script, the
Gradle configuration, the manifest - triggered no workflow at all.

The file's own comment, twenty lines above the filter, says a check that never
runs looks exactly like a check that passed. It was written about a filter that
is too narrow. It did not cover a filter that omits a whole tree, in the same
file.

## How it surfaced

25 AdMob release-guard pull requests came back with no checks at all. The cause
was not the PRs: their only change was in `android/`, and the filter did not
match it. The same 46 repos were found by reading every caller's `pull_request`
block rather than the clone set, and the fix is one line per repo:
`- 'android/**'` in that list.

A second instance of the same defect sat in the same block: `.github/workflows/**`
was in `push` and not in `pull_request`, so a pull request that only changed a
workflow also ran nothing. Both lines are in the 46 now.

## What it proves, in one repo

quduratprep's last full `Check` run on main was 2026-12-23. Pushes after that ran
only the `ci` workflow, so the tree moved for three days with nothing running the
suite. The first pull request that could trigger the check - the path fix itself -
came back with gate-6 failing (glyph coverage: "1 test passed, 1 failed") and
gate-37 failing with no message of its own. Both are real findings on the current
tree, not reds main already had.

## The number to carry

46 of 80. Not "46 PRs merged" - the PRs are the repair. The finding is that for
46 of the 80 repos, the Android build script, the Gradle configuration and the
manifest were unchecked on every pull request, and the only thing that ever
looked at them was a release build, which for most of these apps is the upload.
