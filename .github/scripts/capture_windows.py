"""Refuse a capture frame whose screen is not the app's.

A frame can be the wrong screen without being a duplicate or a flat colour: an ANR dialog, a
permission prompt, a low-battery overlay, a system update banner, or the launcher itself. On
walkingplan one ANR produced four symptoms - five byte-identical pairs, an Arabic set identical to
its English twin, and a document blaming the Arabic pass for losing the app after the disclaimer -
and the repo's own check passed every frame because it only refused identical files, flat frames
and wrong ratios. A check built from the failures you have already seen will not catch the failure
you have not.

The uiautomator dump already carries the answer: every node names its package. A frame whose dump
contains no node belonging to the app is not a screenshot of the app, whatever it looks like.

A lane that captures without dumping cannot be judged, and that is not a pass. A frame with no dump
beside it is UNVERIFIED, and UNVERIFIED fails the run: a note printed on every run is the same shape as
a witness that fails inside a try - it prints, nobody reads it, and a lane that quietly stops dumping
keeps shipping frames nobody judged. The two counts are reported separately, because "this art is
wrong" and "this art cannot be checked" are different problems with different fixes.

Two lanes produce captures and each leaves its own evidence. An emulator lane dumps the
uiautomator hierarchy beside the frame (ui-<stem>.xml) and the dump must name the app package.
A widget-test lane has no window to dump: the frame is rasterised in-process from the app's own
widget tree, so an ANR or the launcher cannot be in it, and demanding a uiautomator dump from it
refuses every correct set the fleet shoots - the census found the fleet captures through Dart
testWidgets harnesses, zakatcalculator's 198 frames among them. That lane's evidence is the tree
dump the harness writes at shot time beside the frame (tree-<stem>.txt): the frame it belongs to,
the app root widget it found in the tree, the route, whether an ErrorWidget was present, and the
visible words the tree carried. The gate judges that evidence - frame name matches, root present,
no error widget, real words on the screen - which a reviewer can hold against the picture. A
frame with neither dump is still UNVERIFIED and still fails: the lane changed, the standard did
not.

Usage: capture_windows.py DIR [DIR...] [--app-package com.example.app]
Exit 0 when every frame was judged and shows the app, 1 when one does not, 1 when one could not be
judged. capture_windows.py --selftest proves both lanes and their refusals on synthetic dumps.
"""

import os
import re
import sys
from xml.etree import ElementTree

# Windows that legitimately sit over an app without replacing it. They are not the app, but a frame
# that also contains app nodes is still the app's screen, and the rule above already accepts it.
SYSTEM_HINTS = ('com.android.systemui', 'com.google.android.inputmethod', 'com.android.inputmethod')


def app_package_from_repo(root='.'):
    """The applicationId or namespace the Android build declares, if it declares one."""
    for path in ('android/app/build.gradle.kts', 'android/app/build.gradle'):
        full = os.path.join(root, path)
        if not os.path.isfile(full):
            continue
        text = open(full, encoding='utf-8', errors='replace').read()
        for pattern in (r'applicationId\s*=?\s*"([^"]+)"', r'namespace\s*=?\s*"([^"]+)"'):
            m = re.search(pattern, text)
            if m:
                return m.group(1), path
    return None, None


def packages_in(dump):
    try:
        tree = ElementTree.parse(dump)
    except Exception as exc:
        return None, str(exc)
    seen = set()
    for node in tree.iter('node'):
        pkg = node.get('package')
        if pkg:
            seen.add(pkg)
    return seen, None


def tree_evidence(path, frame):
    """Why a widget-lane tree dump does not judge its frame, or None when it does.

    The dump is written by the harness in the same breath as the PNG, from the
    tree it rasterised: frame, root, route, error-widget, then one text line
    per visible string. Judging it means the frame it names is this frame, the
    app root was in the tree, no ErrorWidget stood in for a screen, and the
    screen carried words - a blank or error frame fails here even though no
    window ever existed to dump.
    """
    try:
        lines = open(path, encoding='utf-8').read().splitlines()
    except Exception as exc:
        return 'the tree dump will not read (%s)' % exc
    fields = {}
    texts = []
    for line in lines:
        key, sep, value = line.partition(': ')
        if not sep:
            continue
        if key == 'text':
            if value.strip():
                texts.append(value.strip())
        else:
            fields[key] = value.strip()
    if fields.get('frame') != frame:
        return 'the tree dump names %s, not %s' % (fields.get('frame') or 'no frame', frame)
    if not fields.get('root'):
        return 'the tree dump found no app root widget in the tree it shot'
    if fields.get('error-widget') != 'absent':
        return 'the tree dump reports error-widget: %s' % (
            fields.get('error-widget') or 'unreported')
    if len(set(texts)) < 3:
        return 'the tree dump carries %d distinct visible text line(s); a store ' \
               'screen with almost no words is a blank or a splash, not the app' % len(set(texts))
    return None


