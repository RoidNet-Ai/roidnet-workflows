#!/bin/bash
# Refuse to push a repo that does not come back clean.
#
# The lesson this exists for: a sweep edited 1,160 app repos and compiled afterwards.
# Main ended up with an undefined kReleaseMode, an undefined AdConfig, four files the
# format gate rejected, an unused import, a dead field, a capture flag a release build
# could reach, Google test ad units in every non-release build, and a test still
# asserting ATT after ATT had been removed fleet-wide. Every one of those was cheap to
# catch in the repo about to be pushed to. None of them was caught by pushing first
# and reading the red runs later.
#
# Usage, from the repo root, with the change staged:
#   bash checks/prepush_gate.sh
# Exit 0 = safe to commit and push. Exit 1 = fix the repo, do not push.
#
# It checks the repo it is standing in, not a sample and not the fleet average.
set -uo pipefail

# The analyze half runs here, on the machine doing the push, not on a runner: the
# Flutter SDK bundle carries a Dart SDK that type-checks without an Android SDK, so a
# bad push costs no CI minutes at all. Info-level messages are noise, warnings are
# worth a look, errors are a refusal.
if [ -z "${FLUTTER:-}" ]; then
  if [ -x /tmp/flutter/bin/flutter ]; then FLUTTER=/tmp/flutter/bin/flutter; else FLUTTER=flutter; fi
fi
if [ -z "${DART:-}" ]; then
  if [ -x /tmp/flutter/bin/dart ]; then DART=/tmp/flutter/bin/dart; else DART=dart; fi
fi
fail=0

say() { printf '%s\n' "$*"; }

# --install writes this gate as the repo's pre-commit hook, so it runs on the change
# being committed instead of on a memory of remembering to run it. Tonight's sweep ran
# analyze and tests before every push and never ran the format step that CI runs first,
# so six repos went red on formatting alone; a gate nobody invokes is a suggestion.
if [ "${1:-}" = "--install" ]; then
  repo=$(git rev-parse --show-toplevel 2>/dev/null) || { say "not in a git repo"; exit 1; }
  # A copy, not a link: the hook must keep working when the clone this script came
  # from is gone, which is the normal state of a fleet sweep clone.
  cp "$0" "$repo/.git/hooks/prepush_gate.sh"
  cat > "$repo/.git/hooks/pre-commit" <<'HOOK'
#!/bin/bash
# Installed by checks/prepush_gate.sh --install: the same gate CI runs, before the
# commit exists, so a red repo costs no CI minutes. git commit --no-verify skips it.
cd "$(git rev-parse --show-toplevel)" || exit 1
exec bash .git/hooks/prepush_gate.sh
HOOK
  chmod +x "$repo/.git/hooks/pre-commit" "$repo/.git/hooks/prepush_gate.sh"
  say "installed: $repo/.git/hooks/pre-commit runs the gate on every commit"
  say "  skip it deliberately with: git commit --no-verify"
  exit 0
fi

