"""Render an app's whole store sheet from a config it supplies.

The app supplies only what is its own: the names of its palette constants, its
copy, and the captures to show. The template, the sizes, the per-store frame
limits and the four gates live here.

    from sheet import render
    render.run(APP_ROOT, CONFIG)

CONFIG is a dict:
    palette   five constant names from the app's theme:
              (ground top, ground bottom, pill, accent word, ink)
    frames    [{'capture': 'today_en', 'pill': 'DAILY PLAN',
                'lines': [[('Three things to do', False)], [('today', True)]],
                'sub': 'One activity is enough.'}, ...]
    brand     (name, tagline, chips) per locale for the header art
    search    the search image's second line, per locale
    feature   the feature graphic's second line, per locale
    feature_sub  its subline, per locale
    captures  a format string for the capture path, e.g.
              '{root}/test/goldens/{capture}.png'
"""
from __future__ import annotations

import json
import os

from PIL import Image

from . import artkit as K
from . import counts as C
from . import gates as G
from . import palette as P

# Play's Arabic code is ar; Apple's is ar-SA. Two stores, two folders, on purpose.
SHOT = {'en': 'en-US', 'ar': 'ar-SA'}
PLAY = {'en': 'en-US', 'ar': 'ar'}


def _compose(frame, shot, palette, lang, W, H, bleed=0.80):
    """One frame: the whole screen, or a zoom into parts of it."""
    if frame.get('kind') == 'zoom':
        return K.zoom_img(shot, W, H, palette, lang, frame['line'], frame['boxes'],
                          box_ref_width=frame.get('box_ref_width', 2160))
    return K.compose(shot, W, H, palette, frame['pill'], frame['lines'], frame['sub'],
                     lang, bleed=bleed)