def main(argv):
    if '--selftest' in argv:
        return selftest()
    args = [a for a in argv if not a.startswith('--')]
    app = None
    for a in argv:
        if a.startswith('--app-package='):
            app = a.split('=', 1)[1]
    if not args:
        sys.exit('usage: capture_windows.py DIR [DIR...] [--app-package=com.example.app]')
    if app is None:
        app, where = app_package_from_repo('.')
        if app:
            print('app package %s (from %s)' % (app, where))

    refused = 0
    unverified = 0
    for d in args:
        if not os.path.isdir(d):
            continue
        frames = sorted(f for f in os.listdir(d) if f.lower().endswith('.png'))
        if not frames:
            print('%s: no frames, nothing to judge' % d)
            continue
        # Every frame judged once, by whichever evidence its lane left. The
        # old shape judged dumps, so a directory holding one dump and ninety
        # frames reported one judged and said nothing about the ninety.
        dumps = {}
        for f in os.listdir(d):
            if f.startswith('ui-') and f.endswith('.xml'):
                dumps[f[len('ui-'):-len('.xml')]] = os.path.join(d, f)
        judged = 0
        for frame in frames:
            stem = frame[:-len('.png')]
            dump = next((path for key, path in dumps.items()
                         if stem == key or stem.startswith(key + '-')), None)
            if dump is not None:
                pkgs, err = packages_in(dump)
                if pkgs is None:
                    print('UNVERIFIED %s - the dump will not parse (%s), so this frame '
                          'was not judged' % (frame, err))
                    unverified += 1
                    continue
                if app is None:
                    print('UNVERIFIED %s - no app package known, so this frame was not '
                          'judged' % frame)
                    unverified += 1
                    continue
                judged += 1
                if app in pkgs:
                    continue
                other = ', '.join(sorted(p for p in pkgs if p not in SYSTEM_HINTS)) or 'nothing'
                refused += 1
                print('NOT THE APP %s - the hierarchy at %s names %s, and not %s. A frame '
                      'showing another window is not a screenshot of the app: refuse it and '
                      're-shoot, do not ship it.' % (frame, os.path.basename(dump), other, app))
                continue
            tree = os.path.join(d, 'tree-%s.txt' % stem)
            if os.path.isfile(tree):
                why = tree_evidence(tree, frame)
                if why is None:
                    judged += 1
                else:
                    refused += 1
                    print('NOT THE APP %s - %s. Refuse it and re-shoot, do not ship it.'
                          % (frame, why))
                continue
            unverified += 1
            print('UNVERIFIED %s - no uiautomator dump and no tree dump beside it, so it '
                  'was not judged. A frame nobody could check is not a frame that passed.'
                  % frame)
        print('%s: %d of %d frame(s) judged' % (d, judged, len(frames)))
    print('windows: %d refused, %d unverified' % (refused, unverified))
    if refused:
        print('::error::%d frame(s) do not show the app. On an emulator lane the usual causes '
              'are an ANR dialog, a permission prompt, a system overlay, or the launcher after '
              'the app died; on a widget lane, an error widget, a blank screen, or a dump '
              'written for another frame.' % refused)
    if unverified:
        print('::error::%d frame(s) could not be judged because the lane left no evidence '
              'beside them: an emulator lane dumps ui-<stem>.xml, a widget lane writes '
              'tree-<stem>.txt at shot time. Capture with evidence, or this check cannot say '
              'anything about the art.' % unverified)
    return 1 if (refused or unverified) else 0


def _dump_xml(package):
    return ('<hierarchy><node package="%s"><node package="com.android.systemui"/>'
            '</node></hierarchy>' % package)


def _tree(frame, root='ZakatApp', error='absent', texts=('Zakat', 'Cash', 'Bank')):
    lines = ['frame: %s' % frame, 'root: %s' % root, 'route: /home',
             'error-widget: %s' % error]
    lines += ['text: %s' % t for t in texts]
    return '\n'.join(lines) + '\n'


def selftest():
    """Prove both lanes pass on real evidence and fail without it."""
    import contextlib
    import io
    import shutil
    import tempfile

    app = 'com.roidnet.zakatcalculator'
    # (label, {filename: content}, want exit, want substring)
    cases = [
        ('emulator dump naming the app passes',
         {'en_calc.png': '', 'ui-en_calc.xml': _dump_xml(app)}, 0, '1 of 1'),
        ('emulator dump naming another window fails',
         {'en_calc.png': '', 'ui-en_calc.xml': _dump_xml('com.android.launcher3')},
         1, 'NOT THE APP'),
        ('tree dump from the widget lane passes',
         {'ipad_en_calc.png': '', 'tree-ipad_en_calc.txt': _tree('ipad_en_calc.png')},
         0, '1 of 1'),
        ('tree dump for another frame fails',
         {'ipad_en_calc.png': '', 'tree-ipad_en_calc.txt': _tree('ipad_ar_calc.png')},
         1, 'NOT THE APP'),
        ('tree dump with an error widget fails',
         {'en_calc.png': '', 'tree-en_calc.txt': _tree('en_calc.png', error='present')},
         1, 'error-widget'),
        ('tree dump with no app root fails',
         {'en_calc.png': '', 'tree-en_calc.txt': _tree('en_calc.png', root='')},
         1, 'no app root'),
        ('tree dump with almost no words fails',
         {'en_calc.png': '', 'tree-en_calc.txt': _tree('en_calc.png', texts=('Zakat',))},
         1, 'almost no words'),
        ('a frame with no evidence still fails',
         {'en_calc.png': ''}, 1, 'UNVERIFIED'),
        ('one judged frame does not cover its neighbour',
         {'en_calc.png': '', 'en_fitr.png': '',
          'tree-en_calc.txt': _tree('en_calc.png')}, 1, '1 of 2'),
    ]
    bad = 0
    for label, files, want_exit, want_text in cases:
        d = tempfile.mkdtemp(prefix='capture_windows_selftest_')
        try:
            for name, content in files.items():
                with open(os.path.join(d, name), 'w', encoding='utf-8') as fh:
                    fh.write(content)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                got_exit = main([d, '--app-package=' + app])
            out = buf.getvalue()
        finally:
            shutil.rmtree(d, ignore_errors=True)
        ok = got_exit == want_exit and want_text in out
        bad += not ok
        print('%s %s: want exit %d with %s, got exit %d'
              % ('ok  ' if ok else 'FAIL', label, want_exit, want_text, got_exit))
        if not ok:
            print(out)
    print('FAILED' if bad else 'all cases behave')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
