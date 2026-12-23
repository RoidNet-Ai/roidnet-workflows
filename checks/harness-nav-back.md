# Leaving a screen that has no bottom navigation

Written 2026-12-23 after three capture harnesses hit it the same way.

A tabbed screen is easy to leave: tap the tab. A pushed route is not, and the
naive answer - one BACK keyevent - is wrong often enough to look like a walk
that stalled for no reason.

What actually happens, in the order that costs the least:

1. **The app bar's Back arrow.** Most screens that hide the tabs put a Back
   control in their own app bar. It is a labelled node in the dump, so it can be
   tapped by name and it never opens a confirmation dialog.
2. **BACK, and answer the dialog.** A quiz or a session screen answers BACK with
   "End session?" and the walk then sits on a dialog that has no tabs behind it.
   Tap the confirm word and try again.
3. **BACK again.** Only after the dialog is answered.

Bounded, and loud: after four attempts the walk says it could not get back
rather than tapping nav labels at a screen that has none.

```bash
# Android/adb, dump-based. LABELS is the set of tab labels the app's own nav bar
# renders. DIALOG_WORDS is the confirm vocabulary the app uses for leaving.
back_to_tabs() {
  local labels="$1" dialog="$2" i w
  for i in 1 2 3 4; do
    dump_ui || return 1
    for w in $labels; do
      grep -q -F -- "$w" "$OUT/ui.xml" && return 0
    done
    for w in $dialog; do
      if grep -q -F -- "$w" "$OUT/ui.xml"; then
        tap_label "$w" || true; sleep 2; break
      fi
    done
    if ! tap_label "Back" 2>/dev/null; then
      adb shell input keyevent 4; sleep 2
    fi
  done
  echo "::warning::could not get back to a tabbed screen"
  return 1
}
```

## Why this is here and not in each harness

The same fault appeared in realestateprep's capture walk on 2026-12-23: the quiz
answered BACK with an end-session dialog, the walk tapped BACK once, and every
nav tap after it found nothing - so three screens were reported missing for a
reason that had nothing to do with them. It will appear in the next app the same
way, because they are built from one template.

## A word in a dump is not a button

The first version of the ladder above looked for the confirm word and tapped the
centre of whatever node carried it. In realestateprep's quiz dialog the heading
reads "End session" and the button beneath reads "End", so the tap hit the
heading three times and the walk stayed on the quiz - and the three screens after
it were reported missing for a reason that had nothing to do with them.

Every dump node carries a `clickable` flag. A step that dismisses something should
require it:

```bash
# inside a dump-based harness: print "x y" of the first clickable node whose
# text or content-desc contains one of the words, then tap that.
tap_clickable() {
  local xml="$1"; shift
  python3 - "$xml" "$@" <<'PY2'
import re, sys, xml.etree.ElementTree as ET
xml, words = sys.argv[1], [w.lower() for w in sys.argv[2:]]
for n in ET.parse(xml).getroot().iter("node"):
    if n.get("clickable") != "true":
        continue
    t = ((n.get("text") or "") + " " + (n.get("content-desc") or "")).strip()
    if not t or not any(w in t.lower() for w in words):
        continue
    x1, y1, x2, y2 = map(int, re.findall(r"-?\d+", n.get("bounds")))
    print((x1 + x2) // 2, (y1 + y2) // 2)
    break
PY2
}
```

The same run also showed the second half of this rule: a "Wait" node in a dump is
the system's answer to an app that is not responding, and it only exists when
that dialog does. Tapping it blind dismisses a dialog the walk never saw and
leaves the app on a screen the next taps do not match. Match the condition -
"isn't responding" in the dump - before answering it.


## The general rule

A step that leaves a screen must prove it left. "Tap BACK and carry on" is a
step that cannot fail, which means it cannot tell you it did nothing.

## The screen is the app, not the device

A capture harness hides the device before it shoots: `settings put global
policy_control immersive.full=*` removes the status bar and the navigation bar.
Without it the frames carry a clock, and two frames of the same screen that
disagree about what time it is are a visible defect in a store listing rather
than a detail. If a status bar is ever wanted deliberately, it is 9:41 with a
full battery; absent is the default.

What immersive does not hide is the launcher's taskbar on a large display: that
is the launcher's own window, not a system bar, and neither the settings that
disable it nor killing the process that owns it reliably removes it. On such an
AVD, shoot the phone size only, or the frames carry another app's UI across the
bottom.

## Android 14 does not honour the immersive setting, so the app has to ask

Five attempts on 2026-12-23/24, in order, each with the frames to prove it:

1. `settings put global policy_control immersive.full=*` sent as a bare
   argument. The device shell expanded the `*` into its working directory, the
   setting stored garbage, and the harness printed that it had set it.
2. The same value quoted, plus a readback. The setting then read back correctly
   and the status bar was still in every frame.
3. The readback plus a restart of the app, on the theory that a window takes its
   bars when it is created. Still there.
4. A restart under the policy with the immersive confirmation suppressed first.
   Still there.

So on Android 14 the policy is not honoured at all, whatever the window's age.
The only reliable route is the app asking for its own window:

```dart
  // Capture-only: hide the system bars so a store frame is the app and nothing
  // else. Off unless the capture lane passes --dart-define=CAPTURE_BARS=true,
  // and compiled out of release builds, so a shipped app behaves exactly as if
  // this were absent.
  if (!kReleaseMode && const bool.fromEnvironment('CAPTURE_BARS')) {
    await SystemChrome.setEnabledSystemUIMode(SystemUiMode.immersiveSticky);
  }
```

Two consequences that are easy to get wrong:

- the capture job must build **profile**, not release, because `!kReleaseMode`
  makes the hook inert in a release binary. Profile is AOT-compiled with no
  debug banner and draws the same screens.
- the guard needs its own proof: build release **with the same define**, install
  it, and show its bars are still there. Without that picture the guard is a
  claim.

One app, one diff. Six apps each carrying a startup hook should be six readable
diffs, not one "harness change" commit.
