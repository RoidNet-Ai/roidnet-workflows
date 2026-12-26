# store-sheet


## A check that cannot see the thing it exists for

Gate-21 compares a set's frames to each other and fails when two are the same
picture. It never asked what language the screen inside the frame was in, so
bedtimestories shipped an en-US set of ten English headlines over an Arabic
home screen, an Arabic reader and an Arabic about page - and every check that
set had passed, because none of them was looking at the phone.

The composer made it possible without meaning to: it took the capture path from
the config and the app's own composer fell back to `test/screenshots/ar` when a
locale's captures were missing, so the frames were drawn from Arabic captures
inside an en-US directory and nothing recorded that.

Two things came out of it. The composer now writes `store/frames_provenance.json`
recording, per frame, which capture it drew from and that capture's locale, and
`checks/frame_provenance.py` fails when the two disagree - a fallback that has to
write down that it fell back is a fallback that gets noticed. And the capture
step writes `<name>.locale.json` beside each capture, holding the locale the app
was actually running in, so the folder name is no longer the only claim about
what a capture is.

The lesson is the one gate-6 taught in the same week: a check answers exactly the
question it asks. Gate-6 asked whether the shipped faces together carry every
character and could not see a style that selected the wrong face; gate-21 asked
whether two frames are the same picture and could not see that both pictures
were the wrong language. When a set ships something a person would have caught
by looking, the missing check is usually a question nobody asked, not a
threshold that was too loose.

## A share of the canvas is not portable across aspects

The measured template and the card profile both take numbers as shares of the
canvas. Those shares are measured on one canvas and do not transfer to another:
`frames_geometry.md` records bedtimestories' card top at y 596 on the 1080x1920
Play canvas, which is 0.31 of the height; applied to a 1179x2556 Apple canvas
the same 0.31 put the card 84px low, and the 84px was then misread as a crop of
the capture, which ate the app's own app bar.

So: measure `CARD_TOP` and every other vertical share on the canvas you are
drawing, or anchor them to the copy block above them. A width share does
transfer, because the template scales in width units (`u = W / 1320`).


The store sheet every RoidNet app inherits: one template, one palette loader, one
counts contract, one set of gates. An app supplies its palette names, its copy and
its captures, and nothing else.

    # in the app repo
    python3 store/make_art.py          # renders every size the two stores take

`store/make_art.py` is a dozen lines that call `sheet.render.run(ROOT, CONFIG)`.
`store/sheet_config.py` holds the app's own copy and its palette constant names.
`store/counts.json` is written by the app's own test. `store/captures.json`
declares each capture's state. `store/seeded.json` names any frame that shows a
value the app does not own.

## The measured template

The default template places the phone at a fixed share of the canvas:

    y = min(max(y + 60u, H * 0.29), H - phone_h * 0.94)

That floor is a share of the canvas, not of the copy above it. A headline and
subline taller than the floor leaves room for put the phone on top of the
subline, so the frames whose copy runs longest are the ones that ship cut.
toddlerspeech's Play frames 04 and 05 were cut exactly that way: one subline
entirely under the phone, one half under it. The template also has no tablet
path, so an iPad frame is the phone template at another bleed, which is a crop
of the phone layout rather than the app laid out for a tablet.

An app selects the measured template with

    'template': {'layout': 'measured'}

and an app that does not select it keeps the default, byte for byte. Two
primitives carry the idea, both in `sheet/measured.py`:

    measure_block(lang, frame, max_w, sizes)   the pill, headline and subline
        measured before anything is drawn, returning the height the block takes

    place_device(capture, width=..., kind=..., avail_h=...)   the capture inside
        a bezel at the capture's own aspect: at a fixed width that runs past the
        bottom edge (the phone frame), or shown whole inside the height it is
        given (the tablet frame)

A set measures every frame, takes the tallest block and starts every device at
one top below it, so the set lines up when a shopper swipes and no device can
cover a line of its own copy. The tablet set asks `place_device` for the height
left under the copy, so the tablet is shown whole and its bezel follows the
capture instead of leaving a strip of ground at the edges.

The measured path takes the same four gates. On top of the default config an app
supplies:

    template   {'layout': 'measured'}
    fonts      {(lang, role): filename} under the app's assets/fonts
    lead       line height per language, {'en': 1.16, 'ar': 1.34}
    palette_roles  the twelve sheet colours this app's theme names, by role
    palette_extra  the roles the theme does not name, as the app's own values
    icon       {'glyph': callable(draw, ox, oy, unit, colours), 'span', 'lift'}
    app_counts callable returning the numbers the app really holds

