# Two strings, two units: the two port bugs that copy cleanly

Both of these were found in kneerehab on 2026-12-22, and both would have been
copied into the next port by the pattern rather than by intent. `shot_units.py`
in this directory fails an app that has either.

    python3 checks/shot_units.py --root /path/to/clones

## The locale is a language; the prefix is a file name

The capture loop builds a file prefix, `ar`, `ar_tablet`, `home_ar_tablet`, and
it is tempting to hand that same string to the app as its locale. It is not a
locale. kneerehab had

    final lang = (arabic ? 'ar' : 'en') + layout.suffix;   // 'ar_tablet'
    ...
    locale: Locale(lang)

so every Arabic tablet capture drew an **English screen inside an RTL layout** -
"Add entry", "Pain before the session", right-aligned. Nothing failed. The run
was green, the check job was green, and the picture was wrong: a frame that reads
as a broken translation in an app that has none.

An unknown locale makes the app fall back to its default language while the
`textDirection` stays what the harness set. The two are separate decisions and
must come from separate values: the language code goes to `Locale`, the prefix
goes to the file name.

The ports do not share a Dart helper - six separate capture tests, each with its
own boot function - so the rule lives in the guard rather than in a shared
function. Any value built out of `'ar'`/`'en'` plus something else that reaches
`Locale(...)` or `'locale':` fails.

## An offset's unit is the mechanism that applies it

Same word, two units:

| app | mechanism | unit |
| --- | --- | --- |
| kneerehab | `im.crop((0, off, ...))` on the capture | a **capture row**, used as measured |
| medicationreminder, menopausetracker, petrecords | same | capture row |
| ibsdiary, attendance, postpartumrecovery | `margin-top:-Npx` inside a scaled card | a **logical pixel** of the profile's `screen_w` - half a capture row at ratio 2.0 |
| weddingledger | crop on the iPad profile, CSS shift on the phone profile | one of each, declared per profile |

kneerehab's tablet offsets were first written as logical px, from the ibsdiary
habit. On a 2064-row capture drawn at 1032 logical the number landed 45 rows
above its band, so the frame opened inside the app bar in one language and in the
gap above it in the other. Only the band measurement caught it.

So `set_config.py` declares `OFFSET_UNIT`, and `render.py` must apply the offset
the way that unit says: a capture row goes through a crop, a logical pixel goes
through a CSS shift. The guard checks the declaration against the mechanism, so a
number measured in one unit cannot be pasted into the other.

A band measurement is the only thing that reads the right unit out of the pixels:
a row differs from its median by more than 6, measured from that capture's own ink
profile, per language.
