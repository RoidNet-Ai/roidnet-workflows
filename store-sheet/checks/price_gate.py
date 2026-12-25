#!/usr/bin/env python3
"""Fail a build whose store-set copy claims a price, or that the app is free.

Apple rejected pinkwallpaper under 2.3.7 for screenshots that said "Free", and
the same wording sat in a dozen other apps' copy. The rule that catches it has
been in sheet/gates.py since the rejection, with a twelve-case self-test - and it
only ran inside the renderer, so it fired when somebody chose to render and said
nothing about the copy already committed. An app that edited its copy after the
last render, or whose frames predate the rule, kept shipping.

This is that rule as a step: it reads the app's own store/sheet_config.py and
runs both price gates against the copy the repo holds. No render, no SDK, no
captures - so it can run on every push.

An app with committed store frames and no sheet_config.py cannot be read at all,
and silence there looks exactly like a pass. Those apps are named as unverified
rather than skipped; they are a list to migrate, not a red.

An app whose sheet_config.py nothing imports is the mirror case: the copy exists
and no frame is drawn from it, so it gets a note rather than a red. This step
runs from the guard commit the app's workflow names, so a change here reaches an
app on its next run only if that workflow calls the guard at a ref that already
contains it - a pin at a tag or a SHA has to be moved, a pin at main does not.

A CONFIG THAT EXISTS AT A PATH NOBODY READS IS NOT COVERAGE. Thirty-three of the
sixty-two art repos keep theirs at store/screenshots/tools/set_config.py, which
this gate did not open until 2026-12-24, so it reported clean over copy it had
never read. It now tries both paths and prints the one it read on every run: the
absence of a path and the presence of a clean config used to print the same word.

THE SHAPE THIS GATE CANNOT SEE: an app that composes its art with a python
script instead of rendering it from sheet_config.py. The captions then live in
that script, the frames are written straight out, and this gate has nothing to
read - which looks the same as a clean app. nclexrn is the worked example: its
tool/store_shots.py wrote "728 questions, 252 free" into a feature graphic and
the alt text of six frames, and nothing caught it until the copy was read by
hand on 2026-12-24.

On 2026-12-24, 30 of the 77 public app repos had store frames and no
sheet_config.py or set_config.py at all: asvabprep, auscitizenshiptest,
awscloudpractitioner, bedtimestories, budgetplanner, canadacitizenshiptest,
citizenshiptest, einbuergerungstest, ekpssprep, freelancecontracts, ielts,
invoice, islamicquiz, kpssales, learnarabic, mealplangrocerylist, migrainediary,
mileagetracker, nclexrn, nooraniqaida.learnquran, pmpprep, realestateprep,
satprep, securityplusprep, series7series63, sleepsounds.whitenoise,
smallbusinessdeductions, travel.packinglist, turkishforarabic, yds. Regenerate
the list by taking every repo with store/**/*.png and no sheet_config.py.

Usage:
    price_gate.py APP_ROOT
    price_gate.py --selftest
"""
import glob
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SHEET = os.path.dirname(HERE)
sys.path.insert(0, SHEET)

from sheet import gates as G  # noqa: E402

# The layouts live in one module so that a gate cannot go stale on its own. This
# list used to be eight directories, all under store/, which is why a repo whose
# art is committed under fastlane/metadata/<lang>/images/phoneScreenshots was
# told "no store set here, nothing to check" while shipping eight frames. The
# difference is not cosmetic: it is the difference between an absence that names
# where it looked and an absence that reads as clean.
_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (os.path.join(_HERE, '..', '..', '.github', 'scripts'),
              os.path.join(_HERE, '..', '.github', 'scripts')):
    if os.path.isfile(os.path.join(_cand, 'frame_paths.py')):
        sys.path.insert(0, os.path.abspath(_cand))
        break
try:
    import frame_paths
except ImportError:  # pragma: no cover - a gate must not guess its own list
    sys.exit('price gate: cannot find frame_paths.py, which states where frames '
             'live. Refusing to check against a list of my own.')


def committed_frames(root):
    out = []
    for kind in ('shipping', 'capture'):
        for _label, d in frame_paths.sets(root, kind):
            out += glob.glob(os.path.join(root, d, '**', '*.png'), recursive=True)
    return out


DRAWERS = ('*.py', '*.dart', '*.yaml', '*.yml', '*.json', '*.sh')


KIT_MARKERS = ('roidnet-workflows', 'store-sheet')


def drawn_by_kit(root):
    """True when this repo's CI draws its frames with the shared kit.

    The kit lives in another repo, so a config it reads has no importer here.
    Calling that orphaned described the check's blindness, not the repo: eight
    repos were named orphaned because the renderer was the kit.
    """
    for path in glob.glob(os.path.join(root, '.github', 'workflows', '*.yml')) + \
            glob.glob(os.path.join(root, '.github', 'workflows', '*.yaml')):
        try:
            text = open(path, encoding='utf-8', errors='ignore').read()
        except OSError:
            continue
        if any(m in text for m in KIT_MARKERS):
            return True
    return False


