# A pinned bar is not on the page, so scrolling cannot reach it

Found 2026-12-25, in a capture walk whose Settings frames turned out to be
photographs of the home screen.

## The shape

`uiautomator dump` describes the app's window, and that window ends at the top
edge of the navigation bar - about 48 dp above the bottom of the screen. An app
in immersive mode paints underneath that edge, so a bottom tab bar is drawn on
the display and absent from the dump.

A walk that finds its targets in the dump therefore cannot see the tab bar. It
reports nothing, taps nothing, and the next screenshot is the screen it never
left:

```
tap_text "Settings"     ->  MISS Settings
shot en_07_settings     ->  a picture of home
```

Two frames in that set were byte-identical to the home frames they were named
after - 0 differing pixels of 2,592,000 - and every check that asked "are the
pixels real" said yes.

## Why the usual fix does not work

The remedy for a target outside the dump is to scroll it into view and read
again. That works for anything on a page. A tab bar is not on a page: it is
pinned to the bottom of the window, and no amount of scrolling moves it into the
region the dump describes.

## What works

Locate a pinned bar by measurement, not by search:

```bash
DENS=$(adb shell wm density | grep -oE '[0-9]+' | tail -1)   # dp -> px, read, never assumed
TAB_Y=$(( H - (40 * DENS / 160) ))                            # bar centre ~40 dp up
adb shell input tap $(( W * 5 / 6 )) "$TAB_Y"                 # right-hand tab
```

`H` and `W` come from `wm size`, so the coordinate follows the device the pass is
running on. The number 40 is dp from the bottom edge, not a fraction of the
screen: a fraction is the same class of error as a hardcoded pixel size.

## The rule the incident leaves behind

A walk must fail on a miss. The frame that prompted this existed because
`tap_text` printed `MISS` and carried on; the same walk now exits non-zero, and
every frame must differ from the one before it, so a tap that lands nowhere
cannot become a picture.

The general form, which is the part to carry to the next app: **an element that
cannot be scrolled to has to be located by measurement, and a miss has to be an
error.** A check that only asks whether the pixels are real will pass a
photograph of the wrong screen.