# 1. analyze. Errors and warnings both fail, because the app gates run a plain
#    `flutter analyze` and a warning is fatal there.
if [ -d lib ] || [ -d test ]; then
  # pub get rewrites pubspec.lock in the sandbox, so this analyzes against a resolved
  # set rather than the store's exact lock. That is right for a type-check and wrong
  # for anything that depends on an exact dependency version.
  "$FLUTTER" pub get >/dev/null 2>&1 || true
  # Generated localizations are not in the tree until they are generated, so an app
  # that uses AppLocalizations fails analyze with undefined names that the build would
  # have created. Generate them first, or this gate refuses a perfectly good repo.
  if [ -f l10n.yaml ] || ls lib/l10n/*.arb >/dev/null 2>&1; then
    "$FLUTTER" gen-l10n >/dev/null 2>&1 || true
  fi
  out=$("$FLUTTER" analyze lib test 2>&1)
  if printf '%s' "$out" | grep -qE '^\s*(error|warning) •'; then
    say "REFUSED: flutter analyze is not clean in $(pwd)"
    printf '%s\n' "$out" | grep -E '^\s*(error|warning) •' | head -10
    say "  fix the ones above: a warning here is a failed gate in CI"
    fail=1
  else
    say "analyze ok"
  fi
fi

# 2. the same format gate the app gates run, on the staged dart files only, so this
#    never reformats a repo wholesale.
touched_all=$(git diff --cached --name-only --diff-filter=ACM || true)
touched=$(printf '%s\n' "$touched_all" | grep '\.dart$' || true)
if [ -n "$touched" ]; then
  if ! "$DART" format --output=none --set-exit-if-changed $touched >/tmp/_prepush_fmt.out 2>&1; then
    say "REFUSED: dart format would change these staged files"
    head -10 /tmp/_prepush_fmt.out
    say "  run: $DART format $touched"
    fail=1
  else
    say "format ok ($(echo "$touched" | wc -l) file(s))"
  fi
fi

# 3. a removed capability needs its test moved in the same change. This is the one
#    that a red run cannot catch: a test asserting a removed capability goes red
#    loudly, but a test that quietly stops checking goes green on a build that puts
#    the capability back.
removed=$(git diff --cached -U0 -- '*.dart' | grep -E '^-\s*(await )?(AppTrackingTransparency|requestTrackingAuthorization)' | head -3 || true)
if [ -n "$removed" ]; then
  if ! git diff --cached --name-only | grep -q 'test/'; then
    say "REFUSED: this change removes a capability and touches no test"
    say "  invert the test in this same diff: assert the capability is ABSENT, in the"
    say "  source and in the manifest, rather than present. A test that still demands a"
    say "  removed capability stays red forever; a test that quietly stops checking goes"
    say "  green on a build that puts it back. Both are worse than no test."
    fail=1
  fi
fi

# 3b. a capture or proof flag read without a release guard. With the define set, a
#     release binary ships in its capture state: ads off, the rewarded gate open,
#     premium content unlocked. The guard is `&& !kReleaseMode`, the same shape the ad
#     proof switch uses, and it keeps debug and profile capture builds working.
# Only lib/ is scanned: the compliance test names these defines on purpose, and a rule
# that fires on the rule text is a rule people learn to skip.
touched_lib=$(printf '%s\n' "$touched" | grep -E '(^|/)lib/' || true)
if [ -n "$touched_lib" ]; then
  unguarded=$(grep -HnE "bool\.fromEnvironment\('(CAPTURE_MODE|PROOF_ONLY|ADMOB_PROOF|SHOTS_UNLOCKED)'\)" $touched_lib 2>/dev/null | grep -v 'kReleaseMode' || true)
  if [ -n "$unguarded" ]; then
    say "REFUSED: a capture or proof flag is read without a release guard"
    printf '%s\n' "$unguarded" | head -5
    say "  write it as: bool.fromEnvironment('CAPTURE_MODE') && !kReleaseMode"
    say "  without the kReleaseMode term a release build that is handed the define ships"
    say "  with ads off and the rewarded gate open. Debug and profile capture builds still"
    say "  work with the term in place."
    fail=1
  fi
fi

# 3c. a capture harness that returns early when the frame already exists. The guard
#     makes a capture run write nothing and still go green: the committed set stays
#     at whatever age it already was, and byte-identical output then reads as a set
#     that is current. Nine repos carried it on 22 December 2026; this stops the next
#     copy instead of finding the last one.
# The candidate test is a staged test/ or tool/ file that draws a widget tree to an
# image. The checker decides: it fires only on a positive existence test whose body
# is a bare `return;`, so the inverses that are correct code stay quiet (a font that
# is not there is not loaded, the capture directory is chosen by existence).
if [ -n "$touched" ]; then
  harness=$(printf '%s\n' "$touched" | grep -E '(^|/)(test|tool|integration_test)/.*\.dart$' | xargs -r grep -l 'toImage(' 2>/dev/null || true)
  if [ -n "$harness" ]; then
    checker="$(cd "$(dirname "$0")" && pwd)/capture_guard.py"
    [ -f "$checker" ] || checker=checks/capture_guard.py
    if [ ! -f "$checker" ]; then
      say "REFUSED: a capture harness is staged and capture_guard.py is not in this repo"
      say "  copy checks/capture_guard.py beside prepush_gate.sh: without it this gate"
      say "  cannot tell a helper that writes from one that silently skips."
      fail=1
    elif ! python3 "$checker" $harness; then
      say "REFUSED: a capture helper returns early when the output already exists"
      say "  delete the guard: the helper must always write, or throw when it cannot."
      say "  a skip leaves the set stale and the run green, and the log cannot tell them apart."
      fail=1
    else
      say "capture guard ok ($(echo "$harness" | wc -l | tr -d ' ') harness file(s))"
    fi
  fi
fi

# 3d. the locale and the offset unit. Both bugs are in shot-units.md; both were
#     green runs that produced a wrong picture, which is why neither was caught by
#     a check that only looks at exit codes.
#     - a capture loop that builds a file prefix out of 'ar'/'en' and hands that
#       same string to the app as its locale: the app falls back to its default
#       language while the direction stays, so the frame is one language's words in
#       the other's layout. kneerehab's Arabic tablet set was exactly that.
#     - an offset with no unit beside it: a capture row and a logical pixel differ
#       by the capture's ratio, so a number carried between apps lands inside the
#       app bar in one language and in the gap above it in the other.
if [ -n "$touched_all" ]; then
  units_files=$(printf '%s\n' "$touched_all" | grep -E '(^|/)(test|tool|integration_test)/.*\.dart$|store/screenshots/tools/set_config\.py$' || true)
  if [ -n "$units_files" ]; then
    checker="$(cd "$(dirname "$0")" && pwd)/shot_units.py"
    [ -f "$checker" ] || checker=checks/shot_units.py
    if [ ! -f "$checker" ]; then
      say "REFUSED: a capture harness or a store config is staged and shot_units.py is not in this repo"
      say "  copy checks/shot_units.py beside prepush_gate.sh: without it this gate cannot"
      say "  tell a language code from a file prefix, or a capture row from a logical pixel."
      fail=1
    elif ! python3 "$checker" "$(git rev-parse --show-toplevel)"; then
      say "REFUSED: the locale or the offset unit is wrong"
      say "  the language code goes to Locale, the file prefix goes to the file name, and"
      say "  set_config.py declares OFFSET_UNIT the way render.py applies it."
      fail=1
    else
      say "shot units ok"
    fi
  fi
fi

# 4. a commit that deletes far more than it adds is a rewrite, not an edit. A sparse
#    checkout keeps a tracked file out of the working tree, so writing "a new" file is
#    really a whole-file deletion: that is how a 167-line README became a 6-line one and
#    was pushed, by someone who had just read the directory and seen no README in it.
if [ "${1:-}" != "--allow-removal" ]; then
  while read -r add del path; do
    [ -z "${path:-}" ] && continue
    [ "$add" = "-" ] && continue                 # binary file
    if [ "$del" -gt 20 ] && [ "$del" -gt "$add" ]; then
      say "REFUSED: $path loses $del lines and gains $add"
      say "  that is the shape of a whole-file rewrite, not an edit. If this clone is a"
      say "  sparse checkout, the file you thought was new may already exist at HEAD and"
      say "  you are deleting it: check with 'git show HEAD:$path | head' before you push."
      say "  If the deletion is deliberate, re-run with --allow-removal."
      fail=1
    fi
  done <<< "$(git diff --cached --numstat)"
else
  say "removal allowed by --allow-removal"
fi

if [ "$fail" -ne 0 ]; then
  say ""
  say "not pushed: fix the above in $(pwd) first"
  exit 1
fi
say "clean: $(pwd) is safe to push"
exit 0
