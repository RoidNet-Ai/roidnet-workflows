# Store art, 21 December 2026: what was wrong, what was measured, what was withdrawn

Written after a day of chasing a screenshot rejection. The individual fixes matter less
than the six findings below; each one is a rule that was missing, and each one cost
someone time today.

## 1. A store frame with no generator behind it is a picture nobody owns

ehliyetsinav shipped ten Play frames per locale, but its generator only ever drew eight.
Frames 09 and 10 were committed as finished PNGs by hand, so nothing could reword them,
nothing could re-render them, and nothing noticed when both carried a claim the app does
not make ("60% free & open", "Start free right away"). The English listing also ended up
with two Turkish screens under English captions, one of them a duplicate of the other.

The same shape in asvabprep: eight Play frames and no image code anywhere in the repo.

Rule: a frame that ships is drawn by code in the repo that drew it. If a frame cannot be
regenerated from the repo, it is not a store asset, it is a screenshot of a screenshot.

## 2. The store capture canvas has no single home

318 of the 356 harnesses that set a physical size used `Size(1170, 2532)` - the iPhone
12/13/14 canvas, 390x844 at 3x - with a comment explaining it was chosen so store-frame
text reads like a real phone rather than a tablet. Sound reasoning, wrong canvas: 174 of
301 sampled Play sets carry an iPhone canvas, status bar and proportions included.

There is no template repo carrying that constant. `basics-template` has no screenshot
harness at all, and the nearest thing in `skills` is a logical size with no physical
canvas. So the fleet's Play frames are the output of a number that exists only as
hundreds of copies and that no repository owns.

The corrected constant now lives in `skills/flutter/reference/store-capture-canvas.md`:
1080x1920 at 3x, 360x640 dp.

## 3. The two stores do not share a limit, and a fixed count cannot satisfy both

Play takes eight phone screenshots, the App Store takes ten. ehliyetsinav's generator
drew one fixed count for both and wrote ten files into the Play folder, two of which
could never upload. A fixed count per store is the same mistake as a fixed canvas.

Fix applied: the Play set picks its eight by caption index rather than truncating, so the
better copy survives; the App Store set keeps all ten.

## 4. Two Play trees is worse than a wrong frame

yds, zakatcalculator and ehliyetsinav each carry two Play screenshot trees: one live, one
stale, with nothing in the repo saying which is which. yds's live tree is 1080x1920 and
its stale copy 1170x2532; zakatcalculator's `fastlane` tree is 1170x2532 while the `store`
tree beside it is 1080x1920; ehliyetsinav keeps a copy under `tool/store_old/v2/`.

Someone will edit the wrong one, and the edit will look like it did nothing. The fix for
an existing one is to delete the stale tree, not to leave it with a note.

## 5. The store tree has no schema, so every mistake uploads

A 1290x2796 phone frame named `search.png` inside the feature-graphic folder becomes the
feature graphic. A 1024x500 feature graphic inside an App Store folder becomes a
screenshot. A Play folder with one frame cannot be saved at all. A set that lives only in
`test/screenshots` is an app with no Play set.

`checks/check_store_tree.py` enforces the rule from the pixels rather than the folder
names, because the folder name is what is wrong. It carries its own self-test: one
fixture tree per rule, each violation asserted, a clean tree asserted silent, and a repo
with no images asserted to be a note rather than a pass. The self-test caught a real
overlap before the first commit (a second fastlane tree is also a second Play tree), and
the fix was to the fixture, not to the assertion.

## 6. A paywall photographed without a seeded price is a photograph of a failure

