"""Shared store-art kit for the RoidNet health apps.

Two jobs:
  1. draw a credible in-app screen at 1080x2290 (the "raw" capture),
  2. compose the approved store template around it:
     brand gradient, two soft glows, an uppercase keyword pill, an ExtraBold
     headline with one accent word, a bold subline with air under it, and the
     app's own screen bleeding off the bottom edge. No numbering, no ribbons.

Arabic is shaped by libraqm (PIL feature "raqm") with direction='rtl'.
"""
from __future__ import annotations

import os
import zlib
from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

assert features.check("raqm"), "libraqm required for correct Arabic shaping"

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(os.path.dirname(HERE), "assets", "fonts")

# Three knobs the apps differ on. The renderer sets them from the app's config
# before composing, so an app keeps the type and spacing it shipped with instead
# of being quietly restyled by a refactor.
FONT_LAYOUT = "flat"   # "flat": assets/fonts/NotoSans-Bold.ttf, "nested": noto/...
SUB_GAP_U = 74         # air between the headline and the subline, in 1/1320 units
PHONE_MODE = "fixed"   # "fixed": a share of the canvas width; "fit": fills the space
DISPLAY = "noto"       # "noto": the body face everywhere; "fraunces": the app's display face
HEADER = {}            # header art knobs: phone, layout, margin, overlap, y1, y2
LEAD = {"en": 1.16, "ar": 1.33}   # headline line leading, per language


def _weight_value(weight: str) -> int:
    return {"regular": 400, "bold": 700, "black": 900}.get(weight, 700)


def apply_weight(f: ImageFont.FreeTypeFont, weight: str) -> ImageFont.FreeTypeFont:
    """Set the weight axis on a variable face.

    A vendored file named Nunito-Bold.ttf can be a variable font whose default
    instance is ExtraLight, so loading it by path gives a hairline headline
    while the app, which declares weight 700 in pubspec, looks correct. Any face
    that has axes gets them set here; a static face is returned untouched.
    """
    want = _weight_value(weight)
    try:
        axes = f.get_variation_axes()
    except Exception:
        return f
    if not axes:
        return f
    values = []
    for axis in axes:
        name = axis["name"]
        if isinstance(name, bytes):
            name = name.decode("utf-8", "ignore")
        if name == "Weight":
            values.append(want)
        elif name == "Optical Size":
            values.append(max(9, min(144, f.size)))
        elif name == "Softness":
            values.append(40)
        else:
            values.append(axis.get("default", 0))
    try:
        f.set_variation_by_axes(values)
    except Exception:
        pass
    return f


def font(lang: str, size: int, weight: str = "bold") -> ImageFont.FreeTypeFont:
    """Almarai for Arabic, Noto Sans for English, at the weight asked for.

    An app whose screens carry a display face keeps it in the store art, so the
    sheet and the app share one identity. Body copy stays in Noto Sans.
    """
    if lang == "ar":
        name = {"regular": "Almarai-Regular.ttf",
                "bold": "Almarai-Bold.ttf",
                "black": "Almarai-ExtraBold.ttf"}[weight]
        folder = "almarai" if FONT_LAYOUT == "nested" else ""
        return apply_weight(ImageFont.truetype(os.path.join(FONTS, folder, name), size), weight)
    if DISPLAY == "fraunces" and weight in ("bold", "black"):
        try:
            return apply_weight(
                ImageFont.truetype(os.path.join(FONTS, "fraunces", "Fraunces.ttf"), size),
                weight)
        except Exception:
            pass
    name = {"regular": "NotoSans-Regular.ttf",
            "bold": "NotoSans-Bold.ttf",
            "black": "NotoSans-Bold.ttf"}[weight]
    folder = "noto" if FONT_LAYOUT == "nested" else ""
    return apply_weight(ImageFont.truetype(os.path.join(FONTS, folder, name), size), weight)


def _kw(lang: str) -> dict:
    return {"direction": "rtl", "language": "ar"} if lang == "ar" else {}


def tw(draw: ImageDraw.ImageDraw, s: str, f, lang: str) -> int:
    box = draw.textbbox((0, 0), s, font=f, **_kw(lang))
    return box[2] - box[0]


def wrap(draw, s: str, f, lang: str, max_w: int) -> list[str]:
    words = s.split()
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if tw(draw, trial, f, lang) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def vertical(w: int, h: int, top, bottom) -> Image.Image:
    """Linear gradient, top to bottom."""
    col = Image.new("RGB", (1, h))
    px = col.load()
    for y in range(h):
        t = y / max(h - 1, 1)
        px[0, y] = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
    return col.resize((w, h))


