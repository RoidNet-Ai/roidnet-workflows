# Two constants that stood in for a measurement

Both of these were written against one screen, looked correct there, and certified
a defect on another. They are the same mistake twice, which is why they live in
one file: a constant that stands in for a measurement is a belief about a layout
or a string, and the layout and the string both change.

## 1. A label is a value, not a substring of the dump

`grep -F "Check" ui.xml` matches **`checkable="false"`**, which every node
carries. The match lands on the root node, so:

- a tap aimed at the "Check" button is sent to the centre of the screen, and
- every "has the answer been marked yet" test is true on every screen, including
  the ones where nothing has happened.

Four capture runs in the pmpprep harness were spent on this before the harness
kept a screenshot: the screen showed option B selected and a live Check button,
which no log line could have shown.

Match inside the attribute *values* only:

```sh
label_nodes() {
  grep -o '<node [^>]*>' "$OUT/ui.xml" 2>/dev/null \
    | grep -E "(text|content-desc)=\"[^\"]*$(printf '%s' "$1" | sed 's/[][\.*^$(){}?+|/]/\\&/g')"
}
label_has() { [ -n "$(label_nodes "$1")" ]; }
```

The same rule applies to the banned-token gate. A token is a claim when it is
written on the screen; a word that happens to share letters with an attribute name
is not a claim the app makes.

Installed in: pmpprep `tool/store_shots.sh` (7b4ec26), asvabprep
`tool/store_shots.sh` (`tool/label-reader`), nclexrn `tool/store_shots.sh`
(cf879aa). realestateprep parses the dump with `xml.etree` and matches decoded
text values, so it never had this bug.

## 2. A screen edge is a node, not a fraction of the height

The sliced-line gate looked for a text node straddling the counter's bottom edge,
and took that edge to be `0.115 * screen_height`. On a 2796-tall display the real
edge sits well below that, so a question stem cut in half under "Question 1 of 20"
was measured and reported clean - twice, in two different runs, on two different
apps' harnesses.

Read the edge from the counter node the dump already carries:

```python
def counter_cut():
    nodes, _ = dump()
    for text, _x1, _y1, _x2, y2, _cl in nodes or []:
        if re.match(r"^Question \d+ of \d+", (text or "").strip()):
            return y2 + 2
    w, h = size() or (0, 0)
    return int(h * 0.115) if h else 0
```

And when the frame cannot be made clean, take it on another question rather than
nudging the scroll: nudging either hides more of the question or pushes the last
control off the bottom of the frame. realestateprep 0ec7a5d does both.

Installed in: realestateprep `tool/store_shots.py` (0ec7a5d). The other harnesses
have no sliced-line gate yet; when one is added, it reads the edge from the node.

## A string read from a dump is not the string you wrote

Arabic and Hebrew runs arrive from `uiautomator` wrapped in bidi control
characters. The options in pmpprep's dump read `content-desc="A&#10;U+202AUse a
parking lot...U+202C"`, and the same text in the bank carries neither marker. A
comparison of the two fails, and it fails only on Arabic: English matches, the
Arabic question falls through to whatever fallback the code has, and the run
still exits zero. That is the worst shape a check can have, because the fallback
is the branch nobody looks at.

pmpprep 1245561 is the case. Its walker tapped the topmost answer row because
that is what the dump returned, so whether a question was answered correctly was
a property of the bank rather than a choice, and the accuracy in the stats frame
was whatever option A happens to score. The fix reads the question off the dump
and taps the row carrying the bank's answer - and the first version of it worked
on English and silently fell back on every Arabic question, because of exactly
these two characters.

The rule: strip U+200E, U+200F, U+202A to U+202E and U+2066 to U+2069 from both
sides before comparing any string read from a dump, and never match on a string
you have not normalised. Where a harness must fall back, say so on stdout with
the text it could not match, so a fallback shows up in the log instead of passing.

## The general form

Before writing a constant into a capture check, ask what it stands in for. If the
answer is "the position of something on the screen" or "the words on the screen",
read it from the dump instead. A check built on a constant is a check of the
constant, not of the app - and it fails green.

## The third way to fail green

A check that runs and checks nothing looks exactly like a check that passes.
Three of them turned up in one day: a store-shot test that returned early when a
frame was missing and reported as passed, a gate that grepped its own comment and
found the defect it was documenting, and a locked-choice test that looped over
1,104 questions, found none with a locked choice, and asserted nothing.

The fix is the same each time: build the case the check exists for, watch it
refuse, then leave it in place. A guard that has never been seen refusing is not
a guard, and an empty loop over real data reads as coverage.