Four confirmed broken paywall frames across the fleet: bruttonetto (`10_10_paywall`,
"The store is not available right now"), securityplusprep (`03_paywall`, "Plans could not
be loaded"), walkingplan (designed 06, "Prices are not ready yet"), asvabprep (07, "Plans
are not available right now"). One worse than those: awscloudpractitioner renders the
full price ladder and then, underneath it, "Plans could not be loaded. Check your
connection and try again." - a working price list and a broken promise in one picture.

67 of 411 harnesses avoid this by switching purchases off entirely, which is a legitimate
choice - screenshots sell the value, not the price - but it means only 21 of 411 harnesses
photograph a paywall at all, and every one that does without seeding a price photographs
a failure.

## Two numbers withdrawn, and why

- **"214 Play sets would be rejected for their aspect ratio."** Withdrawn. It rested on
  Play's requirement being 2:1; the live Play Console Help page says "For standard phone
  and tablet screenshots, the maximum dimension can't be more than 2.3 times as long as
  the minimum dimension". The "twice as long" wording came from a search snippet, not the
  page. 2.164:1 and 2.167:1 are inside the requirement. What the canvases do cost is
  large-format promotional eligibility, which asks for exact 9:16 at 1080x1920 or more.
- **"295 questions in asvabprep's bank."** Withdrawn. It counted literal `Q('...')`
  entries; the bank is generated (`_facts` expands term lists, `_computed*` emits
  arithmetic batches). Measured by running it: 1104 questions, 383 free, per section
  198/69, 195/68, 126/44, 70/24, 123/43, 114/39, 105/36, 95/33, 78/27.

Both were the same failure: a check that could not see the thing it was asked about,
reporting a clean or confident number. The guard against it is a self-test that proves the
check can fail, and a second source that disagrees.

## The phantom commit

An agent reported "generator patched at 173361b" on 20 December. `git cat-file` against
the full history and the GitHub API both returned "No commit found for SHA: 173361b": the
patch existed only in that agent's sandbox and was never pushed. Any report that cites a
sha gets checked against the remote before the next agent builds on it, and the check
costs one command.

## 7. An Arabic listing with no Arabic frame

26 of the 200 repos carry Arabic store metadata - `title.txt`, `short_description.txt`,
`full_description.txt` - and not one Arabic screenshot anywhere in the repo. The listing
is in Arabic and every frame under it is in another language: a store page that promises
a language it does not show.

Found by chasing a different question. A static pass over every theme said five apps name
an Arabic face the pubspec does not carry, which would draw boxes in a capture; opening
one Arabic frame from each showed three of them fine, and the other two - learnhindi and
netoespana - had no Arabic frame to open at all. The font question was a false positive in
four cases and a real one in ibsdiary only; the missing frame was the finding underneath it.

The list, all 26: arabiccalligraphy, asvabprep, baccalc, ctet, dgspuan, doadzikir,
endofservice.calculator, finiquito.calculator, geometryformulas, ilmihal,
indiasalary.calculator, knitting, kredihesap, learnhindi, medterms, mtvhesap, netoespana,
organicchemistry, peygamberkissalari, rrbntpc, spicesubstitutes, teskepribadian,
timestables, uae.gratuity.calculator, uk.redundancy.calculator, watertracker.

## 8. Boxes pass every dimension check

An Arabic store frame in ibsdiary was drawn entirely in boxes - every glyph a .notdef
rectangle - and it passed the folder schema, the size rules and the count rules, because a
box is 1080x1920 in RGB like anything else. A check that measures dimensions cannot see
whether the pixels contain letters.

The cause is a disagreement between two environments. The theme set `fontFamily: 'Noto
Sans'` and fell back to `'Noto Sans Arabic'` and `'Noto Naskh Arabic'`, neither of which
the pubspec carries. On a device the system supplies an Arabic face, so the app looked
right; in the Flutter test renderer there is no system fallback, so the capture drew boxes
and nothing else noticed. Fixed by leading the fallback with Almarai, the face the app does
bundle, then re-shooting through CI.

The condition is two-part, and the second part is what stops a false alarm: an app draws
boxes when its frames come from the Flutter test renderer **and** its theme names a face
the pubspec does not carry. A repo whose frames are drawn by the HTML renderer resolves
fonts from the system and is fine however its theme is written - citizenshiptest and
gramstocups ship 1170x2532 and 1080x2160 canvases with alpha, which the Flutter capture
pipeline does not produce, and their Arabic is correct. ibsdiary was the only repo of the
fleet with both conditions.

## 9. A comment made the bug permanent

attendance's renderer called `graphics()` with `args.out + "app-store"`, so every
render wrote `feature.png` - 1024x500 - into `app-store/<locale>/`, the folder that
takes 1290x2796 screenshots. Above that call sat a comment:

    # search and feature belong beside the frames they ship with:
    # app-store/<lang>/search.png and feature.png is where the committed
    # set keeps them, and a second copy under graphics/ is two sources of truth.

The comment is why the file was there. Someone noticed the asset in the wrong place,
decided it was deliberate, and wrote the decision down as a rule - and after that,
moving the file looked like creating a second source of truth. The same call was in
medicationreminder, menopausetracker and kneerehab; all four now write to
`graphics/<locale>/`, and attendance's and menopausetracker's committed trees had the
graphic moved out of `app-store/` as well.

The lesson is not "check the folder". It is that a comment asserting a wrong
invariant outlives the person who could have caught it: the next agent reads the
comment, not the schema, and the schema check fails a file that the comment says
belongs. When a folder's contents are wrong, the line that writes it and the sentence
that defends it have to go in the same commit.

## 10. A crop can be cut and still pass every check we had

A store frame is a capture placed inside a card and clipped by the card's edge. The
crop is chosen by an offset (or, in three repos, a declared bottom row). Nothing
checked where that edge landed, so a frame could slice a line of text in half, or cut
a button through its middle, and still be the right size, cut from the right commit,
rendered by the right tool, and byte-identical to the previous one.

At the time of writing, 44 frames across the eight store-ready repos were doing this.
attendance was the worst: its "Save a backup" button, a "Sessions missed" heading and
several Arabic lines were cut horizontally. medicationreminder had already hit it and
fixed one frame by hand, with a comment explaining that at the English number "the cut
landed inside the closing paragraph and sliced a line of text in half". One person
solved the class once, correctly, and it was never generalised.

The fix is a per-language offset derived from the capture's own ink profile: the row
the card's top and bottom edges land on must be blank in that language's capture. A
single offset per frame shared by both languages cannot be right when the rows are a
different height, and `PLAY = APPLE[:n]` cannot be right when the Play card is shorter.
Where no blank row exists, the derivation refuses the frame rather than picking the
least-bad row.

Two checks were tried and rejected, and the reasons matter more than the rule:

- `os.path.exists(frame)` after rendering. It asks whether a file is there, not
  whether this run produced it, so a renderer whose chrome call silently wrote nothing
  reported success eight times and left last run's frames in place. The repair is to
  delete the target first; the lesson is that an existence check is not a freshness
  check.
- A minimum blank margin of 17 rows at every edge. It flagged 91 of 152 frames, and
  it measures margin when the requirement is integrity. A rule that fails three
  quarters of a good set does not raise the bar; it teaches everyone to click past it.

The standard is that nothing is cut: no glyph, no control, no row of text. Whether a
frame is also *tight* - content ending a few pixels above the edge - is a judgement
made by reading the frame at full size, and it is reported as a candidate, never
failed automatically.

## 11. A store set is only as current as the last commit, and a frame that reads the clock is only correct on the day it was shot

Two defects with one cause: the frames asserted the moment they were made.

**The clock.** Five of the eight apps printed a date or a countdown that came from
`DateTime.now()` at build time, so the frame was true for one day:

| app | what the frame prints | where the read was |
| --- | --- | --- |
| petrecords | "10 Jan 2027 · in 20 days" | `lib/ui/record_view.dart` `dueLabel`, and `lib/ui/signature_page.dart` passing `DateTime.now()` into `dueStateLabel` |
| weddingledger | "1 May 2027 · in 131 days" | same two call sites |
| kneerehab | "Prepared 21 Dec 2026", dated history rows | `report_page.dart`, `clinic_sheet_page.dart`, plus the harness seeding back from `DateTime.now()` |
| menopausetracker | the thirty-day grid, "Prepared <date>", the trends window | `signature_section.dart`, `report_page.dart`, `clinic_sheet_page.dart`, `trends_page.dart` |
| attendance | "Today: 2 lessons", "Today's register" | relative words only, no printed date: left alone |

The next morning every one of those frames would differ from its golden with no
commit to blame, and the red would arrive every day until someone re-shot the set
- which would bake the new day in and guarantee the red the morning after.

**The fix is postpartumrecovery's shape, finished.** That app already reads the
clock through `package:clock` and has `test/clock_seam_test.dart` failing the build
on a direct `DateTime.now()` in `lib/`. kneerehab and menopausetracker had the
dependency and one file using it, and nothing else; petrecords and weddingledger
did not have the dependency. All four now read `clock.now()`, their capture harness
draws inside `withClock(Clock.fixed(kShotAt))` with `kShotAt` = the day the set was
shot, and each has the guard test.

**Proof, both ways.** Pinned to 2026-12-21T09:30Z, all 84 captures came back
byte-identical (14 + 12 + 28 + 30) and all 68 rendered frames came back
byte-identical, so the fix changed nothing visible and the sets stand. Then the pin
was shifted one day on a scratch branch: petrecords 4 of 14 captures changed,
weddingledger 4 of 12, kneerehab 10 of 28 (the log and every report), menopausetracker
12 of 30 (home, log, trends). The pin reaches the frames; the fix is not inert.

**The branch.** `captures_commit` proved which head the captures came from but
nothing compared it against HEAD, so a lib commit after the captures were shot could
move a pixel and the frames would still certify the old tree - the captures do match
the commit they came from, because that commit is in the past. `render.py` now has
`check_freshness`: commits since `captures_commit` over `lib`, `pubspec`, `assets`
and the captures directory must be zero, and it refuses to build with the commits
listed and the way out named. Proved by committing a one-line change to `lib` and
watching the render refuse.

**Still open, named rather than fixed:** kneerehab and menopausetracker `render.py`
never verified provenance at all - `check_captures` exists only in petrecords and
weddingledger, and the other two printed `captures_commit` and built from whatever
was on disk. They now have `check_freshness`, which is the half that catches a set
falling behind the branch; the provenance comparison is still missing there.

**Left as content, not a defect:** ibsdiary and medicationreminder seed literal
fixture dates ('2026-12-19', '2026-12-10') rather than reading the clock, so nothing
goes red - but those dates will read as old to a buyer within weeks. That is a
decision for a future re-shoot, and it is written down here so it is found rather
than discovered.

**The rule for the next person:** before an upload, `git rev-list --count
<captures_commit>..HEAD -- lib pubspec.yaml pubspec.lock assets store/captures`
must print 0. "Reproduced once" is a proof at a moment; that number is the proof at
upload.

## 12. Fallbacks to make honest

A fallback that renders a database key as if it were a label is worse than one that
renders nothing: the frame looks right and says something the app never says. Found
on petrecords, where a fixture value that was not a spec id printed `groom` in a list
of capitalised categories while the app itself was correct.

Two ends to close, in order of cheapness:

1. **The capture harness.** Done on petrecords: `test/fixture_ids_test.dart` reads the
   spec's choice ids and every `'<field>': '<value>'` in the `*shots_test.dart` files
   and fails if a value is not an id. It reads the same files the capture reads, so it
   cannot drift from them. Copy it into the other seven when their capture harness is
   next touched.
2. **The app.** A choice value that does not resolve should render nothing, not the raw
   key. Not changed yet; it is a display decision and belongs to a person, not to a
   store frame. Named here so it is not lost.

## 13. The capture harness silently shoots nothing, and the clock pin that makes it reproducible

Two faults found in renewalguard on 22 December 2026 while shooting at a pinned
instant. Both live in the copy of the capture harness every app carries, so both
will hit every app the first time it is re-shot. Fix them where the harness is
copied from, not once per repo.

And be plain about the weak link: there is no shared copy of the capture test, so
this file is the only carrier. A repo whose owner never reads it never gets the
fix. Measured on 22 December 2026, not remembered: nine repos carried the skip,
all nine are fixed, none remains. The four found that day are citation 9532375,
coparenting a1096d4, renewalguard 4773240 and rentledger 0fa172e; the five found
before them are petrecords ccd4cab, weddingledger eff7cc5, ibsdiary be60e0c and
the two that were fixed without a separate commit of their own.

The count is checkable, and how it was checked belongs here, because a rule that
says "we swept the fleet" without saying how is a rule nobody can check. Code
search is not available for this org: it returns zero even on a known file in a
public repo (`repo:RoidNet-Ai/petrecords filename:store_shots_test.dart` ->
total_count 0), so an hour can be lost proving that. The sweep instead enumerated
the org over REST (1,164 repos), pulled every repo's recursive git tree (1,164 of
1,164, no failures), and scanned every .dart file under test/, tool/,
integration_test/, bin/ and scripts/ - 9,147 files in 1,063 repos. Run it the same
way and you should get the same nothing.

