# Every composer declares its panels, so a check can read them

Proposed 2026-12-26, after one set carried three defects that no check could see:
a panel nothing wrote, two panels of one screen, and a caption that sent the
reader to a screen the picture was not.

## The problem the format solves

A store set is a list of panels: a capture, a caption, a locale. That list lives
inside each composer as whatever shape the person writing it chose - a list of
tuples, a dict, a loop that names files by index. Three things then go unnoticed:

- A file in the set that the table does not write. It is art nobody can
  regenerate, and it looks official for a year.
- Two panels drawn from one screen. The captions differ, the picture does not,
  so at least one caption is a lie.
- A caption that points at a different screen than the one under it.

None of these is visible in a picture-by-picture review, because each panel looks
fine on its own.

## The format

One table per composer, in a module that imports nothing, so a check can read it
without the composer's imaging dependencies:

```python
# tools/frames_table.py
PANELS = [
    # capture,        caption,                          locale,  screen
    ("en_home",       "Your mission: pass\nthe ASVAB",  "en-US", "home"),
    ("en_question",   "Large text, four\nclear answers", "en-US", "question"),
    ("en_answer",     "Every answer\nexplained",        "en-US", "answer"),
]
```

`capture` is the file the harness writes. `caption` is the text drawn on the
panel, in the panel's own language. `locale` is the store folder it ships to.
`screen` is what the capture shows, from the closed list below.

The closed list is the point: a free-text field cannot be compared, so a check
that reads it can only report that something was written.

| screen | what the picture is |
| --- | --- |
| `home` | the first screen, before any drill |
| `question` | a question with its choices |
| `answer` | a question with the explanation revealed |
| `review` | the mistakes or after-action review |
| `stats` | progress, streak, results |
| `settings` | settings or language |
| `store` | a list of rooms, stations or sections |

A screen a set needs that is not on this list is a reason to extend the list
deliberately, in one commit, with the check taught about it.

## What the check refuses

- **orphan** - a file in a store directory the table does not name.
- **missing** - a panel the table names that is not on disk.
- **repeated picture** - two panels whose captures are identical bytes.
- **wrong screen** - a caption that carries an imperative ("tap", "open", "toca",
  "abre") and a word for a screen family other than the panel's own.

And a fifth rule about the repo rather than the set: **a repo with no table is
reported as unmeasured, never as passing.** An absence reported as clean is the
failure every check in this fleet has been built against.

## The blind spot, stated

A caption that points at the screen the reader is already on is not caught -
"Tap a question to open it" over a question screen passes, because catching it
needs a reader. Say so in the check's own docstring rather than letting the next
person discover it.

## Adoption

One repo at a time, the same shape as the art manifest: one file the fleet
copies, one table each repo supplies. Do not add a table to a repo that has no
composer to read it - a table nothing generates from is a claim, not a
declaration.

Worked example: `asvabprep`, `tools/frames_table.py` and
`tools/check_set_files.py`. Before it, that set shipped a Settings panel from an
earlier batch, two Arabic pairs of one screen under different captions, and a
caption reading "Tap a station, see its questions" over a question screen.
