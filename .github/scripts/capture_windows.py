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

Usage: capture_windows.py DIR [DIR...] [--app-package com.example.app]
Exit 0 when every judged frame shows the app, 1 when one does not.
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


def main(argv):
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

    failures = 0
    for d in args:
        if not os.path.isdir(d):
            continue
        dumps = sorted(f for f in os.listdir(d) if f.startswith('ui-') and f.endswith('.xml'))
        if not dumps:
            print('%s: no uiautomator dump, so no frame here can be judged - the lane that captured '
                  'it does not dump the hierarchy' % d)
            continue
        judged = 0
        for dump in dumps:
            stem = dump[len('ui-'):-len('.xml')]
            frames = sorted(f for f in os.listdir(d)
                            if f.endswith('.png') and (f.startswith(stem + '-') or f == stem + '.png'))
            if not frames:
                continue
            pkgs, err = packages_in(os.path.join(d, dump))
            if pkgs is None:
                print('UNREADABLE %s: %s' % (os.path.join(d, dump), err))
                failures += 1
                continue
            judged += 1
            if app is None:
                print('NOT JUDGED %s: no app package known' % frames[0])
                continue
            if app in pkgs:
                continue
            other = ', '.join(sorted(p for p in pkgs if p not in SYSTEM_HINTS)) or 'nothing'
            failures += 1
            print('NOT THE APP %s - the hierarchy at %s names %s, and not %s. A frame showing '
                  'another window is not a screenshot of the app: refuse it and re-shoot, do not '
                  'ship it.' % (frames[0], dump, other, app))
        print('%s: %d frame(s) judged against %s' % (d, judged, app or 'an unknown package'))
    if failures:
        print('::error::%d frame(s) show a window that is not the app. The usual causes are an ANR '
              'dialog, a permission prompt, a system overlay, or the launcher after the app died.'
              % failures)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
