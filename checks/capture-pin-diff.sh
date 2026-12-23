#!/bin/bash
# Does a wall-clock read in a capture test actually reach the frames?
#
#   checks/capture-pin-diff.sh <repo> [gate] [test-file]
#
# Clones the repo at its head, captures with the repo's own gate, snapshots every
# frame, replaces DateTime.now() with a fixed instant, captures again and diffs
# every PNG. Prints the frames that moved and by how much.
#
# WHY: withClock(Clock.fixed(...)) governs package:clock's clock.now(); it does
# NOT touch DateTime.now(). So a shot test can carry a pin, wrap every body in
# it, and still read the wall clock through one direct call - and look pinned.
# Measured on 23 Dec 2026: of 15 repos with such a read, 3 had frames that
# moved and 12 were byte-identical, so the read is usually dead code feeding a
# seed field the frames never render. Fix where a frame moves, not where the
# grep matches, and never pin a read that feeds the test's own assertion - two
# repos went green -> red when pinned (series7series63, turkishforarabic).
#
# GATE: the capture gate in this fleet is an env var, usually
# `STORE_SHOTS=1`; some repos use QA_SHOTS, PAYWALL_SHOT, SAVED_SHOT. A test
# that only runs when its gate is set is a test nobody has seen fail - expect
# reds, and diagnose them rather than patching them away.
set -u
R="${1:?repo name under RoidNet-Ai}"; GATE="${2:-STORE_SHOTS=1}"; TEST="${3:-}"
WORK="${WORK:-/tmp/capture-pin-diff}"
PIN="DateTime.utc(2026, 12, 21, 9, 30)"
mkdir -p "$WORK"; cd "$WORK" || exit 1
rm -rf "$R" && git clone -q --depth 1 "https://github.com/RoidNet-Ai/$R" || exit 1
cd "$R" || exit 1
flutter pub get >/dev/null 2>&1
[ -z "$TEST" ] && TEST=$(grep -rl "DateTime.now()" test/*.dart 2>/dev/null \
  | xargs grep -l "matchesGoldenFile\|goldens\|writeAsBytes\|screenshots" 2>/dev/null | head -1)
[ -z "$TEST" ] && { echo "$R: no shot test reads DateTime.now()"; exit 0; }
echo "== $R  test=$TEST  gate=$GATE"
snap() { rm -rf "$1"; mkdir -p "$1"; for d in fastlane/metadata test/goldens test/captures test/screenshots store; do
  [ -d "$d" ] && tar cf - "$d" 2>/dev/null | (cd "$1" && tar xf -); done; }
env "$GATE" timeout 100 flutter test "$TEST" > before.log 2>&1
echo "before: $(grep -cE 'All tests passed' before.log) green, $(tail -1 before.log)"
snap "$WORK/$R-before"
sed -i "s/DateTime\.now()/$PIN/" "$TEST"
env "$GATE" timeout 100 flutter test "$TEST" > after.log 2>&1
echo "after:  $(grep -cE 'All tests passed' after.log) green, $(tail -1 after.log)"
snap "$WORK/$R-after"
python3 - "$WORK" "$R" <<'PY'
import sys,os,glob
from PIL import Image, ImageChops
import numpy as np
W,R=sys.argv[1],sys.argv[2]
b={os.path.relpath(p,f'{W}/{R}-before'):p for p in glob.glob(f'{W}/{R}-before/**/*.png',recursive=True)}
a={os.path.relpath(p,f'{W}/{R}-after'):p for p in glob.glob(f'{W}/{R}-after/**/*.png',recursive=True)}
c=sorted(set(b)&set(a)); ch=[]; same=0
for k in c:
    x=Image.open(b[k]).convert('RGB'); y=Image.open(a[k]).convert('RGB')
    if x.size!=y.size: ch.append((k,'size')); continue
    d=np.array(ImageChops.difference(x,y)).sum(axis=2); n=(d>0).sum()
    if n: ch.append((k,f'{100*n/d.size:.3f}%'))
    else: same+=1
print(f'frames {len(c)} changed {len(ch)} identical {same}')
for k,p in ch[:20]: print('   ',k,p)
PY
