# A build flag must not change what the app promises

Found in `RoidNet-Projects/airesumebuilder.atscv`, 24 December 2026, twice in one
afternoon.

The app reads a `--dart-define=AI_PROXY_URL`. No workflow passes it, so every
release build has no AI. The code knew: the enhancer button is drawn only
`if (AIConfig.isConfigured)`, and the outreach page says so instead of failing.
Two things did not know:

- the **home screen** showed a "3 AI credits" chip in every build, including the
  ones that could never spend a credit;
- the **store listing** promised outreach drafts - "a LinkedIn message, a
  follow-up a week later and a thank-you note" - in five languages, for a
  feature no release build renders.

Both were true of the source and false of the app anyone would install.

## The rule

**A flag that turns a feature off in release turns its promises off too.** Every
place the feature is advertised is part of the feature: the button, the chip, the
counter, the empty state, the store copy, the screenshots. If the build cannot
do it, none of them may say it can.

The failure is quiet because each half is defensible alone. The gate is correct
in the code. The copy is correct about the code. Only the pair is a lie, and
nothing in a review of either half shows it.

## Where to look, per app

1. List every `String.fromEnvironment` and every secret a release lane may leave
   empty. Those are the features that vanish in a release build.
2. For each one, grep the UI for what it advertises - labels, chips, counts,
   empty states - and check each is behind the same condition as the feature.
3. Grep `store/listing/` and the composed frames for the same claim. A store
   page is the promise a user installs against, and it outlives the build that
   was current when it was written.

## The shape that avoids it

Keep the dormant feature and its advertising in one widget or one file, gated by
one expression, so a build without the flag has nothing to un-promise. When that
is not possible, the copy generator reads the same flag the UI does.

This is a rule for people and reviews, not a script: the promise and the flag do
not share a syntax, so no grep can pair them. The nearest thing to a check is the
one already in the kit - the store copy gate refuses a price or a free claim -
and the general case needs a person asking, per flag, "and what does the store
page say about this?"
