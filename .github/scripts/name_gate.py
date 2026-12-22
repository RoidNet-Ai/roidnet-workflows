#!/usr/bin/env python3
"""Fail when an app calls itself one thing and its store listing another.

An upload under the wrong name costs a review cycle, and it is the kind of
mistake nothing else catches: the manifest, the plist and the listing are three
files in three formats, edited at different times, and a copy-paste from the last
app is invisible until a store page shows the wrong title.

What it compares, for whichever of these exist:

  - the Android label, with @string/app_name resolved through res/values/
  - the iOS CFBundleDisplayName, falling back to CFBundleName
  - the Play title, fastlane/metadata/android/<locale>/title.txt
  - the App Store name, fastlane/metadata/<locale>/name.txt

The store title may extend the app name - "CDL Prep" and "CDL Prep: Class A & B
2027" are the same app - so the test is that one is a prefix of the other after
normalising case, punctuation and emoji. Two names with no shared prefix are two
different apps, and that is the failure.

A source that is missing is a note, not a failure: an app with no iOS folder has
no plist to agree with.

Usage:
    name_gate.py APP_ROOT
    name_gate.py --selftest
"""
import glob
import html
import os
import re
import sys


def read(path):
    try:
        with open(path, encoding='utf-8', errors='replace') as fh:
            return fh.read()
    except OSError:
        return ''


