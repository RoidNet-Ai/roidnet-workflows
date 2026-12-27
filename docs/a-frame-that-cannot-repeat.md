# A frame that cannot repeat is not a store frame

Written 2026-12-27. Read this before writing or changing a capture harness.

## The shape

A capture harness renders a screen to a PNG, the manifest records the sha256 of
that PNG, and the gate compares the two. All of that assumes the same screen
renders to the same bytes twice. It does not if the screen draws anything taken
from the wall clock.

Two flavours, both found in the fleet on the same afternoon:

- **A live value.** mileagetracker's home frame draws a trip in progress with a
  `RunningClock` that formats `now - startAt` as `HH:MM:SS` and repaints every
  second. The committed frame says `00:37:12`. Every render produces a
  different file, so the gate can never pass twice and never fails in a way
  anyone can attribute. This is the worse one: it moves every second, so
  nobody looking at two frames a week apart will ever see it.
- **A date.** A frame that prints today's date, or counts days from one, moves
  once a day. It fails the morning after it was committed, and the natural
  response is to re-render, which fixes it until tomorrow.

## The rule

A captured frame may draw a clock-derived value only when that value is
invariant under the clock. There are two ways to make it so, and the fleet
already has both.

**1. Pin the seed under the capture flag, and prove the pin with a test.**
islamicquiz draws a daily question set, which is the most date-dependent thing
an app can show. `test/daily_capture_seed_test.dart` pins the seed for a
capture build and asserts the set is identical on three dates that cannot
collide: `2026-12-21`, `2026-06-01`, `2027-01-31 23:59`. It also asserts the
unpinned set still moves, so the pin cannot quietly become a no-op. A pinned
value nobody tests is a value that gets unpinned.

**2. Freeze the clock at one seam, and derive the fixture from that instant.**
mileagetracker's `RunningClock` now reads `runningClockNow`, which the app
leaves at `DateTime.now` and the capture sets to the instant the frame is
drawn; the trip starts 37 minutes 12 seconds before that same instant, so the
frame reads `00:37:12` because both ends of the stopwatch are one fixed point.
The frame keeps the running state, which is the honest picture of that app, and
stops moving. Verified by rendering twice 70 seconds apart and comparing bytes.

## What not to do

Do not pin a date the screen counts from while the app keeps reading the clock.
That is the same bug inverted: the pregnancy app's fixture sets
`due_date = now + 140 days`, so the countdown it draws is always 140 days and
the frame is still. Pinning that fixture to a literal made the same frame read
`21 weeks / 133 days to go`, and it would read `132` the next morning. The
fixture that looked flaky was the one that was correct.

## How to check a frame in thirty seconds

- For a date: render twice with the clock shifted, `TZ=Etc/GMT-14` and
  `TZ=Etc/GMT+12`, and compare the bytes.
- For a live value: render twice a minute apart and compare the bytes.

If the two hashes differ, the artifact is not a frame. Fix the harness before
touching the art, because re-rendering a moving frame only updates the number
in the manifest.

## The tell

A committed store frame with a live number in it (`00:37:12`, a today's date in
a header, a countdown to a fixed date) was shot once, at a moment that will
never come back. It is worth opening the frames, not only diffing them.
