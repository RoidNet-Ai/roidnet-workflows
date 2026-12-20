#!/usr/bin/env bash
# The RevenueCat key guard, in one place.
#
# Called by the release preflight in flutter-android-release.yml and tested on
# its own by RoidNet-Ai/roidnet-workflows-selftest. It is a script rather than a
# block inside the workflow's step so that the thing the selftest runs is the
# thing the release runs: the selftest used to call the whole release workflow,
# where the guard's correct refusal of an empty key arrived as a failed test and
# proved nothing either way.
#
# Usage: check_revenuecat_key.sh <key_in_build: true|false>
#   RC_ANDROID_KEY   the repo secret, read from the environment
#   GITHUB_OUTPUT    written when set: use_define=true|false
# Exit 0 when a release may build, 1 when it must not.
set -eu

key_in_build="${1:-}"
repo="${GITHUB_REPOSITORY:-this repository}"

if [ -n "${RC_ANDROID_KEY:-}" ]; then
  case "$RC_ANDROID_KEY" in
    goog_*) ;;
    *)
      echo "::error title=Wrong RevenueCat key::RC_ANDROID_KEY is set but is not a Play public key (expected goog_...)."
      exit 1
      ;;
  esac
  echo "RevenueCat key: from the repo secret, passed as a dart-define."
  use_define=true
elif [ "$key_in_build" = "true" ]; then
  echo "RevenueCat key: built into the app's source; no define is passed."
  use_define=false
else
  echo "::error title=No RevenueCat key::RC_ANDROID_KEY is empty for $repo and key_in_build is false. A release built now would ship a paywall that cannot price anything. Set the secret, or build the app's public key into its source and call this workflow with key_in_build: true."
  exit 1
fi

if [ -n "${GITHUB_OUTPUT:-}" ]; then
  echo "use_define=$use_define" >> "$GITHUB_OUTPUT"
else
  echo "use_define=$use_define"
fi
