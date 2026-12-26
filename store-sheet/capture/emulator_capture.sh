#!/usr/bin/env bash
# Reusable Android capture walk: take real device screenshots for a store set and
# fail loudly when a step lands on the wrong screen.
#
# Copy this file into an app repo (tool/emulator_capture.sh is a good home), then:
#   1. set PKG and OUT below;
#   2. write walk() as one `capture NAME 'pattern'` per screenshot you want, with
#      the taps that get there between them;
#   3. run it on a runner that has an emulator, an installed build, and adb.
#
# Why the assertions: a blind walk that taps into a modal photographs the modal
# and still goes green. Twelve screenshots of the same purchase sheet look like a
# capture set from the outside, so the run has to know what screen it is on
# before it saves anything, and it has to end non-zero when it does not.
#
# The pattern is a regex matched against the text and content-desc of the nodes
# uiautomator reports. Match something that exists ONLY on the screen you want:
# a bottom navigation bar is on every screen, so 'Daily|Settings' matches the
# home screen too and your capture set fills up with copies of the home screen.
set -uo pipefail

PKG=${PKG:-com.example.app}
OUT=${OUT:-build/emulator-shots}
# Text that means "a purchase or upsell sheet is in front". Override per app.
PAYWALL=${PAYWALL:-'Restore purchases|A special offer|Full version|Purchases are not available|Upgrade|Go Pro|الإصدار الكامل|شراء'}

W=1080; H=2400; fail=0
mkdir -p "$OUT"

devsize() {
  local sz; sz=$(adb shell wm size | sed 's/.*: //' | tr 'x' ' ')
  [ -n "${sz:-}" ] && read -r W H <<EOF3
$sz
EOF3
  echo "device ${W}x${H}"
}

# A capture that writes an empty file and says "captured" is how seven zero-byte
# PNGs satisfied a count of seven and shipped: `|| true` swallows the failure and
# the echo counts the attempt, not the picture. So the file is checked here, at the
# write, and the run fails on an empty or non-PNG frame naming the frame.

# The locale the app was ACTUALLY running in when a shot was taken, read from the
# device rather than inferred from the folder the file lands in. A capture taken
# in Arabic and filed under en/ is the same mistake as a frame drawn from the
# wrong capture, one link further up the chain: the path is a claim, and this is
# the fact that can contradict it.
#
# Per-app locales are Android 13+; the system locale is the fallback for older
# builds. If neither answers, the sidecar says so with source "unknown" and the
# provenance gate reports that it cannot tell rather than assuming.
app_locale() {
  local l
  l=$(adb shell cmd locale get-app-locales "$PKG" 2>/dev/null | tr -d '\r' | head -1 | awk '{print $1}')
  case "${l:-}" in
    ""|null|Unknown) ;;
    *) printf '%s|app' "$l"; return ;;
  esac
  l=$(adb shell getprop persist.sys.locale 2>/dev/null | tr -d '\r')
  case "${l:-}" in
    ""|null) printf '|unknown' ;;
    *) printf '%s|system' "$l" ;;
  esac
}

