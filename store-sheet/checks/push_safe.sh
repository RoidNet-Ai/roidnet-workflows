#!/usr/bin/env bash
# Push, but only if the commit removes nothing the job did not mean to remove.
#
# Call this instead of `git push` in any lane that pushes store art:
#
#     store-sheet/checks/push_safe.sh origin HEAD:main
#
# It runs push_guard.py against the branch the commit targets - origin/main by
# default, or $PUSH_SAFE_TARGET - and exits non-zero without pushing if the
# range removes a path. On 24 December a two-file change to an app staged 822
# files as deletions because its sparse checkout would not load; the commit
# looked normal and the working tree looked normal. This is the refusal.
#
# Nothing else happens here on purpose: a wrapper that grows options gets
# bypassed the first time it is inconvenient, and a bypassed wrapper does not
# exist. For a repo that tracks fastlane/** or store/** through LFS, push the
# objects first (store-sheet/README.md, "Pushing frames that LFS tracks").
set -euo pipefail

if [ "$#" -lt 2 ]; then
  echo "usage: push_safe.sh <remote> <refspec>    (PUSH_SAFE_TARGET defaults to origin/main)" >&2
  exit 2
fi

remote="$1"; refspec="$2"
target="${PUSH_SAFE_TARGET:-origin/main}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

python3 "$here/push_guard.py" --target "$target"
echo "push_safe: $target..HEAD removes nothing undeclared, pushing $refspec to $remote"
git push "$remote" "$refspec"