The mark is a callable the app passes in, so this repo never carries an app's
brand.

## A stable decoration seed

`compose()` seeds each frame's decoration from the pill text. It used Python's
`hash()` of that text, which changes with `PYTHONHASHSEED`, so the seed was a
different number in every process. `decorate()` does not read its seed today, so
no committed frame moved when this changed, but the moment it, or an app's own
decoration, starts using it, a re-render of unchanged copy stops reproducing its
own pixels. The seed is now `zlib.crc32(pill.encode()) % 7`: the same number in
every process and on every machine.

## Adding an app

Two lines go in the app's `.gitignore` before the first render:

    __pycache__/
    *.pyc

`store/make_art.py` imports `sheet`, so Python writes `store/__pycache__/` on
every run. That directory was committed twice by accident on this fleet because
nothing ignored it, and a compiled file in a store repo is noise that never
needs to be there.

## Engine rules a new app inherits

The shared Flutter UI lives in `engine/` and the generator copies its files into
every app, so a defect in one of those files is a defect in every app built from
it. Three rules, each paid for by a defect that shipped or nearly did:

1. **An inherited scope read belongs in `didChangeDependencies`, never
   `initState`.** `lib/ui/record_editor.dart` read `AppScope.of(context).spec`
   inside `initState`, which throws, so opening the editor crashed. Seed the
   fields from the record in `didChangeDependencies` behind a `_seeded` flag.
   Fixed in the engine and in five apps on 2026-12-19. Sixteen other repos still
   carried the old file that day, which is the reason this rule exists: the
   defect is the file, not the app it was found in.
2. **A guard that returns without a word is a dead button.** A handler that
   bails on an empty box, a null id or a failed call must change the screen or
   say something: a snackbar, a dialog, or a validator message on the field
   itself. `seat_class.dart` ("Seat them" with an empty name) and
   `settings_page.dart` (restore with empty text) both returned silently and
   fixed themselves in the same commit that found them.
3. **Copy in a shared file must be app-neutral.** The step-1 button in
   `record_editor.dart` read "Next: where it appeared", which is citation's
   wording, and it shipped to four apps that have no such field. No test caught
   it, because nothing asserts button words, and the golden captures recorded
   the wrong label as the expected image. That is the part to remember about
   goldens: one that captures a wrong word protects the defect instead of
   catching it, so a golden is evidence only for what someone has read and
   agreed to. A shared label names only the action ("Next", "Back", "Save");
   app-specific wording belongs in the spec or the app's own content file.

## What the kit refuses to do

Five gates, each one paid for by a defect that shipped or nearly did:

1. **Palette.** Colours are read from the named constants in the app's own theme
   file. A name that is missing stops the render. A sheet cannot wear another
   app's palette, and an app cannot inherit one by default.
2. **Counts.** Every number is filled from `store/counts.json`, which the app's
   test writes from the app's content. A placeholder with no value stops the
   render.
3. **Screens.** A capture must be declared `ok` in `store/captures.json`. An
   error, empty or loading screen in a frame reads as a broken app; the kit
   refuses it rather than trusting whoever captured it to notice.
4. **Prices.** A frame that shows a price must record where it came from in
   `store/seeded.json`, with what has to be re-verified before submission. A
   store screenshot showing a price the app does not charge is a false listing.
5. **Privacy answers.** Every privacy answer exists twice, as prose in the sheet
   and again in the paste-ready block, and the kit refuses a package whose two
   answers disagree when they are compared row by row in both languages. The
   wording of the rule is `checks/store-frame-checklist.md` item 16; this line is
   the pointer to it, not a second copy of it.

## Right-to-left screens

A `Row` inside an RTL page is already mirrored: its first child sits at the right
edge. So a chart of months built as a row of bars from oldest to newest already
runs right to left in Arabic and reads correctly, with the newest month on the
left. Reversing the list for Arabic reverses it twice and hands the reader
English order.

This was proposed, coded and reverted on anxietytoolkit in December 2026: the
Arabic record screen was reported as running against the reading direction when
the frame already had it right. The reversal made it wrong, and the fix was
`git checkout` on the page.

What to do instead: mirror what the platform does not, which is artwork,
illustrations, chevrons drawn into an image, and arrows baked into a graphic. A
layout engine's own row, column, list or progress track is already handled. Read
the rendered frame before changing either: in `ar-SA` the newest month sits on
the left and in `en-US` on the right, from the same list order in both.