# One sidecar per capture, beside it, written at the moment of the shot.
write_locale_sidecar() {
  local name=$1 loc lang src
  loc=$(app_locale)
  src=${loc##*|}
  lang=${loc%%|*}
  printf '{"capture":"%s","png":"%s.png","locale":"%s","source":"%s"}\n' \
    "$name" "$name" "$lang" "$src" > "$OUT/$name.locale.json"
}

shot() {
  for i in 1 2; do adb exec-out screencap -p > "$OUT/$1.png" 2>/dev/null; [ -s "$OUT/$1.png" ] && break; sleep 2; done
  [ -s "$OUT/$1.png" ] || { echo "::error::screencap wrote nothing for $1 after two attempts"; exit 1; }
  if [ ! -s "$OUT/$1.png" ]; then
    echo "capture FAILED $1: the file is empty"
    fail=1
    return 1
  fi
  if [ "$(head -c 8 "$OUT/$1.png" | od -An -tx1 | tr -d ' \n')" != "89504e470d0a1a0a" ]; then
    echo "capture FAILED $1: not a PNG"
    fail=1
    return 1
  fi
  write_locale_sidecar "$1"
  echo "captured $1 ($(app_locale | cut -d"|" -f1))"
}

dump_ui() {
  local i=0
  while [ "$i" -lt 3 ]; do
    adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
    adb pull /sdcard/ui.xml "/tmp/ui-$1.xml" >/dev/null 2>&1 || true
    # A dump with no words in it is Flutter's semantics tree not being ready,
    # not a screen with no text: budgetplanner got 19 wordless dumps in 34
    # frames on 2026-12-24 while the same page dumped fine in the next job.
    if grep -qE 'text="[^"]+"|content-desc="[^"]+"' "/tmp/ui-$1.xml" 2>/dev/null; then
      break
    fi
    i=$((i + 1)); sleep 2
  done
  cp "/tmp/ui-$1.xml" "$OUT/ui-$1.xml" 2>/dev/null || true
}

find_node() {  # prints "x y" of the first node whose text matches $1
  local pattern="$1"
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
  adb pull /sdcard/ui.xml /tmp/ui.xml >/dev/null 2>&1 || true
  python3 - "$pattern" <<'PY'
import re, sys, xml.etree.ElementTree as ET
try:
    root = ET.parse('/tmp/ui.xml').getroot()
except Exception:
    sys.exit(0)
pat = re.compile(sys.argv[1])
for node in root.iter('node'):
    text = (node.get('text') or '') + ' ' + (node.get('content-desc') or '')
    m = re.match(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]', node.get('bounds') or '')
    if not (text.strip() and pat.search(text) and m):
        continue
    print((int(m.group(1)) + int(m.group(3))) // 2, (int(m.group(2)) + int(m.group(4))) // 2)
    break
PY
}

wait_node() {  # pattern [seconds]
  local pattern="$1" limit="${2:-150}" t=0
  while [ "$t" -lt "$limit" ]; do
    [ -n "$(find_node "$pattern")" ] && { echo "'$pattern' on screen after ${t}s"; return 0; }
    sleep 3; t=$((t + 3))
  done
  echo "'$pattern' never appeared"; return 1
}

paywall_up() { [ -n "$(find_node "$PAYWALL")" ]; }

clear_paywall() {
  local i=0 c
  while [ "$i" -lt 2 ] && paywall_up; do
    c=$(find_node 'Close|إغلاق|Dismiss|^×$')
    if [ -n "$c" ]; then echo "sheet in front; tapping close at $c"; adb shell input tap $c || true
    else
      echo "sheet in front and no close label on it: not tapping a fraction of the"
      echo "  screen to guess where close is. The sheet stays and the run says so."
      fail=1; return 1
    fi
    sleep 4; i=$((i+1))
  done
  if paywall_up; then echo "FAIL: purchase sheet still in front after $i close taps"; fail=1; return 1; fi
  return 0
}

expect() {  # pattern label
  if [ -n "$(find_node "$1")" ]; then echo "ok: $2"; return 0; fi
  clear_paywall || true
  if [ -n "$(find_node "$1")" ]; then echo "ok after dismiss: $2"; return 0; fi
  echo "FAIL: $2 -- expected '$1', screen is something else"; fail=1; return 1
}

# Where the shared cut-line check lives: the lane is in store-sheet/capture/,
# the check in checks/. ENGINE points at the workflows checkout when a run sets
# it, and a copy beside the lane wins if one is ever carried into an app repo.
BAR_SLICE=${BAR_SLICE:-${ENGINE:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}/checks/check_bar_slice.py}

capture() {  # name pattern -- saves only if the screen is the expected one
  if expect "$2" "$1"; then
    shot "$1"; dump_ui "$1"
    # A frame with a line of text cut through by the app bar's bottom edge is not
    # a frame, and the eye that finds it is not in this lane. Measured on
    # budgetplanner 2026-12-24: the status bar's hidden space is 102 rows at 7
    # inches and 137 at 10, the app bar under it is 56dp and ends at row 203 or
    # 238, and a page at its natural top has 36 to 40 rows of clear space below
    # that. Any scroll bigger than those few rows puts a line under the bar, and
    # it lands mid-glyph unless it happens to fall in a gap. Six of 32 frames
    # shipped cut that way on a green run. The frame is refused, not kept.
    if [ -f "$BAR_SLICE" ]; then
      python3 "$BAR_SLICE" --dump "/tmp/ui-$1.xml" --frame "$OUT/$1.png" --name "$1"
      case $? in
        1) rm -f "$OUT/$1.png"
           echo "REFUSED $1: the app bar cut a line of text; the frame is not in the set"
           fail=1
           return 1 ;;
        2) echo "UNVERIFIED $1: the app bar's bottom edge could not be measured, so nobody checked this frame for a cut line"
           fail=1 ;;
      esac
    else
      echo "no cut-line check at $BAR_SLICE: no frame in this run was checked for a line cut by the app bar"
      fail=1
    fi
  else echo "not saving $1"; fi
}

