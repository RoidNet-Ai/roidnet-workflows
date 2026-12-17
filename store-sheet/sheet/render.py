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

import os

from PIL import Image

from . import artkit as K
from . import counts as C
from . import gates as G
from . import palette as P

# Play's Arabic code is ar; Apple's is ar-SA. Two stores, two folders, on purpose.
SHOT = {'en': 'en-US', 'ar': 'ar-SA'}
PLAY = {'en': 'en-US', 'ar': 'ar'}


def _save(img, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.convert('RGB').save(path, 'PNG', compress_level=3)
    print(f'{path}  {img.width}x{img.height}')


def _frames_for(config, lang):
    frames = config['frames']
    return frames[lang] if isinstance(frames, dict) else frames


def run(app_root, config, dry_run=False):
    palette = P.store_palette(app_root, tuple(config['palette']))
    # the fonts are the app's own, so a frame is set in the app's type
    K.FONTS = os.path.join(app_root, 'assets', 'fonts')
    nums = C.load(app_root)
    # the gates run per locale: each set has to stand on its own
    shots = {}
    for lang in SHOT:
        frames = _frames_for(config, lang)
        G.store_limits(frames)
        G.captures_are_showable(app_root, [f['capture'] for f in frames])
        G.prices_are_traceable(app_root, frames)
        for frame in frames:
            path = config['captures'].format(root=app_root, capture=frame['capture'])
            if not os.path.exists(path):
                raise SystemExit(f'missing capture {path}')
            shots[frame['capture']] = Image.open(path).convert('RGB')

    if dry_run:
        print('palette from the app, all four gates passed, '
              f'{ {lang: len(_frames_for(config, lang)) for lang in SHOT} } frames')
        G.seeded_notice(app_root)
        return

    for lang, loc in SHOT.items():
        play = PLAY[lang]
        frames = _frames_for(config, lang)
        for i, frame in enumerate(frames, start=1):
            shot = shots[frame['capture']]
            pill = C.fill(frame['pill'], nums)
            sub = C.fill(frame['sub'], nums)
            lines = [[(C.fill(t, nums), a) for t, a in line] for line in frame['lines']]
            _save(K.compose(shot, 1320, 2868, palette, pill, lines, sub, lang),
                  f'{app_root}/fastlane/screenshots/{loc}/designed/{i:02d}.png')
            _save(K.compose(shot, 1179, 2556, palette, pill, lines, sub, lang),
                  f'{app_root}/fastlane/screenshots/{loc}/designed-1179x2556/{i:02d}.png')
            _save(K.compose(shot, 2064, 2752, palette, pill, lines, sub, lang, bleed=0.72),
                  f'{app_root}/fastlane/screenshots/{loc}/ipad13/{i:02d}.png')
            if i <= G.PLAY_FRAMES:
                _save(K.compose(shot, 1080, 1920, palette, pill, lines, sub, lang, bleed=0.78),
                      f'{app_root}/fastlane/metadata/android/{play}/images/'
                      f'phoneScreenshots/{i:02d}.png')

        brand, tagline, chips = config['brand'][lang]
        chips = [C.fill(c, nums) for c in chips]
        first = shots[frames[0]['capture']]
        allshots = [shots[f['capture']] for f in frames]
        _save(K.header_img(3840, 1646, palette, lang, [brand], tagline, chips, allshots),
              f'{app_root}/fastlane/screenshots/{loc}/designed/header-3840x1646.png')
        _save(K.search_img(3840, 2560, palette, lang, tagline, C.fill(config['search'][lang], nums),
                           brand, allshots),
              f'{app_root}/fastlane/screenshots/{loc}/designed/search-3840x2560.png')
        _save(K.feature_img(1024, 500, palette, lang,
                            [brand, C.fill(config['feature'][lang], nums)],
                            C.fill(config['feature_sub'][lang], nums), first),
              f'{app_root}/fastlane/metadata/android/{play}/images/featureGraphic.png')

    G.seeded_notice(app_root)
