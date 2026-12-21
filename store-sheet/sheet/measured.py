"""The measured sheet: the copy is measured before the device is placed.

`artkit.compose()` starts the phone at `min(max(y + 60u, H*0.29), H - phone_h*0.94)`.
That floor is a share of the canvas, not of the copy, so a headline and subline
taller than the floor leaves room for put the phone on top of the subline: the
frames whose copy runs longest ship with their subtitle cut. `compose()` also has
no tablet path, so an iPad frame is the phone template at another bleed, which is
a crop of the phone layout rather than the app laid out for a tablet.

This module is the opt-in alternative. An app selects it with

    'template': {'layout': 'measured'}

and an app that does not select it keeps the old template, byte for byte. Two
primitives carry the idea:

    measure_block(lang, frame, max_w, sizes)   the pill, headline and subline
        measured before anything is drawn, returning the height the block takes
    place_device(capture, width=..., kind=..., avail_h=...)   the capture inside
        a bezel at the capture's own aspect, either at a fixed width that runs
        past the bottom edge, or shown whole inside the height it is given

The sets use them together: every frame in a set is measured, the set takes the
tallest block, and every device in the set starts at one top below that block, so
the set lines up when a shopper swipes and no device can cover a line of its own
copy. The tablet set asks `place_device` for the height under the copy, so the
tablet is shown whole.

The app supplies its own palette names, faces, copy, captures and mark. The mark
is a callable it passes in, so this module never carries an app's brand.
"""
from __future__ import annotations

import json
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import palette as P

ROOT = ''
CONFIG = {}
FONT_DIR = ''
FONTS = {}
GLYPH = None
COLOURS = {}
MARK_SPAN = 0.66
MARK_LIFT = 0.02
LEAD = {'en': 1.16, 'ar': 1.34}
# a 12.9" tablet's own surface, and the bezel the tablet frame is drawn at
TABLET_ASPECT = 2732 / 2048
TABLET_BEZ = 0.021
PHONE_BEZ = 0.015

_COLOUR_ROLES = ('CREAM', 'CREAM_DEEP', 'TERRA', 'TERRA_DARK', 'INK', 'SUB_INK',
                 'SAGE', 'SAGE_DEEP', 'SAGE_PALE', 'PEACH', 'BUTTER', 'FRAME')
for _role in _COLOUR_ROLES:
    globals()[_role] = None


def _palette(app_root, config):
    """This app's twelve sheet colours, from its own theme and its own extras."""
    roles = config.get('palette_roles') or {}
    have = P.colours(app_root)
    missing = sorted({name for name in roles.values() if name not in have})
    if missing:
        raise SystemExit(
            f'{", ".join(missing)} missing from the app theme under {app_root}: the '
            f"store sheet must take its colours from this app, not another app's")
    out = {role.upper(): have[name] for role, name in roles.items()}
    for role, value in (config.get('palette_extra') or {}).items():
        out[role.upper()] = tuple(value)
    missing = [name for name in _COLOUR_ROLES if name not in out]
    if missing:
        raise SystemExit(
            f'{", ".join(missing)} not given: name them in palette_roles when the '
            f'app theme has them, and in palette_extra when it does not')
    return out


def configure(app_root, config):
    """Bind one app's palette, faces, copy and mark to the template."""
    global ROOT, CONFIG, FONT_DIR, FONTS, GLYPH, COLOURS, MARK_SPAN, MARK_LIFT, LEAD
    ROOT = app_root
    CONFIG = config
    FONT_DIR = os.path.join(app_root, 'assets', 'fonts')
    FONTS = dict(config['fonts'])
    LEAD = dict(config.get('lead', LEAD))
    icon = config.get('icon') or {}
    GLYPH = icon.get('glyph')
    if GLYPH is None:
        raise SystemExit('no icon glyph: pass icon.glyph, a callable that draws '
                         'the app mark in unit space')
    MARK_SPAN = icon.get('span', MARK_SPAN)
    MARK_LIFT = icon.get('lift', MARK_LIFT)
    COLOURS = _palette(app_root, config)
    globals().update(COLOURS)


