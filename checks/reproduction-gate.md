# The reproduction gate: what is built, what is not, and the precondition

The static half is `checks/frame_reproduction.py`: it compares the composer's own
frame list against the tree, per set and per language, and names the frames that
exist in one and not the other. It needs no captures and takes seconds.

The byte half is **not built**. This file records what it needs, so the next
person does not rediscover it.

## The question each half asks

- **Static:** were these frames drawn by the composer this repo runs, in the set
  it declares? It catches a repo shipping ten Apple frames while its config
  declares four — same canvas, different set, and a caption is not a dimension.
- **Byte:** re-render the set from the committed captures and compare frame by
  frame. It catches a set that no longer follows from its own source.

They are not the same question. A repo can pass one and fail the other, and the
static half is the cheap 80%.

## The precondition, measured rather than assumed

Byte equality is only a fair test if the composer is reproducible. Measured on
weddingledger, in CI, at a fixed head: **48 of 48 captures byte-identical across
two independent runs**, and the Apple set rendered with and without
`--run-all-compositor-stages-before-draw` is **byte-identical, 0 of 56 frames
moved** on the runner.

Measured before the compositor flag and the canvas-scaled budget went in, so
re-measure rather than reuse that number if either changes: a set whose largest
canvas is above four megapixels now has three times the shot budget, and a
measurement taken at a fixed budget does not describe that renderer.

Two things follow that are easy to get wrong:

- **A local render is not comparable to a CI render.** On the same repo the local
  Apple set differed from the committed CI set on all 20 frames, while each was
  internally consistent. A byte gate must run in the environment that produced
  the frames, and a pin on the browser build is a requirement, not an option.
- **The shot budget has to scale with the canvas.** Waiting for every compositor
  stage costs time in proportion to pixels: a 3840x2560 graphic timed out at
  180 s after the flag went in, having rendered fine before it. 180 s below four
  megapixels and 420 s above is the shape the fleet settled on, with the reason
  beside the number. A fixed timeout is the same defect as a fixed tolerance -
  it is right for the canvas it was written against and silent about the rest.
- **The set has to be reproducible between days.** A repo whose seed dates are
  built from "today" produced 40 different frames out of 62 across two days for
  that reason alone. Musa's ruling on movingday #40 is the fleet's answer: a
  **fixed base date**, with a guard that fails the capture loudly when the base
  date goes stale. A set that cannot be re-shot cannot be compared, and a set
  that goes stale silently is the defect the whole gate exists for.

## What the byte half must report

- The frame that differs, not the set, and the share of pixels that moved — a 2px
  font shift and a frame drawn by a foreign composer look identical in a one-word
  failure and are different events.
- "Not measurable" as its own exit state, naming the composer and the captures
  directory it looked for. Three of twelve repos have no frame list at all, and
  a check that cannot run must never look like a check that passed. The fleet has
  produced that defect three times in one night: a price gate answering
  `UNCHECKED`, a frame rule wired for one path and inert on the others, and a
  flag set and then cleared before it could act.