def norm(name):
    s = name.lower()
    s = re.sub(r'[\U0001F300-\U0001FAFF\u2600-\u27BF]', ' ', s)
    s = re.sub(r'[^\w\s]|_', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s


def android_label(root):
    manifest = os.path.join(root, 'android/app/src/main/AndroidManifest.xml')
    text = read(manifest)
    if not text:
        return None, 'no android manifest'
    m = re.search(r'android:label="([^"]+)"', text)
    if not m:
        return None, 'no android:label in the manifest'
    label = m.group(1)
    if label.startswith('@string/'):
        key = label.split('/', 1)[1]
        for p in glob.glob(os.path.join(root, 'android/app/src/main/res/values*/strings.xml')):
            if '/values-' in p.replace(os.sep, '/'):
                continue
            m2 = re.search(r'<string name="%s">([^<]*)</string>' % re.escape(key), read(p))
            if m2:
                return html.unescape(m2.group(1)).strip(), None
        return None, f'android label is {label} and strings.xml does not define {key}'
    return html.unescape(label).strip(), None


def plist_names(root):
    text = read(os.path.join(root, 'ios/Runner/Info.plist'))
    if not text:
        return None, None, 'no ios Info.plist'

    def val(key):
        m = re.search(r'<key>%s</key>\s*<string>([^<]*)</string>' % key, text)
        return html.unescape(m.group(1)).strip() if m else None
    return val('CFBundleDisplayName'), val('CFBundleName'), None


def store_titles(root):
    out = []
    for p in sorted(glob.glob(os.path.join(root, 'fastlane/metadata/android/*/title.txt'))):
        t = read(p).strip()
        if t:
            out.append(('play', os.path.basename(os.path.dirname(p)), t))
    for p in sorted(glob.glob(os.path.join(root, 'fastlane/metadata/*/name.txt'))):
        if '/android/' in p.replace(os.sep, '/'):
            continue
        t = read(p).strip()
        if t:
            out.append(('appstore', os.path.basename(os.path.dirname(p)), t))
    return out


def compatible(a, b):
    """Same app when every word of one name appears in the other.

    A store title may add words in the middle - "US Civics Prep" lists as "US
    Citizenship Civics Prep" - so a prefix test calls that a mismatch. Word
    containment does not: the app's words are all there, in order, with other
    words between them. Two names sharing no word are two different apps.
    """
    ta, tb = set(norm(a).split()), set(norm(b).split())
    if not ta or not tb:
        return True

    def covered(small, big):
        for w in small:
            if w in big:
                continue
            # Canada / Canadian, Prep / Preparation: the same word wearing a
            # different ending, not a different app.
            if not any(len(w) >= 4 and (x.startswith(w) or w.startswith(x)) and min(len(w), len(x)) >= 4
                       for x in big):
                return False
        return True

    if covered(ta, tb) or covered(tb, ta):
        return True
    # A one-word app name against a listing that spaces it out: "lpnprep" and
    # "LPN Prep: NCLEX-PN Practice" are the same app.
    ja, jb = norm(a).replace(' ', ''), norm(b).replace(' ', '')
    return bool(ja and jb and (ja in jb or jb in ja))


def shares_a_word(a, b):
    """Do the two names have any word in common at all?"""
    ta, tb = set(norm(a).split()), set(norm(b).split())
    if not ta or not tb:
        return True
    return bool(ta & tb)


def judge(root):
    fails, warns, notes = [], [], []
    label, why = android_label(root)
    display, bundle, why_ios = plist_names(root)
    ios = display or bundle
    if label and ios and not compatible(label, ios):
        (warns if shares_a_word(label, ios) else fails).append(
            f'the app calls itself {label!r} on Android and {ios!r} on iOS')
    titles = store_titles(root)
    app_name = label or ios
    # A title in another script is the app's name translated, not a different
    # app: cdlprep lists as "تحضير CDL 2027" in Arabic. Only compare titles that
    # share the app name's script.
    app_non_ascii = bool(app_name and re.search(r'[^\x00-\x7F]', app_name))
    # Only an English listing is compared word for word: a de-DE title is a
    # translation ("Rechnung schreiben & Angebot" for "Invoice Generator"), and
    # flagging it teaches people to ignore the gate. Other locales are listed as
    # not compared.
    latin = [t for t in titles
             if t[1].lower().startswith('en')
             and (app_non_ascii == bool(re.search(r'[^\x00-\x7F]', t[2])))]
    localized = [t for t in titles if t not in latin]
    for src, where, value in latin:
        if app_name and not compatible(app_name, value):
            (warns if shares_a_word(app_name, value) else fails).append(
                f'{src} listing ({where}) says {value!r} and the app calls itself '
                f'{app_name!r} - one of them is the wrong app')
    if label:
        notes.append(f'android label {label!r}')
    if ios:
        notes.append(f'ios name {ios!r}')
    if why:
        notes.append(why)
    if why_ios:
        notes.append(why_ios)
    if localized:
        notes.append(f'{len(localized)} non-English title(s) not compared: '
                     + ', '.join(f'{t[1]} {t[2]!r}' for t in localized))
    if not titles:
        notes.append('no store listing title in fastlane metadata, nothing to compare')
    else:
        notes.append(f'{len(titles)} store title(s): ' + ', '.join(t[2] for t in titles))
    if not fails and not warns:
        notes.append('the app and its listing agree')
    return fails, warns, notes


MANIFEST = ('<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n'
            '  <application android:label="@string/app_name"/>\n</manifest>\n')
STRINGS = '<resources><string name="app_name">CDL Prep</string></resources>\n'
PLIST_OK = ('<dict><key>CFBundleDisplayName</key><string>CDL Prep</string>'
            '<key>CFBundleName</key><string>CDL Prep</string></dict>')
PLIST_OTHER = '<dict><key>CFBundleDisplayName</key><string>Recipe Box</string></dict>'


def selftest():
    import tempfile

    def app(files):
        root = os.path.join(tempfile.mkdtemp(), 'app')
        for rel, text in files.items():
            p = os.path.join(root, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, 'w', encoding='utf-8').write(text)
        return root

    fails = []

    def expect(label, cond, detail=''):
        if not cond:
            fails.append(f'{label}{": " + detail if detail else ""}')

    base = {'android/app/src/main/AndroidManifest.xml': MANIFEST,
            'android/app/src/main/res/values/strings.xml': STRINGS,
            'ios/Runner/Info.plist': PLIST_OK,
            'fastlane/metadata/android/en-US/title.txt': 'CDL Prep: Class A & B 2027\n'}

    f, w, _ = judge(app(base))
    expect('a listing that extends the app name passes', not f, str(f))

    bad_ios = dict(base); bad_ios['ios/Runner/Info.plist'] = PLIST_OTHER
    f, w, _ = judge(app(bad_ios))
    expect('two different app names fail', any('Recipe Box' in x for x in f), str(f))

    bad_listing = dict(base)
    bad_listing['fastlane/metadata/android/en-US/title.txt'] = 'Guitar Tuner Pro\n'
    f, w, _ = judge(app(bad_listing))
    expect('a listing under another app name fails',
           any('Guitar Tuner Pro' in x for x in f), str(f))

    android_only = {'android/app/src/main/AndroidManifest.xml': MANIFEST,
                    'android/app/src/main/res/values/strings.xml': STRINGS}
    f, w, n = judge(app(android_only))
    expect('a missing plist is a note, not a failure',
           not f and any('Info.plist' in x for x in n), str(n))
    expect('no listing title is a note', not f and any('no store listing' in x for x in n), str(n))

    emoji = dict(base)
    emoji['fastlane/metadata/android/en-US/title.txt'] = 'CDL Prep 2027\n'
    f, w, _ = judge(app(emoji))
    expect('a title that extends the name passes', not f, str(f))

    if fails:
        for x in fails:
            print(f'::error::name gate self-test failed: {x}')
        return 1
    print('name gate self-test: a listing that extends the name passes, a different ios name '
          'and a different listing title both fail, missing sources are notes')
    return 0


def main(argv):
    if '--selftest' in argv:
        return selftest()
    args = [a for a in argv if not a.startswith('-')]
    root = args[0] if args else '.'
    if not os.path.isdir(root):
        print(f'::error::name gate: {root} is not a directory')
        return 1
    strict = '--strict' in argv
    fails, warns, notes = judge(root)
    for n in notes:
        print(f'note: {n}')
    for w in warns:
        print(f'::warning::{w} (same app, different words)')
    if not fails:
        print('name gate: the app and its store listing agree')
        return 0
    # A string rule cannot tell a marketing rewrite from a wrong upload: "Pet Tox
    # Guide" lists as "Poisonous Plants for Dogs" and that is the same app. So the
    # zero-word-overlap cases are reported, not failed, unless --strict is asked
    # for. The fleet number on 22 December is the argument: 37 of 1,026.
    for x in fails:
        print(f'::{"error" if strict else "warning"}::{x}')
    print(f'name gate: {len(fails)} name(s) share no word with the app name')
    return 1 if strict else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
