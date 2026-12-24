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

Usage: capture_windows.py DIR [DIR...] [--app-package com.example.app]
Exit 0 when every frame was judged and shows the app, 1 when one does not, 1 when one could not be
judged.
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

    refused = 0
    unverified = 0
    for d in args:
        if not os.path.isdir(d):
            continue
        dumps = sorted(f for f in os.listdir(d) if f.startswith('ui-') and f.endswith('.xml'))
        if not dumps:
            frames = sorted(f for f in os.listdir(d) if f.endswith('.png'))
            if not frames:
                print('%s: no frames, nothing to judge' % d)
                continue
            unverified += len(frames)
            print('UNVERIFIED %s - no uiautomator dump beside %d frame(s), so none of them was '
                  'judged. A frame nobody could check is not a frame that passed.' % (d, len(frames)))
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
                print('UNVERIFIED %s - the dump will not parse (%s), so %s was not judged'
                      % (frames[0], err, frames[0]))
                unverified += 1
                continue
            judged += 1
            if app is None:
                print('UNVERIFIED %s - no app package known, so this frame was not judged'
                      % frames[0])
                unverified += 1
                continue
            if app in pkgs:
                continue
            other = ', '.join(sorted(p for p in pkgs if p not in SYSTEM_HINTS)) or 'nothing'
            refused += 1
            print('NOT THE APP %s - the hierarchy at %s names %s, and not %s. A frame showing '
                  'another window is not a screenshot of the app: refuse it and re-shoot, do not '
                  'ship it.' % (frames[0], dump, other, app))
        print('%s: %d frame(s) judged against %s' % (d, judged, app or 'an unknown package'))
    print('windows: %d refused, %d unverified' % (refused, unverified))
    if refused:
        print('::error::%d frame(s) show a window that is not the app. The usual causes are an ANR '
              'dialog, a permission prompt, a system overlay, or the launcher after the app died.'
              % refused)
    if unverified:
        print('::error::%d frame(s) could not be judged because the lane did not dump the hierarchy '
              'beside them. Capture with a dump, or this check cannot say anything about the art.'
              % unverified)
    return 1 if (refused or unverified) else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