def radial_glow(size: int, color, alpha: int) -> Image.Image:
    """A soft round glow, alpha falling off to nothing at the rim."""
    g = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(g)
    steps = 48
    for i in range(steps, 0, -1):
        r = size / 2 * i / steps
        a = int(alpha * (1 - i / steps) ** 1.7)
        d.ellipse([size / 2 - r, size / 2 - r, size / 2 + r, size / 2 + r], fill=a)
    layer = Image.new("RGBA", (size, size), color + (0,))
    layer.putalpha(g)
    return layer


def decorate(img: Image.Image, accent, seed: int = 0) -> Image.Image:
    """Two soft glows in opposite corners, plus a hairline accent ring."""
    w, h = img.size
    base = img.convert("RGBA")
    g1 = radial_glow(int(w * 1.1), (255, 255, 255), 46)
    g2 = radial_glow(int(w * 0.95), (0, 0, 0), 60)
    base.alpha_composite(g1, (int(w * 0.55), int(-h * 0.10)))
    base.alpha_composite(g2, (int(-w * 0.45), int(h * 0.62)))
    return base


def rounded(img: Image.Image, radius: int) -> Image.Image:
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, img.size[0] - 1, img.size[1] - 1], radius=radius, fill=255)
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out


def phone(screen: Image.Image, width: int, bezel_ratio: float = 0.016) -> Image.Image:
    """A screenshot inside a clean dark bezel with rounded corners."""
    bez = max(8, int(width * bezel_ratio))
    inner_w = width - 2 * bez
    inner_h = int(inner_w * screen.height / screen.width)
    shot = screen.convert("RGB").resize((inner_w, inner_h), Image.LANCZOS)
    h = inner_h + 2 * bez
    frame = Image.new("RGBA", (width, h), (14, 14, 18, 255))
    r = int(width * 0.055)
    frame.paste(rounded(shot, r), (bez, bez), rounded(shot, r))
    frame = rounded(frame, int(width * 0.075))
    d = ImageDraw.Draw(frame)
    d.rounded_rectangle([1, 1, width - 2, h - 2], radius=int(width * 0.075),
                        outline=(255, 255, 255, 46), width=2)
    return frame


def paste_shadow(base: Image.Image, img: Image.Image, x: int, y: int,
                 blur: int = 40, alpha: int = 150, dy: int = 24) -> None:
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sh.paste((0, 0, 0, alpha), (0, 0), img.split()[3])
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    base.paste(sh, (x, y + dy), sh)
    base.paste(img, (x, y), img)


