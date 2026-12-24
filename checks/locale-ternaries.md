# A two-language conditional is a defect only where a third locale exists

`isAr ? 'arabic' : 'english'` appears 181 times across the fleet. It is a defect
in **four** of those places. The difference is not the line, it is the number of
languages the app declares.

## The rule

A repo with two locales or fewer is out of scope: one of the two branches is
what everyone gets, and for half of them it is right. A repo with three or more
shows a real user the wrong language, and no check we own sees it, because both
branches are valid strings in valid languages and both render.

So the locale count comes first, the pattern second. `checks/locale_ternary_gate.py`
counts `lib/**/app_*.arb` before it reads a single conditional:

- two or fewer locales: out of scope, reported as `ok`, not as clean;
- no ARB files at all: `n/a`, the count is unknown, nothing claimed;
- three or more: list every `isAr ?`, `isArabic ?`, `isRtl ?` outside `lib/l10n/`.

The middle case is the one that matters. A gate that cannot count locales and
says "clean" is a gate that lies; one that says "everything is a defect" reports
181 problems where 4 exist, and a check that reports 181 problems earns a place
on the ignore list within a week.

## What it found

81 fleet checkouts: 3 flagged, 70 with no locale count to judge by, 8 in scope
and clean.

- `satprep` (ar, en, es): the app name in `app_config.dart` and on the splash.
- `asvabprep` (ar, en, es): the app name, and its WhatsApp support message - a
  Spanish user gets an English message, which is real copy rather than a brand.
- `ielts` (ar, en, tr): the app name.

Three of the four are the app's own name, and a brand name that does not change
with the interface language is not a defect. The fourth is.

## The other number

68 of the 79 repos declare no ARB files at all. That is a fact about the fleet's
localisation, not a defect in any one app: most of these are single-language
apps where `isAr ?` is dead code or an Arabic branch nobody reaches. It matters
when someone asks which apps are actually in Arabic, and not before.
