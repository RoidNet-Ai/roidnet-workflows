#!/bin/bash
# Stage, gate, then commit and push. The one command a fleet sweep should use.
#
# checks/prepush_gate.sh only helps if something calls it, and a hook is not
# guaranteed to run: this sandbox has core.hooksPath=/dev/null, so an installed
# pre-commit hook is silently inert. A sweep that commits and pushes in one line
# therefore needs the gate in that same line.
#
# Usage, from the app repo root, with the message as the only argument:
#   bash checks/safe_push.sh "fix(ads): ..."
# Exit 1 = the gate refused; nothing was committed and nothing was pushed.
set -uo pipefail

if [ -z "${1:-}" ]; then
  printf '%s\n' "usage: bash checks/safe_push.sh \"commit message\"" >&2
  exit 2
fi

gate=$(cd "$(dirname "$0")" && pwd)/prepush_gate.sh

git add -A
if [ -z "$(git diff --cached --name-only)" ]; then
  printf '%s\n' "nothing staged in $(pwd); not committing"
  exit 1
fi

if ! bash "$gate"; then
  printf '%s\n' "gate refused in $(pwd): nothing committed, nothing pushed"
  exit 1
fi

git commit -q -m "$1" || { printf '%s\n' "commit failed in $(pwd)"; exit 1; }
git push -q origin HEAD:main || { printf '%s\n' "push failed in $(pwd)"; exit 1; }
printf '%s\n' "pushed: $(git log --oneline -1)"