## Captures and scans that cannot fail

Two checks in this pipeline reported success while the thing they checked was
wrong, both in December 2026. Neither was a bug in the kit. Both were a check
that could not tell a pass from a wall.

**A capture walk that photographs a modal is green and wrong.** islamicquiz's
emulator walk tapped blind and screenshotted whatever was in front of it. A
purchase sheet opened on the second tap and stayed open, so ten of the twelve
captures in the artifact were the same paywall, and the run still went green.
The artifact looked exactly like a capture set. The walk now asserts the screen
each step expects before it saves anything, clears a modal and re-taps once if
one is in front, refuses to save a frame whose screen is not the expected one,
names the step that failed, and exits non-zero. Any capture script written for
an app has to do the same: one assertion per step, and a red run when the screen
is not there.

**An OCR scan cannot read inside a device mock-up.** The claim scanner reads a
frame's caption band. Text inside the phone of a composed frame is too small for
it: realestateprep frame 06 carried "Pick a room. Start with the open doors,
they are free." inside the phone and the scan returned zero claim words for the
whole frame. A zero on a frame with a mock-up means the caption is clean and
says nothing about the screen. Those frames get read by eye, and the scan result
is reported as what it is: the caption band, not the frame.

**A seam that only fires under an undocumented define is not a seam.** seatingplan
had a date seam before 22 December and it was inert: it took the real day unless
`CAPTURE_MODE` was defined, and nothing in the repo documented that define, so every
plain capture run drew the real day and nothing said so. Three of its goldens moved
the moment the day was pinned, which is how long they had been pictures of the day
the test ran. The fix is a pin a test can set (`Clock.debugPinNow`), documented
where the capture pass is written, plus the guard in the repo's own shot test. A
seam nobody knows to flip is a switch, not a seam.

**Before pinning a day, check the goldens reproduce without one.** Run the
committed goldens against HEAD's code with the real clock and no pin. If they
reproduce, the pin is documentation - it records the instant the frames already
agree on - and nothing was broken. If they do not, the stale goldens are the
finding and the pin is what surfaced them: citation's five frames had been
recorded against older code, so the pin looked like the fix when the real defect
was that the committed pictures no longer matched the app.

**The screen most exposed to a drifting date was the one nothing photographed.**
examcountdown's dial printed a countdown from the real day and had no capture at
all, so no per-frame check could have seen it. That is why the gate for this class
(`.github/scripts/clock_seam.py` in roidnet-workflows) reads `lib/` for a direct
`DateTime.now` instead of comparing goldens: a screen with no picture has nothing
to compare and everything to drift.

## Capturing from the device instead of drawing

`store-sheet/capture/emulator_capture.sh` is a reusable capture walk. It takes
real screenshots from an installed build on an emulator and refuses to save a
frame whose screen is not the one the step expects. Adopting it in an app:

1. Copy it to `tool/emulator_capture.sh` in the app repo.
2. Set `PKG` and `OUT`, and override `PAYWALL` with the app's own purchase-sheet
   text if it differs.
3. Write `walk()`: one `capture NAME 'pattern'` per screenshot, with the taps
   that reach it in between. The pattern must match text that exists only on
   that screen. A bottom navigation bar is on every screen, so a pattern like
   `Daily|Settings` matches the home screen too and the set fills with copies of
   the home screen even though every assertion "passed".
4. Run it from a workflow that installs the build and starts an emulator, and
   let the job fail when the walk fails.

What it costs per app: one file, one `walk()` of roughly one line per
screenshot, and the purchase-sheet text if the app's own differs. It is a small
piece of work per app and it removes the class of defect where the app's copy
changes and the store frames keep saying the old thing.

Two limits to know. A capture set is only as clean as the app's own screens: if
a screen states the free share or a price, the frame carries that claim no
matter how it was captured, so the copy has to change first and the capture
follows. And a capture run needs a device, so it belongs in CI next to the build,
not on a laptop.

## Pushing by URL leaves the tracking ref behind

A lane pushes with the remote URL, because that is where the token goes, and a push
by URL does not update `refs/remotes/origin/*`. `git status` then reports the branch
as "ahead 4" while the remote is level, and the obvious reading - push again - is the
wrong one. Confirm a push against the remote itself:

    git ls-remote <url> refs/heads/<branch>

That prints the commit the remote actually has. It is the only check that answers the
question, and it is the one to quote when reporting a push as landed.

## Where the credential goes, and where it must not