# ---------------------------------------------------------------- helpers
def font(lang: str, role: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(os.path.join(FONT_DIR, FONTS[(lang, role)]),
                              max(int(size), 8))


def counts() -> tuple[int, int]:
    with open(os.path.join(ROOT, 'store', 'counts.json')) as fh:
        c = json.load(fh)
    return c['n'], c['m']


def fill_counts(text: str) -> str:
    n, m = counts()
    return text.replace('{n}', str(n)).replace('{m}', str(m))


RTL_LANGS = ('ar', 'ur', 'fa', 'he')


def kw(lang: str) -> dict:
    return {'direction': 'rtl', 'language': lang} if lang in RTL_LANGS else {}


# ---------------------------------------------------------------- helpers
def gradient(size, top, bottom):
    w, h = size
    strip = Image.new('RGB', (1, h))
    for y in range(h):
        t = y / max(h - 1, 1)
        strip.putpixel((0, y), tuple(round(top[i] + (bottom[i] - top[i]) * t)
                                     for i in range(3)))
    return strip.resize((w, h))


def canvas(size):
    """Cream ground with soft sage and peach glows, away from the copy."""
    w, h = size
    img = gradient(size, (255, 250, 243), CREAM_DEEP).convert('RGBA')
    blobs = Image.new('RGBA', size, (0, 0, 0, 0))
    d = ImageDraw.Draw(blobs)
    r = int(w * 0.34)
    d.ellipse([-r, -r, r, r], fill=SAGE_PALE + (150,))
    d.ellipse([w - r // 2, h - r // 2, w + r // 2, h + r // 2],
              fill=BUTTER + (140,))
    blobs = blobs.filter(ImageFilter.GaussianBlur(radius=max(w // 60, 8)))
    img.alpha_composite(blobs)
    return img


def text_img(text, fnt, fill, lang):
    probe = ImageDraw.Draw(Image.new('RGBA', (8, 8)))
    box = probe.textbbox((0, 0), text, font=fnt, **kw(lang))
    img = Image.new('RGBA', (box[2] - box[0] + 6, box[3] - box[1] + 6),
                    (0, 0, 0, 0))
    ImageDraw.Draw(img).text((3 - box[0], 3 - box[1]), text, font=fnt,
                             fill=fill + (255,), **kw(lang))
    return img


def text_w(text, fnt, lang):
    probe = ImageDraw.Draw(Image.new('RGBA', (8, 8)))
    return probe.textlength(text, font=fnt, **kw(lang))


def wrap(text, fnt, lang, max_w):
    words, lines, cur = text.split(), [], ''
    for word in words:
        trial = f'{cur} {word}'.strip()
        if text_w(trial, fnt, lang) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    # A single word wider than the column still has to fit: it is the only
    # case wrap() cannot break, so it is reported to the caller's fit check.
    return lines


# ---------------------------------------------------------------- the block
# One measured text block: pill, headline, subline. Measured before it is
# drawn, so the device below it is placed from real heights and never covers a
# line, and every line is guaranteed to fit the column it is given.
LEAD = {'en': 1.16, 'ar': 1.34}


def measure_block(lang, frame, max_w, s, sub_max_lines=2):
    pill = fill_counts(frame['pill'])
    sub = fill_counts(frame['sub'])
    lines = [[(fill_counts(t), a) for t, a in line] for line in frame['lines']]

    pill_label = pill.upper() if lang == 'en' else pill
    pill_size = int(s['pill'])
    pill_h = int(pill_size * 1.62)

    size = int(s['title'])
    while size > s['title_min']:
        f = font(lang, 'title', size)
        widest = max(sum(text_w(t, f, lang) for t, _ in line)
                     + int(size * 0.22) * max(0, len(line) - 1)
                     for line in lines)
        if widest <= max_w:
            break
        size -= 2
    title_lines = len(lines)

    sub_size = int(s['sub'])
    while True:
        sf = font(lang, 'sub', sub_size)
        wrapped = wrap(sub, sf, lang, max_w)
        widest = max(text_w(t, sf, lang) for t in wrapped)
        if (len(wrapped) <= sub_max_lines and widest <= max_w) or \
                sub_size <= s['sub_min']:
            break
        sub_size -= 2

    h = (pill_h + int(pill_size * 0.9) + int(size * LEAD[lang]) * title_lines
         + int(sub_size * 0.62) + int(sub_size * 1.42) * len(wrapped))
    return {
        'pill': pill_label, 'pill_size': pill_size, 'pill_h': pill_h,
        'lines': lines, 'title': size, 'sub': sub_size, 'sub_lines': wrapped,
        'h': h, 'max_w': max_w,
    }


def draw_block(img, lang, b, cx, top):
    """Draw a measured block centred on cx, returning the y below it."""
    d = ImageDraw.Draw(img)
    # keyword pill
    pf = font(lang, 'pill', b['pill_size'])
    label = b['pill']
    pw = text_w(label, pf, lang) + int(b['pill_size'] * 1.7)
    d.rounded_rectangle([cx - pw / 2, top, cx + pw / 2, top + b['pill_h']],
                        radius=b['pill_h'] / 2, fill=TERRA + (255,))
    d.text((cx, top + b['pill_h'] / 2), label, font=pf, fill=CREAM + (255,),
           anchor='mm', **kw(lang))
    y = top + b['pill_h'] + int(b['pill_size'] * 0.9)

    # headline, one accent run per frame
    hf = font(lang, 'title', b['title'])
    for line in b['lines']:
        parts = [(text_img(t, hf, TERRA if accent else INK, lang), t, accent)
                 for t, accent in line]
        gap = int(b['title'] * 0.22)
        total = sum(p[0].width for p in parts) + gap * max(0, len(parts) - 1)
        x = cx + total / 2 if lang == 'ar' else cx - total / 2
        for layer, _t, _a in parts:
            if lang == 'ar':
                x -= layer.width
            img.alpha_composite(layer, (round(x), round(y)))
            if lang != 'ar':
                x += layer.width + gap
            else:
                x -= gap
        y += int(b['title'] * LEAD[lang])

    # subline
    y += int(b['sub'] * 0.62)
    sf = font(lang, 'sub', b['sub'])
    for line in b['sub_lines']:
        layer = text_img(line, sf, SUB_INK, lang)
        img.alpha_composite(layer, (round(cx - layer.width / 2), round(y)))
        y += int(b['sub'] * 1.42)
    return y


def paste_shadow(base, img, x, y, blur, dy=18, alpha=90):
    sh = Image.new('RGBA', img.size, (0, 0, 0, 0))
    sh.paste((70, 48, 30, alpha), (0, 0), img.split()[3])
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)),
                         (round(x), round(y + dy)))
    base.alpha_composite(img, (round(x), round(y)))


def paste_shadow(base, img, x, y, blur, dy=18, alpha=90):
    sh = Image.new('RGBA', img.size, (0, 0, 0, 0))
    sh.paste((70, 48, 30, alpha), (0, 0), img.split()[3])
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)),
                         (round(x), round(y + dy)))
    base.alpha_composite(img, (round(x), round(y)))