# --------------------------------------------------------------- the template
def compose(screen: Image.Image, W: int, H: int, palette, pill: str,
            lines: list[list[tuple[str, bool]]], sub: str, lang: str,
            bleed: float = 0.80) -> Image.Image:
    """One store frame: pill, headline with accent words, subline, screen.

    `lines` is a list of lines, each a list of (text, is_accent) runs.
    The screen is pasted so its bottom edge runs off the canvas.
    """
    top, bottom, pill_col, accent, text_col = palette
    u = W / 1320.0
    # A stable seed. Python's hash() of a str changes with PYTHONHASHSEED, so a
    # frame's decoration would differ from process to process and a re-render of
    # unchanged copy would not reproduce its own pixels. crc32 is the same
    # number in every process and on every machine.
    img = decorate(vertical(W, H, top, bottom), accent,
                   zlib.crc32(pill.encode('utf-8')) % 7)
    d = ImageDraw.Draw(img)

    # keyword pill, uppercase, centred at the top
    # The keyword pill is the family mark: ExtraBold, roughly 44 at 1080 wide,
    # with air under it before the headline.
    pf = font(lang, int(54 * u), "black")
    label = pill.upper() if lang == "en" else pill
    pw = tw(d, label, pf, lang) + int(76 * u)
    ph = int(88 * u)
    px, py = (W - pw) / 2, 96 * u
    d.rounded_rectangle([px, py, px + pw, py + ph], radius=ph / 2,
                        fill=pill_col + (255,))
    # the pill carries its label in the app's own surface, not a typed ink
    d.text((px + pw / 2, py + ph / 2), label, font=pf,
           fill=top + (255,), anchor="mm", **_kw(lang))

    # headline: ExtraBold, one accent word per frame
    size = int(112 * u)
    while size > int(56 * u):
        hf = font(lang, size, "black")
        widest = max(
            sum(tw(d, t, hf, lang) for t, _ in line) +
            int(22 * u) * max(0, len(line) - 1) for line in lines)
        if widest <= W * 0.88:
            break
        size -= int(4 * u)
    hf = font(lang, size, "black")
    y = py + ph + int(46 * u)
    # Arabic stacks diacritics above the letter body, so the same leading that
    # suits Latin lets a tanwin from one line collide with the tall letters of
    # the next. Give the Arabic headline extra air between its lines.
    lead = LEAD.get(lang, 1.16)
    for line in lines:
        total = sum(tw(d, t, hf, lang) for t, _ in line) + \
            int(22 * u) * max(0, len(line) - 1)
        x = (W - total) / 2
        for text, is_accent in line:
            col = accent if is_accent else text_col
            # a hair of stroke gives the ExtraBold look on the Latin face
            d.text((x, y), text, font=hf, fill=col + (255,),
                   stroke_width=1 if lang == "en" else 0,
                   stroke_fill=col + (255,), **_kw(lang))
            x += tw(d, text, hf, lang) + int(22 * u)
        y += int(size * lead)

    # subline, bold, with air under the headline
    y += int(SUB_GAP_U * u)
    sf = font(lang, int(40 * u), "bold")
    for line in wrap(d, sub, sf, lang, int(W * 0.86)):
        d.text((W / 2, y), line, font=sf, fill=text_col + (235,),
               anchor="ma", **_kw(lang))
        y += int(54 * u)

    # The app's own screen, bleeding off the bottom edge.
    #
    # The shipped sets hold the phone at a fixed share of the canvas width and
    # start it below a fixed band of ground, whatever the copy above it says, so
    # every frame in a set lines up with the next when a shopper swipes. The
    # screen runs past the bottom edge.
    if PHONE_MODE == "fit":
        # the adaptive sizing one app shipped with: the phone is sized from the
        # space left so it always reaches the bottom edge
        y += int(46 * u)
        needed_h = int(H * 1.03) - int(y)
        aspect = screen.height / screen.width
        pw_phone = int(needed_h / (aspect + 0.034))
        ph_phone = phone(screen, pw_phone)
        max_w = int(W * 0.94)
        if ph_phone.width > max_w:
            scale = max_w / ph_phone.width
            ph_phone = ph_phone.resize((max_w, int(ph_phone.height * scale)),
                                       Image.LANCZOS)
        if ph_phone.height < needed_h:
            scale = needed_h / ph_phone.height
            new_w = int(ph_phone.width * scale)
            if new_w <= max_w:
                ph_phone = ph_phone.resize((new_w, needed_h), Image.LANCZOS)
    else:
        ph_phone = phone(screen, int(W * 0.664))
        y = min(max(y + int(60 * u), int(H * 0.29)), H - int(ph_phone.height * 0.94))
    paste_shadow(img, ph_phone, int((W - ph_phone.width) / 2), int(y),
                 blur=int(40 * u), dy=int(26 * u))
    return img.convert("RGB")


def zoom_img(screen: Image.Image, W: int, H: int, palette, lang: str,
             line: str, boxes: list[tuple[int, int, int, int]],
             box_ref_width: int = 2160, min_gap: int = 24) -> Image.Image:
    """One frame that zooms parts of a single screen until they fill it.

    Each box is the tight bounds of one part in the capture's own pixels,
    measured against `box_ref_width` (raw 13 is captured at 6x, the rest at 3x).
    Every part gets an equal share of the frame's height and the same scale, so
    their true relative sizes hold, and each crop is widened to that share's
    aspect around the part's centre rather than leaving ground at the sides.
    One short line sits above the stack.
    """
    top, bottom, pill_col, accent, text_col = palette
    u = W / 1320.0
    img = decorate(vertical(W, H, top, bottom), accent, 2)
    d = ImageDraw.Draw(img)

    size = int(70 * u)
    f = font(lang, size, "black")
    while size > int(44 * u) and tw(d, line, f, lang) > W * 0.86:
        size -= int(2 * u)
        f = font(lang, size, "black")
    y = int(104 * u)
    for row in wrap(d, line, f, lang, int(W * 0.86)):
        d.text((W / 2, y), row, font=f, fill=text_col + (255,),
               anchor="ma", **_kw(lang))
        y += int(size * (1.16 if lang == "en" else 1.36))
    y += int(52 * u)

    k = screen.width / float(box_ref_width)
    gap_min = int(min_gap * u)
    n = len(boxes)
    cores = [tuple(v * k for v in box) for box in boxes]
    spans = [c[3] - c[1] for c in cores]
    # One scale for every part, so their true relative sizes hold. It is capped
    # by the widest part (which must fit the frame's width) and by the height
    # the parts need together; whatever height is left becomes the divider.
    scale = min(W / max(c[2] - c[0] for c in cores),
                (H - y - gap_min * (n - 1)) / sum(spans))
    wc = W / scale
    heights = [int(sp * scale) for sp in spans]
    gap = gap_min + int(max(0, (H - y - sum(heights) - gap_min * (n - 1))
                            / max(1, n - 1)))
    oy = y
    for (x0, y0, x1, y1), h in zip(cores, heights):
        cx = min(max((x0 + x1) / 2, wc / 2), screen.width - wc / 2)
        top = min(max(y0, 0.0), screen.height - h / scale)
        crop = screen.crop((int(cx - wc / 2), int(top),
                            int(cx + wc / 2), int(top + h / scale)))
        img.paste(crop.resize((W, h), Image.LANCZOS), (0, oy))
        oy += h + gap
    return img.convert("RGB")