Since 22 December the copy is guarded at push time instead of by reading:
`checks/capture_guard.py` refuses a capture harness whose body returns early on a
positive existence test, and `checks/prepush_gate.sh` runs it on the staged
harness as step 3c. A repo that adds the guard now fails its own push, which is
the difference between stopping the next copy and finding the last one.

**`_shoot` skips a frame whose file already exists.** It returns early when the
target path is present, which means a re-shoot into a populated capture directory
writes nothing at all - and then the run fails at teardown with "an animation is
still running even after the widget tree was disposed", which points at the widget
tree and not at the empty directory. The tell is that no capture's mtime moves.
The rule is therefore not tidiness: delete `store/captures` (and
`store/captures_play`) before every shoot. If the skip is kept, it must be loud -
name the files it skipped and fail, rather than returning quietly.

**A capture test gated behind a define compounds with that skip.** movingday's
shoot runs only with `--dart-define=CAPTURE_MODE=true`; without it the test
*skips*, and `_shoot` then writes nothing because the files exist. A plain
`flutter test` therefore reports success and leaves the old captures in place, so
the frames are re-rendered from yesterday's data and nothing says so. Whenever a
harness is gated by a define, the note belongs on the define, and the check before
believing a run is that the capture mtimes moved.

**The engine's system-fonts message is a race at teardown.** It arrives on an
async turn, and when nothing wrote a frame in between it is still pending when the
tree is disposed, so the run dies with the same animation message. Two changes
make it stop: pump and settle before the test body returns, and pump the next
tree straight over the previous one instead of through an empty `SizedBox` that
gives the queued relayout nowhere to run.