`roidnet-workflows`' own remote carries no credential, so `git push origin <ref>` there fails with
`could not read Username for 'https://github.com'`. That is the remote working as intended, not a
broken clone.

The credential is supplied per push from the vault and never stored in the remote URL, in
`.git/config`, in a script, or in a workflow file. A token in a remote URL is a token in a file that
gets copied - into a worktree, a tarball, a backup, someone's terminal scrollback - and a leaked
token has to be rotated, which is a worse afternoon than typing the push twice.

So a push to a repo whose remote has no credential takes the credential for that one command and
leaves nothing behind. After pushing, `git -C <repo> config --get remote.origin.url` must print the
plain `https://github.com/<org>/<repo>.git`, with no userinfo in it. That check is worth running
after any push that needed a credential, because the failure is silent: everything works, and the
token is now in a file.

## Pushing frames that LFS tracks

`fastlane/**/*.png` is LFS-tracked in the app repos, so a push that adds or changes a
frame is refused with `GH008 ... unknown Git LFS objects` unless the objects are uploaded
first. Name the branch you are pushing, never `main`:

    git lfs push --all <remote> <branch>
    git push <remote> <branch>:main

`git lfs push --all <remote> main` uploads nothing when the work sits on a branch: it
pushes the objects reachable from the ref called `main`, and the new frames are reachable
only from the branch you are pushing. The lfs command exits 0 either way, so the failure
surfaces later, at the push, as GH008 with the object hashes and no mention of LFS.

## Frame limits

Play takes eight phone screenshots, Apple ten per size. The renderer enforces
both, so the count is not something someone remembers. Apple's Arabic folder is
`ar-SA`; Play's is `ar`; the kit writes each to its own.

## Sizes written

    1320x2868 and 1179x2556 phones, 2064x2752 iPad   fastlane/screenshots/<loc>/...
    1080x1920 (first eight frames)                  fastlane/metadata/android/<play>/images/phoneScreenshots
    3840x1646 header, 3840x2560 search              fastlane/screenshots/<loc>/designed
    1024x500 feature graphic                        fastlane/metadata/android/<play>/images

## Two shapes to watch for

A render that reads module-level state rather than carrying it is the shape to watch for: the
measured template keeps its palette, fonts and glyph metrics in module globals set by one
`configure()` call, which is deterministic for one app in one process and would collide the day two
apps share a process. It is not a bug today; it is the shape that becomes one quietly.

A layout written in absolute pixels for one canvas is the other. The search creative is the asset
whose size can move - Apple's 3:2 slot runs from 1920x1280 to 3840x2560 - so its layout is expressed
in 3840x2560 units and scaled by `W / 3840.0`, which is 1.0 at the size this app ships and keeps
that output identical to the pixel. The feature graphic's 1024x500 cannot move, so its absolute
numbers are latent rather than wrong.

## Orphan captures only exist where captures are committed

A capture nothing composes is a file that will be wrong one day with nobody watching. It can only
happen in a repo whose capture directory is **committed**: where captures are build output and
untracked, a stale file cannot survive a fresh checkout, so there is nothing to hunt. Of the nine
repos in the December pin batch, three commit their captures - smallbusinessdeductions
(store/frames), turkishforarabic (test/screenshots) and ekpssprep (test/goldens) - and only those
three could carry the defect. smallbusinessdeductions had 25 and two config frames composed from
captures no test wrote; turkishforarabic had 12 (ten captures per language, six composed);
ekpssprep had none.

So the check has two directions and both belong in the compositor, not in a review:

* every frame the compositor composes has a capture that something writes;
* every capture in the tree is composed by something.

An existence check alone passes on a broken repo, because the stale files satisfy it. That is how
four of smallbusinessdeductions' ten shipped frames came to be pictures the current app cannot
produce. The manifest (store/captures.json there) is what lets the compositor compare the two sets
without parsing the capture test.

## Before you push

    python3 store-sheet/checks/push_guard.py --target origin/main

It diffs the commit against the branch it is going to, and refuses when the
commit removes paths the job never said it meant to remove. A sparse or partial
clone that never materialised part of the tree stages every one of those paths
as a deletion, so a change that touched two files can carry a whole repo's tree
away and still report a successful push. The rejection you get from a
non-fast-forward is luck: on a quiet repo that commit lands.

Declare a real removal in the commit message, one line per pattern:

    Deletes: tool/old_generator.py
    Deletes: store/legacy/*

Renames are reported and do not block. `--selftest` proves the guard on
throwaway repos, and the `push guard` workflow runs that on every push.