def header_img(W: int, H: int, palette, lang: str, title_lines: list[str],
               sub: str, chips: list[str], screens: list[Image.Image],
               phone_px: int = 700, layout: str = "fixed", margin: int = 110,
               overlap: int = -90, y1: int = 130, y2: int = 200) -> Image.Image:
    top, bottom, pill_col, accent, text_col = palette
    img = decorate(vertical(W, H, top, bottom), accent, 0)
    d = ImageDraw.Draw(img)
    rtl = lang == "ar"
    tx = W - 250 if rtl else 250
    anchor = "rm" if rtl else "lm"
    size = 250
    while size > 90:
        f = font(lang, size, "black")
        if max(tw(d, t, f, lang) for t in title_lines) <= 1800:
            break
        size -= 6
    f = font(lang, size, "black")
    y = 300
    for line in title_lines:
        d.text((tx, y), line, font=f, fill=text_col + (255,), anchor=anchor,
               **_kw(lang))
        y += int(size * 1.18)
    sf = font(lang, 70, "regular")
    d.text((tx, y + 80), sub, font=sf, fill=text_col + (230,), anchor=anchor,
           **_kw(lang))
    # chips
    cy = y + 200
    cf = font(lang, 46, "bold")
    cx = tx
    for chip in (chips if not rtl else chips):
        cwid = tw(d, chip, cf, lang) + 56
        x0 = cx - cwid if rtl else cx
        d.rounded_rectangle([x0, cy, x0 + cwid, cy + 86], radius=43,
                            fill=(255, 255, 255, 240))
        # The chip label is the page's text colour, not its background: on an
        # app whose surface is near-white the old fill drew white on white and
        # the chips were unreadable.
        d.text((x0 + cwid / 2, cy + 43), chip, font=cf, fill=text_col + (255,),
               anchor="mm", **_kw(lang))
        cx = cx - cwid - 22 if rtl else cx + cwid + 22
    # two phones on the other side
    p1 = phone(screens[1], phone_px).rotate(3, expand=True, resample=Image.BICUBIC)
    p2 = phone(screens[2], phone_px).rotate(-3, expand=True, resample=Image.BICUBIC)
    if layout == "margins":
        # both phones sit fully inside the canvas: a phone cut by the edge clips
        # the words on it, which reads as broken rather than as a crop
        if rtl:
            paste_shadow(img, p2, margin, y2, blur=34, dy=18)
            paste_shadow(img, p1, margin + p2.width - overlap, y1, blur=34, dy=18)
        else:
            x2 = W - margin - p2.width
            paste_shadow(img, p2, x2, y2, blur=34, dy=18)
            paste_shadow(img, p1, x2 - p1.width + overlap, y1, blur=34, dy=18)
    elif rtl:
        paste_shadow(img, p2, 170, 200, blur=34, dy=18)
        paste_shadow(img, p1, 750, 130, blur=34, dy=18)
    else:
        paste_shadow(img, p2, W - 880, 200, blur=34, dy=18)
        paste_shadow(img, p1, W - 1460, 130, blur=34, dy=18)
    return img.convert("RGB")


