#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Make an app's store header image, in every locale its listing carries.

A header is the first marketing line a store shows: the app's name, one line of
copy, the app's own colours and icon. It is a designed image rather than a crop,
so it has its own rules, and both of them came from doing it by hand three times:

  * the pill carries the app's store title shortened to the part that identifies
    it, never an invented label. The listing title sits directly above the header
    on the store page, so repeating it in full is redundant as well as too long;
  * the headline is the app's own reviewed copy, and once the description is more
    than one sentence it is the description's first clause. Never a line written
    for the image: inventing a punchier headline in seven languages is where a
    mistranslation comes from.

The copy comes from the repo's own `fastlane/metadata/<locale>/title.txt` and
`short_description.txt` where they exist, or from a JSON map for an app whose copy
lives in the dashboard. Either way it is the listing's wording, not this file's.

Banned tokens are refused before anything is drawn: no price, no "free", no
discount, no ranking claim. The same rule the frames are held to, for the same
reason - a header sits exactly where a store shows a marketing line.

Usage:
  make_header.py --repo ~/app --bg 1E3F63 --accent C62828 --locales en-US,ar-SA
  make_header.py --repo ~/app --copy copy.json --bg 063B2E --accent DCEDE3
  make_header.py --repo ~/app --copy copy.json --check     # gate only, no render