def orphaned(root):
    """True when nothing in the app reads store/sheet_config.py.

    A config no file imports cannot put a word into a pixel, so failing a build
    on its copy reds an app for a claim no frame makes. This is the mirror of
    the unverified case below: there the frames exist and the copy cannot be
    read, here the copy exists and nothing draws it. Pelvic Floor Trainer was
    the case that found it - three claims from a config the composer replaced,
    while every delivered frame was clean.
    """
    cfg = os.path.abspath(config_path(root) or os.path.join(root, 'store', 'sheet_config.py'))
    stem = os.path.basename(cfg)[:-3]
    for pat in DRAWERS:
        for path in glob.glob(os.path.join(root, '**', pat), recursive=True):
            if os.path.abspath(path) == cfg or f'{os.sep}.git{os.sep}' in path:
                continue
            try:
                text = open(path, encoding='utf-8', errors='ignore').read()
            except OSError:
                continue
            if stem in text:
                return False
    return True


# Two shapes, one meaning. store/sheet_config.py is canonical; the fleet's
# renderer reads store/screenshots/tools/set_config.py and thirty-three repos
# keep their copy there. Reading only the first made the second invisible.
CONFIG_PATHS = ('store/sheet_config.py',
                os.path.join('store', 'screenshots', 'tools', 'set_config.py'))


def config_path(root):
    """The config file this repo actually has, canonical path first."""
    for rel in CONFIG_PATHS:
        if os.path.exists(os.path.join(root, rel)):
            return os.path.join(root, rel)
    return None


def load_config(root):
    """Return (config, why-not, path-read, is-reader)."""
    missing = []
    for rel in CONFIG_PATHS:
        path = os.path.join(root, rel)
        if not os.path.exists(path):
            missing.append(f'no {rel}')
            continue
        spec = importlib.util.spec_from_file_location('app_sheet_config', path)
        mod = importlib.util.module_from_spec(spec)
        sys.path.insert(0, root)
        # a config may import a module that sits beside it (toddlerspeech's mark.py)
        sys.path.insert(0, os.path.dirname(path))
        try:
            spec.loader.exec_module(mod)
        except Exception as e:
            return None, f'{rel} did not import: {type(e).__name__}: {e}', rel, False
        cfg = getattr(mod, 'CONFIG', None)
        reader = callable(getattr(mod, 'as_frames', None))
        if not isinstance(cfg, dict):
            if reader:
                try:
                    cfg = {'frames': {'': mod.as_frames()}}
                except Exception as e:
                    return None, f'{rel} as_frames() raised {type(e).__name__}: {e}', rel, True
            else:
                return None, f'{rel} has no CONFIG dict', rel, False
        return cfg, None, rel, reader
    return None, ' and '.join(missing), None, False


def judge(root):
    """Return (failures, notes)."""
    cfg, why, read, reader = load_config(root)
    if cfg is None:
        frames = committed_frames(root)
        if frames:
            return [], [f'UNCHECKED: {len(frames)} committed frame(s) and no readable '
                        f'config ({why}), so the copy behind them was not checked']
        return [], [f'no store set here ({why})']
    fails, notes = [], [f'config read from {read}']
    if not reader and not drawn_by_kit(root) and orphaned(root):
        return [], [f'orphaned config: {read} is not read by any file that draws, '
                    'so its copy is not on a path to a pixel and is not judged here; the frames '
                    'in this repo come from something this gate cannot read']
    frames = cfg.get('frames') or {}
    if isinstance(frames, list):
        frames = {'': frames}
    if not frames:
        notes.append('config holds no frame copy, so only the brand and search lines are checked')
    for lang, block in frames.items():
        try:
            G.no_price_claims(block, lang)
        except G.GateError as e:
            fails.append(f'frames[{lang or "default"}]: {e}')
    try:
        G.no_price_claims_in_brand(cfg)
    except G.GateError as e:
        fails.append(f'brand/search: {e}')
    if not fails:
        notes.append(f'{len(frames)} locale block(s) of copy checked, no price and no free claim')
    return fails, notes


# --- self-test -------------------------------------------------------------

CLEAN = '''CONFIG = {
 'frames': {'en': [{'capture': 'welcome_en', 'pill': 'START IN A MINUTE',
                    'lines': [[('Open a ready routine,', False)]],
                    'sub': 'Morning, school, bath and bedtime.'}]},
 'brand': {'en': ('App', 'Tag', ['On your phone'])},
 'search': {'en': '105 recipes, one list, works offline'},
}
'''
DIRTY = '''CONFIG = {
 'frames': {'en': [{'capture': 'welcome_en', 'pill': 'FREE TO START',
                    'lines': [[('Free: 30 of 85 routines,', False)]],
                    'sub': 'And the board, at no cost.'}]},
 'brand': {'en': ('App', 'Tag', ['Always free'])},
 'search': {'en': 'From $2.99 a month'},
}
'''
BROKEN = 'CONFIG = {\n "frames": {\n'  # does not parse


