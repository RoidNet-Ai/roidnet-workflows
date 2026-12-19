# roidnet-workflows

The shared tooling every app repo in the fleet takes as a template or a copy: the
Android release workflow, the glyph-coverage guard, the Play data-safety upload, and
the source checks under `checks/`.

## checks/prepush_gate.sh

Run it from an app repo's root with your change staged, before you commit and push:

    bash checks/prepush_gate.sh

It exits 0 when the repo is safe to push and 1 when it is not, and it checks the repo
it is standing in rather than a sample or a fleet average, because that is the repo
about to receive the commit. Three things:

1. **flutter analyze over `lib` and `test`**, failing on warnings as well as errors,
   because the app gates run a plain `flutter analyze` and a warning is fatal there.
2. **The format gate the app gates run**, on the staged Dart files only, so it never
   reformats a repo wholesale.
3. **A removed capability must move its test in the same diff.** If the change deletes
   an ATT call and touches no test, it refuses. A test that still asserts a removed
   capability goes red loudly; a test that quietly stops checking goes green on a
   build that puts the capability back, which is worse.

Why it exists: a sweep edited 1,160 repos and compiled afterwards. Main ended up with
an undefined `kReleaseMode`, an undefined `AdConfig`, files the format gate rejected,
an unused import, a dead field, a capture flag a release build could reach, Google test
ad units in every non-release build, and a test still asserting ATT after ATT was
removed fleet-wide. Every one of those was cheap to catch in the repo about to be
pushed to, and none of them was caught by pushing first.
