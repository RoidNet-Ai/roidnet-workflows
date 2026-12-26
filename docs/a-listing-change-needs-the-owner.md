# A listing change is not a build, and it is not ours to make

Written 2026-12-26, after finding seven stale stats frames that were committed in
their repos and not live on any store.

## The capability

A store listing and a build are separate things on Google Play. Screenshots,
the feature graphic, the description and the icon live on the listing, which is
edited and published on its own:

1. Play Console, the app, Grow users -> Store presence -> Main store listing.
2. Graphics: remove or replace the screenshots for a device type and language.
3. Save, then Publishing overview -> Send for review. A saved edit sits as a
   draft until it is sent.
4. With managed publishing off, an approved change goes live by itself; with it
   on, approved changes wait for the publish click.

So a frame that is wrong, stale, or carries a claim the app would not make can
be pulled from a live page in minutes of work, with no build, no version bump and
no rollout. Review can still take hours to seven days, and Google's own page says
so, so this is faster than a release and not instant.

Two limits worth knowing before planning around it:

- Play requires a minimum of two screenshots to publish. A set cannot be emptied
  down to one to hide a bad frame; something has to take its place.
- On the App Store, screenshots belong to the app version rather than to a
  standalone listing, so the same move generally needs a new version
  submission. Do not tell anyone the Play route applies there without checking
  the current rule for the account in question.

## The rule

**A listing change changes what a buyer is promised without changing the app, so
it is the owner's decision and not the lane's.** The same person who has to
approve the words on a store page has to approve taking a screen off it.

What a lane may do on its own: work out exactly which frames would come off and
what would replace them, and say so in one message with the reason. What it may
not do: press the button, or describe the change as a fix that was made.

## Why this is written down

The seven apps in the exam fleet carried a stats frame showing "17/25 - On
target" for a record their own pass mark would render as "Failed". The frames
were committed and none of the seven was live on Play or the App Store, so the
defect was real and the exposure was not. Had they been live, this route - remove
the frame, send the listing change, leave the rest of the set - would have been
the smallest honest fix available, and it would still have needed his word.