Sizes: 3840x1646, the size pelvicfloortrainer ships its header at.
"""
import argparse
import glob
import json
import os
import sys

W, H = 3840, 1646

try:
    import cairo
    import gi
    gi.require_version("Pango", "1.0")
    gi.require_version("PangoCairo", "1.0")
    from gi.repository import Pango, PangoCairo
except Exception as exc:  # pragma: no cover - environment, not logic
    raise SystemExit("make_header needs pycairo and Pango: %s" % exc)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "store-sheet", "sheet"))
try:
    from gates import _CLAIM, _COMPOUND_FREE
except Exception:  # the gate is not importable: refuse rather than skip it
    _CLAIM = None


def rgb(hexstr):
    h = hexstr.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


# Strings the gate refuses and a person has read and allowed, keyed on the exact
# string rather than on the word. The moment "price" is allowed as a word, "the
# price is free" passes, and that is the sentence the rule exists to stop - so a
# new string is refused by default and an entry here is a sentence somebody read,
# not a word somebody permitted. Keep this list short and review it whenever the
# checklist changes.
_ALLOWED_STRINGS = {
    ("discountcalc", "Saving and final price for any percent, plus a table of cuts."):
        "a discount calculator computes a final price and a saving; the words name "
        "its output, not what the app costs",
    ("discountcalc", "التوفير والسعر النهائي لأي نسبة، مع جدول الخصومات."):
        "the Arabic line says the same: the saving and the final amount are what the "
        "app calculates",
}


def allowed(app, text):
    return (app, (text or "").strip()) in _ALLOWED_STRINGS


# The title is a name, not a claim. An app may be *called* "Discount Calculator",
# and the discount/saving tokens in the gate would refuse its own name - so the
# title is checked for what a name cannot excuse: a price, "free", a trial, a
# ranking. The headline is checked with the full gate.
import re as _re
_TITLE_BANNED = _re.compile(
    r'\$\s?\d|\d\s?\$|\bprice\b|\bfree\b|\btrial\b|\bpremium\b|\bsubscription\b'
    r'|#1|\bno\.?\s?1\b|\bbest\b|مجان\w*|\bücretsiz\b|\bgratis\b|kostenlos|\bgratuit\w*',
    _re.I)


def banned_title(text):
    hit = _TITLE_BANNED.search(_COMPOUND_FREE.sub(" ", text or ""))
    return hit.group(0) if hit else None


def banned(text):
    """The token this copy is refused for, or None."""
    if _CLAIM is None:
        raise SystemExit("make_header: the banned-token gate could not be imported, "
                         "so no header was drawn")
    hit = _CLAIM.search(_COMPOUND_FREE.sub(" ", text or ""))
    return hit.group(0) if hit else None


def layout(cr, text, family, size, width, right=False, spacing=0):
    lay = PangoCairo.create_layout(cr)
    lay.set_font_description(Pango.FontDescription("%s Bold %d" % (family, size)))
    lay.set_width(int(width * Pango.SCALE))
    lay.set_wrap(Pango.WrapMode.WORD_CHAR)
    lay.set_alignment(Pango.Alignment.RIGHT if right else Pango.Alignment.LEFT)
    lay.set_spacing(int(spacing * Pango.SCALE))
    lay.set_text(text, -1)
    return lay


def rounded(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -1.5708, 0)
    cr.arc(x + w - r, y + h - r, r, 0, 1.5708)
    cr.arc(x + r, y + h - r, r, 1.5708, 3.14159)
    cr.arc(x + r, y + r, r, 3.14159, 4.71239)
    cr.close_path()


def draw(brand, headline, family, rtl, icon_path, bg, accent, out, size=150):
    paper = (0xFA/255.0, 0xFA/255.0, 0xF7/255.0)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    cr = cairo.Context(surf)
    cr.set_source_rgb(*bg)
    cr.paint()
    cx = W * 0.82
    grad = cairo.RadialGradient(cx, H * 0.95, 100, cx, H * 0.95, 1500)
    grad.add_color_stop_rgba(0, accent[0], accent[1], accent[2], 0.20)
    grad.add_color_stop_rgba(1, accent[0], accent[1], accent[2], 0.0)
    cr.set_source(grad)
    cr.paint()

    icon = cairo.ImageSurface.create_from_png(icon_path)
    side = 900
    ix, iy = (300, (H - side) // 2) if rtl else (W - side - 300, (H - side) // 2)
    cr.save()
    cr.set_source_rgba(0, 0, 0, 0.35)
    rounded(cr, ix + 16, iy + 16, side, side, 200)
    cr.fill()
    cr.restore()
    cr.save()
    rounded(cr, ix, iy, side, side, 200)
    cr.clip()
    cr.translate(ix, iy)
    cr.scale(side / float(icon.get_width()), side / float(icon.get_height()))
    cr.set_source_surface(icon, 0, 0)
    cr.paint()
    cr.restore()

    margin, colw = 220, 2150
    x_text = W - margin - colw if rtl else margin
    lp = layout(cr, brand, family, 56, colw, rtl)
    pw, ph = lp.get_pixel_size()
    px = (W - margin - pw - 72) if rtl else margin
    cr.save()
    cr.set_source_rgba(1, 1, 1, 0.10)
    rounded(cr, px, 330, pw + 72, ph + 56, (ph + 56) / 2.0)
    cr.fill()
    cr.set_source_rgba(1, 1, 1, 0.55)
    cr.set_line_width(3)
    rounded(cr, px, 330, pw + 72, ph + 56, (ph + 56) / 2.0)
    cr.stroke()
    cr.restore()
    cr.save()
    cr.set_source_rgb(*paper)
    cr.move_to(px + 36, 330 + 28)
    PangoCairo.show_layout(cr, lp)
    cr.restore()

    lh = layout(cr, headline, family, size, colw, rtl, spacing=-2)
    hw, hh = lh.get_pixel_size()
    cr.save()
    cr.set_source_rgb(*paper)
    cr.move_to(x_text, 620)
    PangoCairo.show_layout(cr, lh)
    cr.restore()
    ry = 620 + hh + 60
    cr.rectangle((W - margin - 190) if rtl else margin, ry, 190, 12)
    cr.set_source_rgb(*accent)
    cr.fill()
    surf.write_to_png(out)
    return out


def copy_for(repo, locale, mapping):
    if mapping:
        entry = mapping.get(locale) or {}
        return entry.get("title"), entry.get("line")
    # Two layouts in the fleet: Apple's fastlane/metadata/<locale>/ and Play's
    # fastlane/metadata/android/<locale>/. Same file names, different parents.
    for base in (os.path.join(repo, "fastlane", "metadata", locale),
                 os.path.join(repo, "fastlane", "metadata", "android", locale)):
        title = os.path.join(base, "title.txt")
        short = os.path.join(base, "short_description.txt")
        if os.path.exists(title) and os.path.exists(short):
            return (open(title, encoding="utf-8").read().strip(),
                    open(short, encoding="utf-8").read().strip())
    return None, None


def find_icon(repo):
    for pat in ("ios/Runner/Assets.xcassets/AppIcon.appiconset/*1024*.png",
                "assets/icon/*.png", "store/icon/*.png"):
        hits = sorted(glob.glob(os.path.join(repo, pat)))
        if hits:
            return hits[0]
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--icon")
    ap.add_argument("--bg", required=True, help="RRGGBB ground")
    ap.add_argument("--accent", required=True, help="RRGGBB accent rule")
    ap.add_argument("--locales", default="", help="comma-separated; default: every locale with copy")
    ap.add_argument("--copy", help="JSON map locale -> {title, line} for repos with no metadata")
    ap.add_argument("--out", default="fastlane/screenshots")
    ap.add_argument("--size", type=int, default=150)
    ap.add_argument("--check", action="store_true", help="run the gate and stop")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    repo = os.path.abspath(a.repo)
    mapping = json.load(open(a.copy, encoding="utf-8")) if a.copy else None
    if a.locales:
        locales = [x.strip() for x in a.locales.split(",") if x.strip()]
    elif mapping:
        locales = sorted(mapping)
    else:
        locales = sorted(os.path.basename(p) for p in
                         glob.glob(os.path.join(repo, "fastlane", "metadata", "*"))
                         if os.path.isdir(p) and not os.path.basename(p).startswith(("android", "ios")))
    if not locales:
        raise SystemExit("make_header: no locales - pass --locales or --copy")

    icon = a.icon or find_icon(repo)
    if not icon and not a.check:
        raise SystemExit("make_header: no icon found; pass --icon")

    app_name = os.path.basename(repo.rstrip(os.sep))
    bad = []
    for loc in locales:
        title, line = copy_for(repo, loc, mapping)
        if not title or not line:
            bad.append("%s: no copy (title=%r line=%r)" % (loc, title, line))
            continue
        hit = banned_title(title) or (None if allowed(app_name, line) else banned(line))
        if hit:
            bad.append('%s: "%s" in "%s"' % (loc, hit, (title + " | " + line)[:90]))
    if bad:
        for b in bad:
            print("REFUSED " + b)
        return 1
    print("copy passes the banned-token gate in %d locale(s)" % len(locales))
    if a.check:
        return 0

    made = []
    for loc in locales:
        title, line = copy_for(repo, loc, mapping)
        rtl = loc.split("-")[0] in ("ar", "he", "fa", "ur")
        family = "Almarai" if rtl else "Inter"
        out = os.path.join(repo, a.out, loc, "header.png")
        if a.dry_run:
            made.append(out)
            continue
        os.makedirs(os.path.dirname(out), exist_ok=True)
        draw(title, line, family, rtl, icon, rgb(a.bg), rgb(a.accent), out, a.size)
        made.append(out)
    for m in made:
        print(("would write " if a.dry_run else "wrote ") + m)
    return 0


if __name__ == "__main__":
    sys.exit(main())