def search_img(W: int, H: int, palette, lang: str, title: str, sub: str,
               brand: str, screens: list[Image.Image]) -> Image.Image:
    """The 3:2 search-results creative, at any size in the slot.

    Apple's search-results placement is 3:2 from 1920x1280 up to 3840x2560, so
    the canvas can move. Every number below was written for 3840x2560; they are
    now expressed in that canvas's units and scaled by `u`, which is 1.0 at the
    size this app ships, so that output is unchanged to the pixel. A layout that
    only worked at one size would be wrong by construction rather than unlucky:
    the type would keep its pixel offsets on a canvas half the height.
    """
    top, bottom, pill_col, accent, text_col = palette
    img = decorate(vertical(W, H, top, bottom), accent, 1)
    d = ImageDraw.Draw(img)
    u = W / 3840.0

    def s(v: float) -> int:
        return int(round(v * u))

    bf = font(lang, s(62), "black")
    d.text((W / 2, s(165)), brand, font=bf, fill=accent + (255,), anchor="mm",
           **_kw(lang))
    size = s(210)
    while size > s(100):
        f = font(lang, size, "black")
        if tw(d, title, f, lang) <= W * 0.9:
            break
        size -= max(1, s(6))
    f = font(lang, size, "black")
    d.text((W / 2, s(400)), title, font=f, fill=text_col + (255,), anchor="mm",
           **_kw(lang))
    sf = font(lang, s(74), "regular")
    d.text((W / 2, s(585)), sub, font=sf, fill=text_col + (230,), anchor="mm",
           **_kw(lang))
    pw = s(1020)
    gap = s(90)
    total = pw * 3 + gap * 2
    x = (W - total) // 2
    for i, shot in enumerate(screens[:3]):
        ph = phone(shot, pw)
        y = s(760) if i == 1 else s(850)
        paste_shadow(img, ph, x, y, blur=s(42), dy=s(24))
        x += pw + gap
    return img.convert("RGB")


def feature_img(W: int, H: int, palette, lang: str, title_lines: list[str],
                sub: str, screen: Image.Image) -> Image.Image:
    top, bottom, pill_col, accent, text_col = palette
    img = decorate(vertical(W, H, top, bottom), accent, 2)
    d = ImageDraw.Draw(img)
    rtl = lang == "ar"
    tx = W - 54 if rtl else 54
    anchor = "rm" if rtl else "lm"
    size = 76
    while size > 40:
        f = font(lang, size, "black")
        if max(tw(d, t, f, lang) for t in title_lines) <= 600:
            break
        size -= 4
    f = font(lang, size, "black")
    y = 130
    for line in title_lines:
        d.text((tx, y), line, font=f, fill=text_col + (255,), anchor=anchor,
               **_kw(lang))
        y += int(size * 1.2)
    sf = font(lang, 34, "regular")
    for line in wrap(d, sub, sf, lang, 600):
        d.text((tx, y + 30), line, font=sf, fill=accent + (255,), anchor=anchor,
               **_kw(lang))
        y += 44
    ph = phone(screen, 262).rotate(-4 if rtl else 4, expand=True,
                                 resample=Image.BICUBIC)
    paste_shadow(img, ph, 44 if rtl else W - 330, 34, blur=16, dy=10)
    return img.convert("RGB")


def trim_bottom(img: Image.Image, pad: int = 40) -> Image.Image:
    """Drop the empty ground below the last drawn element.

    Store frames paste the screen so it runs off the canvas, so a screen whose
    content stops halfway leaves a dead band at the bottom of the frame. The
    trim keeps the last element at the cut edge instead.
    """
    px = img.convert("RGB").load()
    w, h = img.size
    bg = px[4, h - 4]
    last = h - 1
    while last > 0:
        same = True
        for x in range(0, w, 13):
            if px[x, last] != bg:
                same = False
                break
        if not same:
            break
        last -= 1
    return img.crop((0, 0, w, min(h, last + pad)))


def icon_img(size: int, palette, glyph_drawer) -> Image.Image:
    """App icon: rounded-square brand gradient with a drawn glyph.

    The glyph is the app's own, passed in with the ground it draws on, so the
    icon is not a shared shape wearing a shared palette.
    """
    top, bottom, _pill, accent, _ = palette
    base = vertical(size, size, top, bottom).convert("RGBA")
    glow = radial_glow(int(size * 1.2), (255, 255, 255), 40)
    base.alpha_composite(glow, (int(-size * 0.1), int(-size * 0.2)))
    d = ImageDraw.Draw(base)
    glyph_drawer(d, size, accent, top)
    return rounded(base, int(size * 0.225))