# What the screen actually offered. A refusal that does not say what was there
# costs a 40-minute run to explain, and the next person guesses.
dump_labels() {
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
  adb pull /sdcard/ui.xml /tmp/ui.xml >/dev/null 2>&1 || true
  python3 - <<'PYLABELS' || true
import xml.etree.ElementTree as ET
try:
    root = ET.parse('/tmp/ui.xml').getroot()
except Exception:
    raise SystemExit
seen = []
for n in root.iter('node'):
    for k in ('text', 'content-desc'):
        v = (n.get(k) or '').strip()
        if v and v not in seen:
            seen.append(v)
print('  on screen: ' + ' | '.join(seen[:40]))
PYLABELS
}

# Tap the node that carries this label, and refuse when there is no such node.
#
# This used to take a fallback pair of screen fractions and tap them when the
# label was not found. A tap by fraction cannot fail: it always sends something,
# always reports that it was sent, and the only thing it can do is move the walk
# to a screen nobody chose and carry on as if it had. On 25 December a walk in
# another app tapped the centre of exam options at four fixed heights, landed in
# the gaps between the rows 90 times out of 90, and reported success on every one
# of them, twice, while someone read the log.
#
# The fractions are still accepted so an existing copy keeps running, and they
# are ignored: there is no coordinate fallback any more.
tapw() {  # pattern [unused fx% unused fy%] [wait]
  local pat="$1" wait=3 i=0 coords
  # tapw PATTERN WAIT, or the old tapw PATTERN fx fy [WAIT]. The fractions are
  # dropped, so a four-argument call keeps its own wait and a three-argument one
  # keeps the default rather than waiting the old fy.
  if [ "$#" -ge 4 ]; then wait="$4"; elif [ "$#" -eq 2 ]; then wait="$2"; fi
  case "$wait" in ''|*[!0-9]*) wait=3 ;; esac
  while [ "$i" -lt 3 ]; do
    coords=$(find_node "$pat"); [ -n "$coords" ] && break
    sleep 3; i=$((i+1))
  done
  if [ -z "$coords" ]; then
    echo "TAPW FOUND NO '$pat': no node on this screen carries that label, so no"
    echo "  tap is sent and the walk stops here rather than guessing a coordinate."
    dump_labels
    fail=1
    return 1
  fi
  echo "tapw '$pat' at $coords"
  adb shell input tap $coords || true
  sleep "$wait"
  if paywall_up; then
    clear_paywall || true
    echo "re-tapping '$pat' after dismissing the sheet"
    coords=$(find_node "$pat")
    if [ -n "$coords" ]; then adb shell input tap $coords || true
    else echo "TAPW FOUND NO '$pat' after the sheet: not re-tapping a guess"; fail=1; return 1; fi
    sleep "$wait"
  fi
}

walk() {
  # Replace with the app's own walk. One line per screenshot:
  #   capture 01-home 'Welcome|Start a round'
  #   tapw 'Start a round' 8
  #   capture 02-round 'Question 1 of'
  echo "no walk defined: copy this file into the app and write walk()"
  fail=1
}

adb wait-for-device
devsize
for s in window_animation_scale transition_animation_scale animator_duration_scale; do
  adb shell settings put global "$s" 0 || true
done
adb shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 || true
sleep 12
walk
ls -la "$OUT"
if [ "$fail" -ne 0 ]; then echo "capture run failed: a step landed on the wrong screen, or a frame is empty"; exit 1; fi
# The set is checked against both stores before anyone uploads it: a frame that is
# the wrong canvas is refused by Play or Apple, and a frame that is not a PNG is
# refused here. This is the step that had no caller - the check existed and nothing
# ran it.
# The check that decides whether a frame is cut has to be able to run: its first
# version asked PIL for pixels, the runner has none, and it said nothing on any
# frame while the run looked checked.
if [ -f "$BAR_SLICE" ]; then
  python3 "$BAR_SLICE" --selftest || {
    echo "capture run failed: the cut-line check cannot run here, so no frame in"
    echo "this run can be called clean"
    exit 1
  }
else
  echo "capture run: no cut-line check at $BAR_SLICE, so no frame was checked for a line cut by the app bar"
  fail=1
fi

if [ -f "${ENGINE:-}/tools/shot_check.py" ]; then
  python3 "$ENGINE/tools/shot_check.py" "$OUT" || { echo "capture run failed: the set does not pass shot_check"; exit 1; }
else
  echo "capture run: ENGINE is not set, so shot_check did not run on this set"
fi
echo "capture run ok"
