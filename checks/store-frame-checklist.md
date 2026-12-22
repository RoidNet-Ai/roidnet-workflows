# The store-frame checklist

Given by the user through main on 22 December 2026, after two delivered sets were
rejected. Every frame of a set is checked against this at full size before the set
is posted - every frame, not a sample, and not by file size or hash. A frame that
fails is fixed or named before posting. A set that arrives clean the first time is
worth more than three that come back rejected.

1. **No commercial wording.** No price, "free", discount, sale or paywall wording
   anywhere, including inside the photographed screen.
2. **Latin digits only.** Never Arabic-Indic digits.
3. **Nothing cropped or covered.** No title, row, card or chip cut by a frame edge,
   the bottom bar or the bezel.
4. **No duplicated word, no box or tofu glyph** where a character failed to render.
5. **No phone number and no RoidNet name** in any image.
6. **Every figure matches the real app.** If the app would compute 350/400, the
   frame says 350/400.
7. **iPad frames fill width and height** with a real tablet layout: no narrow
   column, no stretched phone layout, no large empty area at the bottom.
8. **Exact counts and sizes** for the platform and the language.
9. **Real screens from the current build**, and the screen's own language matches
   the set's language.
10. **Each title matches the screen it sits above**, and no screen is used twice in
    one set.
11. **No visible text cursor**, no empty form field in a frame that shows a form.
12. **No direction-garbled text.** No ".cents", no reversed fragments, no link
    truncated with an ellipsis.
13. **Header and search:** both phones fully inside the image, nothing cut at the
    edge.

## Export sizes

Read from the stores' own pages. A frame that is not one of these sizes is not a
store asset, however good it looks.

**Google Play, phones**
- 9:16 or 16:9 only. 2 to 8 screenshots.
- Each side 320 to 3840 px, file under 8 MB.

**Google Play, tablet and Chromebook**
- At least 4 screenshots. 1080 to 7680 px per side. 9:16 or 16:9.

**Google Play, shared assets**
- Feature graphic 1024x500.
- Icon 512x512 PNG.

**Apple, iPhone**
- 1320x2868 portrait. 1260x2736 and 1290x2796 are also accepted.
- No alpha channel.

**Apple, iPad 13-inch**
- 2064x2752 portrait.

**The rule when a canvas does not fit:** recompose the canvas at the size the
store wants and extend the background sideways. Never stretch the frame and never
crop the app to make it fit. A capture that is 9:20 (1080x2400, for example) is
not a Play asset as it stands: rebuild the canvas at 1350x2400 with the
background extended, and render Apple at 1320x2868 from the same capture.

Check it per file, not per repo: one canvas size in the harness does not prove
every PNG in the set is that size, and a hand-placed frame can differ.

## How this sits next to the other checks

- `store-art-findings-2026-12-21.md` section 10 is the crop standard: nothing may be
  cut, and a tight frame is reported rather than failed.
- Section 11 is the clock and the branch: a frame that reads the wall clock is only
  correct on the day it was shot, and `captures_commit` must be the head the
  captures reproduce at.
- This list is what a person sees. The other two are what a program can prove. A
  set needs both, and passing the program does not excuse failing the eye.