# An invoicing app names its documents: عروض أسعار is "quotations", the same
# frame's English is "Estimates And Receipts". A gate that reads it as a price
# offer refuses correct product terminology, and a gate that refuses correct copy
# is a gate people learn to ignore. A bare عروض is still an offer.
QUOTES = """CONFIG = {
 'frames': {'ar': [{'capture': 'documents', 'pill': 'المستندات',
                    'lines': [[('عروض أسعار وإيصالات', False)]],
                    'sub': 'ابحث في كل شيء'}]},
}
"""

OFFER = """CONFIG = {
 'frames': {'ar': [{'capture': 'sale', 'pill': 'عروض',
                    'lines': [[('عروض هذا الأسبوع', False)]],
                    'sub': 'وفّر أكثر'}]},
}
"""


def selftest():
    import tempfile
    fails = []

    def app(name, files):
        root = os.path.join(tempfile.mkdtemp(), name)
        os.makedirs(os.path.join(root, 'store'), exist_ok=True)
        for rel, text in files.items():
            p = os.path.join(root, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, 'w', encoding='utf-8').write(text)
        return root

    def expect(label, cond, detail=''):
        if not cond:
            fails.append(f'{label}{": " + detail if detail else ""}')

    r = app('clean', {'store/sheet_config.py': CLEAN,
                      'store/make_art.py': 'from sheet_config import CONFIG\n'})
    f, n = judge(r)
    expect('clean copy passes', not f, str(f))

    r = app('dirty', {'store/sheet_config.py': DIRTY,
                      'store/make_art.py': 'from sheet_config import CONFIG\n'})
    f, _ = judge(r)
    expect('free and price copy fails', len(f) >= 2, str(f))
    expect('the frame claim is named', any('frames[' in x for x in f), str(f))
    expect('the brand claim is named', any('brand' in x for x in f), str(f))

    # The pelvic case: the copy is dirty and nothing draws it, so it is a note
    # and not a red. The same app with one importer is a red again.
    r = app('orphan', {'store/sheet_config.py': DIRTY})
    f, n = judge(r)
    expect('an orphaned config is a note, not a red', not f, str(f))
    expect('the orphaned repo is named', any('orphaned' in x for x in n), str(n))
    r = app('orphan-with-reader', {
        'store/sheet_config.py': DIRTY,
        'store/compose.py': 'import sheet_config as S\nS.CONFIG\n'})
    f, _ = judge(r)
    expect('one reader is enough to make it red again', len(f) >= 2, str(f))

    r = app('quotes', {'store/sheet_config.py': QUOTES,
                       'store/make_art.py': 'from sheet_config import CONFIG\n'})
    f, n = judge(r)
    expect('quotations in an invoice app are not a price claim', not f, str(f))

    r = app('offer', {'store/sheet_config.py': OFFER,
                      'store/make_art.py': 'from sheet_config import CONFIG\n'})
    f, _ = judge(r)
    expect('a bare Arabic offer still fails', bool(f), str(f))

    r = app('frames-only', {'store/frames/01.png': ''})
    f, n = judge(r)
    expect('committed frames with no config are UNCHECKED, not red', not f, str(f))
    expect('the unchecked repo is named', any('UNCHECKED' in x for x in n), str(n))

    r = app('nothing', {'lib/main.dart': ''})
    f, n = judge(r)
    expect('a repo with no store set passes quietly', not f and any('no store set' in x for x in n), str(n))

    r = app('broken', {'store/sheet_config.py': BROKEN, 'store/frames/01.png': ''})
    f, n = judge(r)
    expect('a config that will not parse is UNCHECKED, not a crash',
           not f and any('UNCHECKED' in x for x in n), str(n))

    if fails:
        for x in fails:
            print(f'::error::price gate self-test failed: {x}')
        return 1
    print('price gate self-test: free and price copy fails, clean copy passes, quotations in an '
          'invoice app pass while a bare offer fails, an orphaned '
          'config is a note rather than a red, and a repo with frames and no readable config '
          'is named UNCHECKED')
    return 0


def main(argv):
    if '--selftest' in argv:
        return selftest()
    args = [a for a in argv if not a.startswith('-')]
    root = args[0] if args else '.'
    if not os.path.isdir(root):
        print(f'::error::price gate: {root} is not a directory')
        return 1
    fails, notes = judge(root)
    for n in notes:
        print(f'note: {n}')
        if n.startswith(('UNCHECKED', 'orphaned')):
            print(f'::notice::{n}')
    if not fails:
        if any(n.startswith('orphaned') for n in notes):
            print('price gate: the config is orphaned, so there is no copy here to judge')
            return 0
        if any(n.startswith('UNCHECKED') for n in notes):
            unchecked = [n for n in notes if n.startswith('UNCHECKED')][0]
            print(frame_paths.note_not_measurable(
                'price_gate', os.path.basename(os.path.abspath(root)),
                unchecked.split(':', 1)[1].split(' and no readable')[0].strip(),
                'reads the store set config to find the copy behind each frame, and this '
                'repo has none it can read'))
            return 0
        if any(n.startswith('no store set') for n in notes):
            print('price gate: no store set here, nothing to check')
            return 0
        print('price gate: no price and no free claim in the committed copy')
        return 0
    for x in fails:
        print(f'::error::{x}')
    print(f'price gate: {len(fails)} claim(s) that would fail review')
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
