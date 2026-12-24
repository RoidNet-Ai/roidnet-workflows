# The dump cannot see a line clipped under the app bar

Written 2026-12-24, from the budgetplanner tablet lane. Read this before
trusting a ui dump for anything that sits at the edge of a viewport.

## The shape

Flutter clips a widget's semantics bounds to its viewport. A line of text that
is half hidden under the app bar is reported as a node that starts exactly at
the bar's bottom edge: a node of normal height, in the right order, with the
right label. Nothing in the dump says the top half of those glyphs is missing.

So a check that reads the dump and asks "does any node cross the bar" answers
no, and answers it confidently, on a frame where a line is cut through the
middle of its letters.

## The incident

budgetplanner, 2026-12-23. The capture harness scrolled the page before the
shot, and the app bar draws over the page. Six of 32 frames shipped with a line
cut mid-glyph - seven-inch budget, invoices and bills, both languages - on a run
that was green, because the dump was clean and the dump was the witness.

## What to use instead

The pixels. `checks/check_bar_slice.py` measures the bar's bottom row from the
frame itself (the status bar's black space plus the app bar's 56dp: row 203 on
a 1920 capture, 238 on 2560), then asks whether there is dark ink in the first
rows under it. A page at its natural top has a few dozen rows of clear space
there; a scrolled page has glyphs.

The dump is still useful for one thing: a node with `scrollable="true"` whose
top edge sits below the top of the screen says where the bar ends. It cannot say
whether a line is cut, because it has already clipped the evidence.
