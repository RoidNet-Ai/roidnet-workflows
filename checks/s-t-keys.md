# Every S.t('...') must exist in every locale table

A missing key does not throw: `static String t(String key) => _v[key]?[lang] ?? _v[key]?['en'] ?? ''`
returns an empty string, so a screen silently loses a word. That is worse than a
wrong word, because a wrong word reads as a translation mistake while a blank
reads as a broken app. It is also invisible to any check that compares the table
against itself.

`check_s_t_keys.py` compares the code against the table:

    python3 checks/check_s_t_keys.py /path/to/app [/path/to/app ...]

Two lines per app (locales, keys referenced, keys in table, then what is missing,
partial or empty), and a final `APPS RED:` count. It fails nothing by itself, so
a caller decides what red means.

It reads the table with a small scanner rather than a regex: values hold braces
(`{n}`, `{pct}%`), apostrophes and adjacent string literals, and a regex that
stops at the first `}` or the first quote reports keys that are there as
missing. The first version of this check did exactly that and reddened three
clean apps.

Red states it reports:
- **missing**: referenced in `lib/`, absent from the table. Renders as nothing.
- **partial**: in the table but without one of the locales the table carries.
  The same defect one language later.
- **empty**: a locale's value is an empty string.

Apps that do not use this table shape (generated `AppLocalizations`, ARB) report
`no S.t table`; they need the equivalent check against their own accessor.