def _save(img, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.convert('RGB').save(path, 'PNG', compress_level=3)
    print(f'{path}  {img.width}x{img.height}')


def _frames_for(config, lang):
    frames = config['frames']
    return frames[lang] if isinstance(frames, dict) else frames


def _capture_locale(path):
    """The locale a capture file was drawn from, read off its own path."""
    parts = path.replace('\\', '/').split('/')
    for i, part in enumerate(parts[:-1]):
        if part in ('screenshots', 'captures') and i + 1 < len(parts) - 1:
            return parts[i + 1]
    return ''


def run(app_root, config, dry_run=False):
    # the measured template is a separate path on purpose: an app that does not
    # ask for it keeps the fixed template, and its output does not move
    if (config.get('template') or {}).get('layout') == 'measured':
        from . import measured
        measured.run(app_root, config)
        return
    palette = P.store_palette(app_root, tuple(config['palette']))
    # the fonts are the app's own, and the three template knobs come from the
    # app's config, so a conversion cannot restyle a sheet by accident
    K.FONTS = os.path.join(app_root, 'assets', 'fonts')
    template = config.get('template', {})
    K.FONT_LAYOUT = template.get('fonts', 'flat')
    K.SUB_GAP_U = template.get('sub_gap', 74)
    K.PHONE_MODE = template.get('phone', 'fixed')
    K.DISPLAY = template.get('display', 'noto')
    K.HEADER = template.get('header', {})
    K.LEAD = template.get('lead', {'en': 1.16, 'ar': 1.33})
    nums = C.load(app_root)
    # the gates run per locale: each set has to stand on its own
    # keyed by (locale, capture): two locales can share a capture name, and one
    # would silently overwrite the other
    shots = {}
    for lang in SHOT:
        frames = _frames_for(config, lang)
        G.store_limits(frames)
        G.no_price_claims(frames, lang)
        G.captures_are_showable(app_root, [f['capture'] for f in frames])
        G.prices_are_traceable(app_root, frames)
        for frame in frames:
            path = config['captures'].format(
                root=app_root, capture=frame['capture'], locale=SHOT[lang])
            if not os.path.exists(path):
                raise SystemExit(f'missing capture {path}')
            shots[(lang, frame['capture'])] = Image.open(path).convert('RGB')

    G.no_price_claims_in_brand(config)

    if dry_run:
        print('palette from the app, all four gates passed, '
              f'{ {lang: len(_frames_for(config, lang)) for lang in SHOT} } frames')
        G.seeded_notice(app_root)
        return

    records = []
    for lang, loc in SHOT.items():
        play = PLAY[lang]
        frames = _frames_for(config, lang)
        for i, frame in enumerate(frames, start=1):
            shot = shots[(lang, frame['capture'])]
            cap_path = config['captures'].format(
                root=app_root, capture=frame['capture'], locale=SHOT[lang])
            cap_loc = _capture_locale(cap_path)
            records.append({
                'set': f'fastlane/screenshots/{loc}/designed',
                'frame': i,
                'capture': frame['capture'],
                'capture_file': os.path.relpath(cap_path, app_root),
                'capture_locale': cap_loc,
                'set_locale': loc,
                'fallback': bool(cap_loc) and cap_loc != loc,
            })
            frame = dict(frame)
            if frame.get('kind') != 'zoom':
                frame['pill'] = C.fill(frame['pill'], nums)
                frame['sub'] = C.fill(frame['sub'], nums)
                frame['lines'] = [[(C.fill(t, nums), a) for t, a in line]
                                  for line in frame['lines']]
            _save(_compose(frame, shot, palette, lang, 1320, 2868),
                  f'{app_root}/fastlane/screenshots/{loc}/designed/{i:02d}.png')
            _save(_compose(frame, shot, palette, lang, 1179, 2556),
                  f'{app_root}/fastlane/screenshots/{loc}/designed-1179x2556/{i:02d}.png')
            _save(_compose(frame, shot, palette, lang, 2064, 2752, bleed=0.72),
                  f'{app_root}/fastlane/screenshots/{loc}/ipad13/{i:02d}.png')
            if i <= G.PLAY_FRAMES:
                _save(_compose(frame, shot, palette, lang, 1080, 1920, bleed=0.78),
                      f'{app_root}/fastlane/metadata/android/{play}/images/'
                      f'phoneScreenshots/{i:02d}.png')

        brand, tagline, chips = config['brand'][lang]
        chips = [C.fill(c, nums) for c in chips]
        # the header and search strips show the raw capture set in its own
        # order, which is not the frame order when a zoom frame sits second
        names = config.get('art_shots')
        if isinstance(names, dict):
            names = names.get(lang)
        names = names or [f['capture'] for f in frames]
        strip = []
        for name in names:
            if (lang, name) not in shots:
                path = config['captures'].format(root=app_root, capture=name,
                                                 locale=loc)
                shots[(lang, name)] = Image.open(path).convert('RGB')
            strip.append(shots[(lang, name)])
        first = strip[0]
        allshots = strip
        _save(K.header_img(3840, 1646, palette, lang, [brand], tagline, chips,
                           allshots, **K.HEADER),
              f'{app_root}/fastlane/screenshots/{loc}/designed/header-3840x1646.png')
        _save(K.search_img(3840, 2560, palette, lang, tagline, C.fill(config['search'][lang], nums),
                           brand, allshots),
              f'{app_root}/fastlane/screenshots/{loc}/designed/search-3840x2560.png')
        _save(K.feature_img(1024, 500, palette, lang,
                            [brand, C.fill(config['feature'][lang], nums)],
                            C.fill(config['feature_sub'][lang], nums), first),
              f'{app_root}/fastlane/metadata/android/{play}/images/featureGraphic.png')
        if config.get('icon'):
            _save(K.icon_img(1024, palette, config['icon']),
                  f'{app_root}/fastlane/metadata/android/{play}/images/icon.png')

    G.seeded_notice(app_root)

    # What each frame was drawn from, written beside the frames. A set built
    # from another locale's captures says so in a file instead of leaving it to
    # be spotted in the pixels: the fallback becomes a record, and the
    # provenance gate reads the record.
    prov = os.path.join(app_root, 'store', 'frames_provenance.json')
    os.makedirs(os.path.dirname(prov), exist_ok=True)
    with open(prov, 'w', encoding='utf-8') as f:
        json.dump({'frames': records}, f, ensure_ascii=False, indent=1)
        f.write('\n')
    print(f'{prov}  {len(records)} frames recorded')