**And the pin that makes a re-shoot reproducible.** A capture that prints dates
asserts the day it was shot: renewalguard's four captures shot on a different day
differed from the committed ones in 281 rows out of 2532, every one of them in the
countdown band, with no commit to blame. The fix, already in petrecords,
kneerehab and menopausetracker and missing from the other ten:

- `lib/` reads time through `clock.now()` (`package:clock` as a direct
  dependency), never `DateTime.now()`;
- `store_shots_test.dart` freezes `kShotAt` with `withClock(Clock.fixed(kShotAt))`;
- `test/clock_seam_test.dart` fails on a new `DateTime.now()` **and** fails if the
  capture test stops pinning. A pin without the second half decays: someone adds a
  read six months later and the captures move for no visible reason.

Proven on renewalguard rather than asserted: two runs at the pin are byte-identical
across all ten captures; moving the pin eight days changes 1295 rows of the
signature capture and 1462 of the home capture and leaves the library screen, which
carries no dates, byte-identical.

**The pin is a literal that gets refreshed, and a local can shadow the import.**
Two things learned applying that pin to medicationreminder:

- The pin is a fixed literal, not `today at 07:00`, so a run next week draws the
  same day as a run today. But it is refreshed at each deliberate re-shoot: a set
  re-shot for a real reason is shot on that day, not on a date carried over from
  an older shoot, or the art accumulates age nobody chose. The comment sits next
  to the literal, because that is where the next person will change it.
- `medicationreminder` already had a local named `clock` (the formatted hour, used
  in a notification payload). A local named after an import shadows it, and the
  error lands on the line *above* the local - `referenced_before_declaration` on
  `clock.now()` - rather than on the shadow itself. Rename the local
  (`clockLabel`), not the import.

Proven on medicationreminder: with the seam and the pin, a capture run at 14:46
UTC reproduced all 24 committed captures byte for byte, including the four home
frames that had been moving with the hour. The second run, at a different real
hour, and a third on the following day, are what turn that into a proof of the
clock rather than of one run.
