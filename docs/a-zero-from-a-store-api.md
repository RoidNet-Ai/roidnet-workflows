# A zero from a store API is not a measurement of absence

Written 2026-12-24, after checking 35 repos against Play and the App Store.

## The shape

An API that answers "nothing found" and an API that is refusing to answer look
identical from the caller: a 404, an empty result set, a zero. Bot walls,
regional consent pages, rate limits and a wrong identifier all produce the same
shape as "this app is not published".

So a sweep that reports "0 of 35 are live" has reported nothing until it shows
it could have found a live one.

## The rule

Every absence claim carries a control from the same pass, and the control is
named in the report: something known to be live that came back live, and
something known to be absent that came back absent. If the control fails, the
zero is UNKNOWN, not zero.

## The worked example

budgetplanner's fleet check, 2026-12-24. Thirty-five repos: Play returned 404
for every applicationId and the Apple lookup returned resultCount 0 for every
bundle id. On its own that is indistinguishable from a blocked client. With
controls in the same pass - com.roidnet.budgetplanner and
com.roidnet.pregnancytrackerdaybydaycalculator returning 200 on Play,
com.roidnet.menopausetracker returning 404, and com.apple.Pages plus
net.whatsapp.WhatsApp coming back live from the Apple lookup - the zeros became
a measurement: the fleet does publish apps, this check finds them, and these 35
are genuinely unlisted.

The same rule applies to a repo read: a tree with no `fastlane/` images is
"nothing committed there", not "no art exists", unless the sweep says where it
looked.