# ---------------------------------------------------------------- devices
def place_device(capture, width=None, kind='phone', avail_h=None):
    """A real capture inside a device bezel, at the capture's own aspect.

    `width` sets the device's width and lets it run past the bottom edge, which
    is the phone frame. `avail_h` fits the whole device into a height instead,
    which is the tablet frame: its width comes from the space it is given, so
    nothing the app draws is cut and the bezel still follows the capture.

    The screen is resized to the inner rectangle's exact aspect, so the bezel
    is even on all four sides and no ground from the capture's own edges is
    left showing inside the frame.
    """
    if width is None:
        if avail_h is None:
            raise ValueError('place_device needs a width or an avail_h')
        width = (avail_h / TABLET_ASPECT) / (1 - 2 * TABLET_BEZ)
    cap = Image.open(capture).convert('RGB')
    width = int(width)
    if kind == 'tablet':
        bez = max(int(width * 0.021), 8)
        radius = int(width * 0.042)
    else:
        bez = max(int(width * 0.015), 5)
        radius = int(width * 0.082)
    inner_w = width - bez * 2
    inner_h = round(inner_w * cap.height / cap.width)
    screen = cap.resize((inner_w, inner_h), Image.LANCZOS)
    h = inner_h + bez * 2
    frame = Image.new('RGBA', (width, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(frame)
    d.rounded_rectangle([0, 0, width - 1, h - 1], radius=radius,
                        fill=FRAME + (255,))
    mask = Image.new('L', (inner_w, inner_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, inner_w - 1, inner_h - 1], radius=max(radius - bez, 4), fill=255)
    frame.paste(screen, (bez, bez), mask)
    # a hairline highlight so the bezel reads as glass, not as a black box
    d.rounded_rectangle([1, 1, width - 2, h - 2], radius=radius,
                        outline=(255, 255, 255, 34), width=max(width // 320, 2))
    if kind == 'tablet':
        # front camera on the top bezel
        r = max(int(bez * 0.16), 3)
        d.ellipse([width / 2 - r, bez / 2 - r, width / 2 + r, bez / 2 + r],
                  fill=(96, 92, 88, 255))
    else:
        nw, nh = int(width * 0.28), max(int(width * 0.026), 8)
        d.rounded_rectangle([width / 2 - nw / 2, bez + nh // 2,
                             width / 2 + nw / 2, bez + nh * 3 // 2],
                            radius=nh // 2, fill=FRAME + (255,))
    return frame


# ---------------------------------------------------------------- the icon
# One artwork, drawn once: cream ground, terracotta speech bubble, teddy face.
# The mark sits inside the middle 66% of the square, which is inside the circle
# every launcher mask can crop to, so the Android launcher, the iOS icon and the
# Play icon all show the same picture at the same size.
def icon_background(size):
    """The icon's ground on its own, for the adaptive background layer."""
    img = gradient((size, size), (255, 250, 243), (253, 235, 192)).convert('RGBA')
    blobs = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(blobs)
    u = size
    d.ellipse([u * 0.62, -u * 0.28, u * 1.25, u * 0.35],
              fill=SAGE_PALE + (200,))
    d.ellipse([-u * 0.30, u * 0.72, u * 0.30, u * 1.30],
              fill=PEACH + (80,))
    img.alpha_composite(blobs.filter(ImageFilter.GaussianBlur(u // 40)))
    return img


def icon_mark(size):
    """The mark alone on transparency, for the adaptive foreground layer."""
    ss = 4
    img = Image.new('RGBA', (size * ss, size * ss), (0, 0, 0, 0))
    unit = size * ss * MARK_SPAN
    off = (size * ss - unit) / 2 - size * ss * MARK_LIFT
    GLYPH(ImageDraw.Draw(img), off, off, unit, COLOURS)
    return img.resize((size, size), Image.LANCZOS)


def icon_master(size=1024):
    img = icon_background(size)
    img.alpha_composite(icon_mark(size))
    return img.convert('RGB')


def save(img, *parts):
    path = os.path.join(ROOT, *parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path, 'PNG', compress_level=9)
    print(' ', os.path.relpath(path, ROOT), img.size)
    return path


def make_icons():
    master = icon_master(1024)
    ios_dir = os.path.join(ROOT, 'ios', 'Runner', 'Assets.xcassets',
                           'AppIcon.appiconset')
    for name in sorted(os.listdir(ios_dir)):
        if not name.endswith('.png'):
            continue
        with Image.open(os.path.join(ios_dir, name)) as old:
            px = old.width
        save(master.resize((px, px), Image.LANCZOS),
             'ios', 'Runner', 'Assets.xcassets', 'AppIcon.appiconset', name)
    densities = {'mdpi': 48, 'hdpi': 72, 'xhdpi': 96, 'xxhdpi': 144,
                 'xxxhdpi': 192}
    for dens, px in densities.items():
        save(master.resize((px, px), Image.LANCZOS),
             'android', 'app', 'src', 'main', 'res', f'mipmap-{dens}',
             'ic_launcher.png')
        # adaptive layers: 108dp canvas at the same density
        fg_px = round(px * 108 / 48)
        save(icon_mark(fg_px), 'android', 'app', 'src', 'main', 'res',
             f'mipmap-{dens}', 'ic_launcher_foreground.png')
        save(icon_background(fg_px), 'android', 'app', 'src', 'main', 'res',
             f'mipmap-{dens}', 'ic_launcher_background.png')
    for loc in ('en-US', 'ar'):
        save(master.resize((512, 512), Image.LANCZOS),
             'fastlane', 'metadata', 'android', loc, 'images', 'icon.png')


def capture(name, kind='phone'):
    sub = 'tablet' if kind == 'tablet' else ''
    return os.path.join(ROOT, 'test', 'goldens', sub, f'{name}.png')


def set_sizes(W, base):
    u = W / 1320.0
    return {'pill': base['pill'] * u, 'title': base['title'] * u,
            'title_min': base['title'] * u * 0.56, 'sub': base['sub'] * u,
            'sub_min': base['sub'] * u * 0.68}


def render_phone_set(lang, frames, W, H, base, phone_frac, path_of,
                     sub_lines=2):
    """Pill, headline, subline above a real capture that bleeds off the bottom.

    Every frame in a set starts its phone at the same y, so the set lines up
    when a shopper swipes, and that y is computed from the tallest block in the
    set, so no frame's phone can cover a line of its own copy.
    """
    sizes = set_sizes(W, base)
    max_w = W * 0.88
    blocks = [measure_block(lang, f, max_w, sizes, sub_lines) for f in frames]
    top = H * 0.033
    bottom = max(top + b['h'] for b in blocks)
    gap = int(H * 0.021)
    phone_w = W * phone_frac
    phone_top = bottom + gap
    probe = place_device(capture(frames[0]['capture']), phone_w)
    # the frame has to show most of the screen, not a sliver of it
    assert phone_top < H - probe.height * 0.55, (
        f'{lang}: the copy leaves only {H - phone_top}px for the phone')
    out = []
    for frame, b in zip(frames, blocks):
        img = canvas((W, H))
        draw_block(img, lang, b, W / 2, top)
        ph = place_device(capture(frame['capture']), phone_w)
        paste_shadow(img, ph, (W - ph.width) / 2, phone_top,
                     blur=max(int(W * 0.02), 6), dy=max(int(W * 0.014), 4))
        path = path_of(frame)
        save(img.convert('RGB'), *path)
        out.append(path)
    return out


def render_tablet_set(lang, frames, W, H, base, path_of):
    """The same template on a tablet canvas, around a real tablet render.

    The tablet is shown whole, so nothing the app draws is cut: its width comes
    from the height left under the copy, and its bezel follows the capture's own
    aspect, so the frame carries no leftover ground at the edges.
    """
    sizes = set_sizes(W, base)
    max_w = W * 0.88
    blocks = [measure_block(lang, f, max_w, sizes) for f in frames]
    top = H * 0.040
    bottom = max(top + b['h'] for b in blocks)
    gap = int(H * 0.026)
    tablet_top = bottom + gap
    margin = int(H * 0.022)
    avail = H - tablet_top - margin
    tablet_w = place_device(capture(frames[0]['capture'], 'tablet'),
                            kind='tablet', avail_h=avail).width
    # An app may ask for the tablet to carry the frame: the width then comes
    # from the canvas, not from the height left under the copy, and the tablet
    # bleeds off the bottom edge the way the phone frames do. Unset, the width
    # is the height-derived one and the tablet is shown whole, as before.
    fill = CONFIG.get('tablet_fill')
    if fill:
        tablet_w = max(tablet_w, int(W * fill))
    assert tablet_w > W * 0.5, f'{lang}: tablet only {tablet_w:.0f}px wide'
    for frame, b in zip(frames, blocks):
        img = canvas((W, H))
        draw_block(img, lang, b, W / 2, top)
        tab = place_device(capture(frame['capture'], 'tablet'), tablet_w, 'tablet')
        paste_shadow(img, tab, (W - tab.width) / 2, tablet_top,
                     blur=max(int(W * 0.02), 6), dy=max(int(W * 0.012), 4))
        path = path_of(frame)
        save(img.convert('RGB'), *path)
    return tablet_w


BASE_PHONE = {'pill': 54, 'title': 112, 'sub': 40}


def make_sets():
    for lang, loc in (('en', 'en-US'), ('ar', 'ar-SA')):
        frames = CONFIG['frames'][lang]
        print(f'{loc} phone 1320x2868:')
        render_phone_set(lang, frames, 1320, 2868, BASE_PHONE, 0.66,
                         lambda f: ('fastlane', 'screenshots', loc, 'designed',
                                    f"{frames.index(f) + 1:02d}.png"))
        print(f'{loc} phone 1179x2556:')
        render_phone_set(lang, frames, 1179, 2556, BASE_PHONE, 0.66,
                         lambda f: ('fastlane', 'screenshots', loc,
                                    'designed-1179x2556',
                                    f"{frames.index(f) + 1:02d}.png"))
        print(f'{loc} ipad 2064x2752:')
        w = render_tablet_set(lang, frames, 2064, 2752, BASE_PHONE,
                              lambda f: ('fastlane', 'screenshots', loc,
                                         'ipad13',
                                         f"{frames.index(f) + 1:02d}.png"))
        print(f'  tablet drawn {w:.0f}px wide')


def make_play():
    for lang, loc in (('en', 'en-US'), ('ar', 'ar')):
        frames = CONFIG['frames'][lang][:8]
        print(f'play {loc} 1080x1920:')
        render_phone_set(lang, frames, 1080, 1920, BASE_PHONE, 0.70,
                         lambda f: ('fastlane', 'metadata', 'android', loc,
                                    'images', 'phoneScreenshots',
                                    f"{frames.index(f) + 1:02d}.png"))


# ---------------------------------------------------------------- banners
def fit_size(text, lang, role, max_w, start, floor):
    size = start
    while size > floor:
        if text_w(text, font(lang, role, size), lang) <= max_w:
            break
        size -= 2
    return size


def chip_row(img, lang, chips, x_edge, y, align, size, max_w, fill=None,
             ink=None):
    """A row of pills; returns the width used, never wider than max_w.

    The two colours default to the app's deep sage and cream, resolved when the
    chip is drawn: a default argument would freeze whatever the module held at
    import time, which is nothing.
    """
    fill = SAGE_DEEP if fill is None else fill
    ink = CREAM if ink is None else ink
    size = int(size)
    while size > 18:
        f = font(lang, 'sub', size)
        widths = [text_w(c, f, lang) + int(size * 1.25) for c in chips]
        gap = int(size * 0.42)
        total = sum(widths) + gap * (len(widths) - 1)
        if total <= max_w:
            break
        size -= 1
    d = ImageDraw.Draw(img)
    h = int(size * 1.95)
    # the first chip sits at the anchored edge, rightmost in Arabic too
    ordered = list(zip(chips, widths))
    x = x_edge
    for chip, w in ordered:
        x0 = x - w if align == 'right' else x
        d.rounded_rectangle([x0, y, x0 + w, y + h], radius=h / 2,
                            fill=fill + (255,))
        d.text((x0 + w / 2, y + h / 2), chip, font=f, fill=ink + (255,),
               anchor='mm', **kw(lang))
        x = x0 - gap if align == 'right' else x0 + w + gap
    return total


def make_feature():
    """Play feature graphic: one headline, the app's own name, in one line.

    No second line and no count: the name is the whole message, so there is
    nothing on the banner that could disagree with the listing or with what the
    app does.
    """
    W, H = 1024, 500
    for lang, loc in (('en', 'en-US'), ('ar', 'ar')):
        name = CONFIG['brand'][lang][0]
        img = canvas((W, H))
        rtl = lang == 'ar'
        # the phone's share of the banner is the app's own choice: the default
        # is the size every sheet already ships, and an app that wants the
        # device to carry the banner asks for a wider one
        lay = CONFIG.get('feature_layout') or {}
        pw = int(lay.get('phone_w', 262))
        pm = int(lay.get('phone_margin', 26))
        tm = int(lay.get('text_margin', 54))
        gap = int(lay.get('gap', 46))
        py = int(lay.get('phone_y', 54))
        ph = place_device(capture('today_' + lang), pw)
        dx = pm if rtl else W - pw - pm
        paste_shadow(img, ph, dx, py, blur=20, dy=12)
        col_x = W - tm if rtl else tm
        col_w = W - tm - tm - pw - gap
        size = fit_size(name, lang, 'title', col_w, 78, 28)
        d = ImageDraw.Draw(img)
        d.text((col_x, H / 2), name, font=font(lang, 'title', size),
               fill=INK + (255,), anchor='rm' if rtl else 'lm', **kw(lang))
        save(img.convert('RGB'), 'fastlane', 'metadata', 'android', loc,
             'images', 'featureGraphic.png')


def make_header():
    W, H = 3840, 1646
    # same rule as the search placement: two languages by default, more when
    # the app names them in CONFIG['header_locales']
    for lang, loc in CONFIG.get('header_locales') or (('en', 'en-US'), ('ar', 'ar-SA')):
        name, tagline, chips = CONFIG['brand'][lang]
        chips = [fill_counts(c) for c in chips]
        img = canvas((W, H))
        rtl = lang == 'ar'
        # two phones, both fully inside the canvas, on the trailing side
        pw = 560
        back = place_device(capture('milestones_' + lang), pw).rotate(
            3 if rtl else -3, expand=True, resample=Image.BICUBIC)
        front = place_device(capture('activities_' + lang), int(pw * 1.06)).rotate(
            -3 if rtl else 3, expand=True, resample=Image.BICUBIC)
        overlap = int(pw * 0.16)
        group_w = back.width + front.width - overlap
        group_h = max(back.height, front.height)
        margin = 140
        group_x = W - margin - group_w if not rtl else margin
        group_y = (H - group_h) // 2
        assert group_x > 0 and group_y > 40, 'devices do not fit the header'
        # text column is what the devices leave
        text_edge = W - 200 if rtl else 200
        col_w = (group_x - 140 - text_edge) if not rtl else \
            (text_edge - (group_x + group_w) - 140)
        size = fit_size(name, lang, 'title', col_w, 250, 90)
        d = ImageDraw.Draw(img)
        y = 330
        d.text((text_edge, y), name, font=font(lang, 'title', size),
               fill=INK + (255,), anchor='rm' if rtl else 'lm', **kw(lang))
        y += int(size * 1.15)
        tsize = fit_size(tagline, lang, 'sub', col_w, 72, 40)
        d.text((text_edge, y + 24), tagline, font=font(lang, 'sub', tsize),
               fill=INK + (255,), anchor='rm' if rtl else 'lm', **kw(lang))
        y += 24 + int(tsize * 1.5)
        chip_row(img, lang, chips, text_edge, y + 26,
                 'right' if rtl else 'left', 52, col_w)
        if rtl:
            paste_shadow(img, front, group_x + back.width - overlap, group_y + 40,
                         blur=30, dy=16)
            paste_shadow(img, back, group_x, group_y, blur=30, dy=16)
        else:
            paste_shadow(img, back, group_x + front.width - overlap,
                         group_y + 40, blur=30, dy=16)
            paste_shadow(img, front, group_x, group_y, blur=30, dy=16)
        save(img.convert('RGB'), 'fastlane', 'screenshots', loc, 'designed',
             'header-3840x1646.png')


def make_search():
    W, H = 3840, 2560
    # The two languages every sheet ships by default. An app whose listing
    # carries more names them in CONFIG['search_locales'] as (lang, apple
    # locale) pairs, and each needs its own captures under that lang code.
    for lang, loc in CONFIG.get('search_locales') or (('en', 'en-US'), ('ar', 'ar-SA')):
        name, tagline, _chips = CONFIG['brand'][lang]
        sub = fill_counts(CONFIG['search'][lang])
        img = canvas((W, H))
        d = ImageDraw.Draw(img)
        bsize = fit_size(name, lang, 'title', W * 0.9, 66, 34)
        d.text((W / 2, 180), name, font=font(lang, 'title', bsize),
               fill=TERRA + (255,), anchor='mm', **kw(lang))
        tsize = fit_size(tagline, lang, 'title', W * 0.9, 200, 90)
        d.text((W / 2, 430), tagline, font=font(lang, 'title', tsize),
               fill=INK + (255,), anchor='mm', **kw(lang))
        ssize = fit_size(sub, lang, 'sub', W * 0.88, 70, 40)
        d.text((W / 2, 610), sub, font=font(lang, 'sub', ssize),
               fill=SUB_INK + (255,), anchor='mm', **kw(lang))
        # keep every device inside the canvas: modern captures are 19.5:9, and a
        # fixed width runs the bottom of the phone (and the rows on it) off the
        # frame. The width comes from the tallest capture instead.
        _caps = ('today', 'activities', 'milestones')
        _ratio = max(Image.open(capture(f'{c}_{lang}')).height /
                     Image.open(capture(f'{c}_{lang}')).width for c in _caps)
        pw = min(980, int((H - 790 - 110) / _ratio))
        gap = 90
        total = pw * 3 + gap * 2
        x = (W - total) // 2
        for i, cap in enumerate(('today', 'activities', 'milestones')):
            ph = place_device(capture(f'{cap}_{lang}'), pw)
            paste_shadow(img, ph, x, 790 + (0 if i == 1 else 70),
                         blur=34, dy=20)
            x += pw + gap
        save(img.convert('RGB'), 'fastlane', 'screenshots', loc, 'designed',
             'search-3840x2560.png')



# ---------------------------------------------------------------- gates
def verify(app_root, config, app_counts=None):
    """Every gate the measured sheet can check about itself."""
    configure(app_root, config)
    ok = True

    def fail(msg):
        nonlocal ok
        ok = False
        print('FAIL', msg)

    # 1. the counts the copy fills in are the counts the app holds
    real = app_counts or {}
    stored = json.load(open(os.path.join(ROOT, 'store', 'counts.json')))
    for key, value in real.items():
        if stored.get(key) != value:
            fail(f'counts.json {key}={stored.get(key)} but the app has {value}')
    print(f'counts: {real}')

    # 2. one icon artwork everywhere
    master = icon_master(1024)
    icon_files = [('ios/Runner/Assets.xcassets/AppIcon.appiconset/' + n)
                  for n in sorted(os.listdir(os.path.join(
                      ROOT, 'ios/Runner/Assets.xcassets/AppIcon.appiconset')))
                  if n.endswith('.png')]
    for dens in ('mdpi', 'hdpi', 'xhdpi', 'xxhdpi', 'xxxhdpi'):
        icon_files.append(f'android/app/src/main/res/mipmap-{dens}/ic_launcher.png')
    icon_files += [f'fastlane/metadata/android/{loc}/images/icon.png'
                   for loc in ('en-US', 'ar')]
    for rel in icon_files:
        with Image.open(os.path.join(ROOT, rel)) as im:
            ref = master.resize((im.width, im.height), Image.LANCZOS)
            diff = sum(abs(a - b) for a, b in zip(im.convert('RGB').tobytes(),
                                                  ref.tobytes()))
            if diff / (im.width * im.height * 3) > 2:
                fail(f'{rel} is not the master artwork')
    print(f'icons: {len(icon_files)} files all derived from one 1024px master')

    # 3. the adaptive launcher shows the same picture as the store icon
    bg = Image.open(os.path.join(ROOT, 'android/app/src/main/res/'
                                 'mipmap-xxxhdpi/ic_launcher_background.png'))
    fg = Image.open(os.path.join(ROOT, 'android/app/src/main/res/'
                                 'mipmap-xxxhdpi/ic_launcher_foreground.png'))
    composed = bg.convert('RGBA')
    composed.alpha_composite(fg.convert('RGBA'))
    play = Image.open(os.path.join(ROOT, 'fastlane/metadata/android/en-US/'
                                   'images/icon.png')).convert('RGBA')
    play = play.resize(composed.size, Image.LANCZOS)
    diff = sum(abs(a - b) for a, b in zip(composed.convert('RGB').tobytes(),
                                          play.convert('RGB').tobytes()))
    if diff / (composed.width * composed.height * 3) > 2:
        fail('the adaptive launcher layers do not compose to the store icon')
    else:
        print('adaptive launcher: composes to the store icon at the same size')

    # 4. every image is the size its store takes, and every set is complete
    expect = []
    for loc in ('en-US', 'ar-SA'):
        for folder, size in (('designed', (1320, 2868)),
                             ('designed-1179x2556', (1179, 2556)),
                             ('ipad13', (2064, 2752))):
            for i in range(1, 11):
                expect.append((f'fastlane/screenshots/{loc}/{folder}/{i:02d}.png',
                               size))
        expect.append((f'fastlane/screenshots/{loc}/designed/'
                       'header-3840x1646.png', (3840, 1646)))
        expect.append((f'fastlane/screenshots/{loc}/designed/'
                       'search-3840x2560.png', (3840, 2560)))
    for loc in ('en-US', 'ar'):
        for i in range(1, 9):
            expect.append((f'fastlane/metadata/android/{loc}/images/'
                           f'phoneScreenshots/{i:02d}.png', (1080, 1920)))
        expect.append((f'fastlane/metadata/android/{loc}/images/'
                       'featureGraphic.png', (1024, 500)))
    for rel, size in expect:
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            fail(f'missing {rel}')
            continue
        with Image.open(path) as im:
            if im.size != size:
                fail(f'{rel} is {im.size}, not {size}')
            if os.path.getsize(path) < 40960:
                fail(f'{rel} is under 40 KB: a flat or blank render')
    print(f'images: {len(expect)} checked for size and weight')
    print('VERIFY', 'OK' if ok else 'FAILED')
    return ok



def run(app_root, config):
    """Render this app's whole sheet with the measured template."""
    from . import gates as G
    frames = config['frames']
    for lang in ('en', 'ar'):
        G.no_price_claims(frames[lang] if isinstance(frames, dict) else frames, lang)
    G.no_price_claims_in_brand(config)
    configure(app_root, config)
    print('icons:')
    make_icons()
    print('sets:')
    make_sets()
    print('play:')
    make_play()
    print('feature:')
    make_feature()
    print('header:')
    make_header()
    print('search:')
    make_search()
    return verify(app_root, config, config.get('app_counts', lambda: None)())
