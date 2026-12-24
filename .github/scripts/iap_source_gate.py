#!/usr/bin/env python3
"""An app may not carry a RevenueCat project id in source.

NOT the SDK key. The public SDK key in source is a supported pattern here: the
release lane's `key_in_build: true` exists for it, and 19 of the 84 public repos
carry one. A public key identifies the app to RevenueCat and grants nothing on
its own, so forbidding it would red a fifth of the fleet for doing what the
fleet's own workflow documents.

Why this exists: one app in this fleet shipped a paywall whose RevenueCat
project id (`proje50a87b8`) returns 404. The keys beside it belonged to nothing,
so the subscribe path could not complete a purchase - and nothing noticed,
because the screen looked finished. The rest of the fleet is safe by
construction: the public SDK key arrives from a build secret (RC_ANDROID_KEY /
RC_IOS_KEY) and the project is implied by the key, so there is no id in source
to go stale. This gate keeps it that way.

A purchase that fails in front of a user who has already decided to buy is worse
than a paywall that is obviously missing, and it is a refund and a rejection
risk in the same motion.

Usage:
  iap_source_gate.py <repo-dir>
  iap_source_gate.py --selftest

Exit 0 clean, 1 offence, 2 selftest failed.
"""
import os
import re
import sys
import tempfile

# A RevenueCat project id, wherever it is written.
PROJECT_ID = re.compile(r"['\"](proj[0-9a-f]{8})['\"]")
# A RevenueCat SDK key: appl_ / goog_ / amzn_ / rcapp_ public keys.
SDK_KEY = re.compile(r"['\"](appl_[A-Za-z0-9]{8,}|goog_[A-Za-z0-9]{8,}|amzn_[A-Za-z0-9]{8,})['\"]")

SKIP_DIRS = {'.git', 'build', '.dart_tool', 'ios/Pods', 'Pods', 'node_modules', '.symlinks'}


def dart_files(root):
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            if f.endswith('.dart'):
                yield os.path.join(dirpath, f)


def check(root):
    if not os.path.isdir(os.path.join(root, 'lib')):
        return None, 'no lib/, not measured'
    hits = []
    for path in dart_files(os.path.join(root, 'lib')):
        try:
            text = open(path, encoding='utf-8', errors='ignore').read()
        except OSError:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith('//'):
                continue
            if PROJECT_ID.search(line):
                hits.append((os.path.relpath(path, root), i, 'a RevenueCat project id'))
            # An SDK key is public by design and supported in source: no offence.
    return hits, None


def selftest():
    ok = True

    def expect(name, files, want_offence):
        nonlocal ok
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'lib', 'core'), exist_ok=True)
            for rel, body in files.items():
                with open(os.path.join(d, 'lib', rel), 'w', encoding='utf-8') as fh:
                    fh.write(body)
            hits, note = check(d)
            got = bool(hits)
            if got != want_offence:
                print(f'SELFTEST FAIL {name}: expected offence={want_offence}, got {got} ({hits}, {note})')
                ok = False
            else:
                print(f'SELFTEST ok {name}')

    expect('a project id in source', {'core/iap_config.dart': "class Iap {\n  static const String projectId = 'proje50a87b8';\n}\n"}, True)
    expect('a public SDK key in source is allowed', {'core/iap_config.dart': "class Iap {\n  static const String k = 'appl_iFFEOiGarNpbXMhPDvHOeiKpzgc';\n}\n"}, False)
    expect('a key read from the environment', {'core/iap_config.dart': "class Iap {\n  static const String k = String.fromEnvironment('RC_ANDROID_KEY');\n}\n"}, False)
    expect('a commented-out id is not an offence', {'core/iap_config.dart': "class Iap {\n  // was 'proje50a87b8' before the project was recreated\n}\n"}, False)
    expect('an entitlement id is not an offence', {'core/iap_config.dart': "class Iap {\n  static const String entitlementId = 'pro';\n}\n"}, False)
    expect('a product id is not an offence', {'core/iap_config.dart': "class Iap {\n  static const String weekly = 'resume.weekly';\n}\n"}, False)

    # The false-clean case: a repo with no lib/ must not read as passing.
    with tempfile.TemporaryDirectory() as d:
        hits, note = check(d)
        if hits is not None or note != 'no lib/, not measured':
            print(f'SELFTEST FAIL no lib/: expected a not-measured note, got {hits}, {note}')
            ok = False
        else:
            print('SELFTEST ok no lib/ is not measured, not clean')

    return 0 if ok else 2


def main():
    args = [a for a in sys.argv[1:] if a not in ('--mode=block', '--mode=audit')]
    if not args or '--selftest' in args:
        sys.exit(selftest())
    root = args[0]
    hits, note = check(root)
    if note:
        print(f'iap-source: {note}')
        sys.exit(0)
    if not hits:
        print('iap-source: no RevenueCat project id in source')
        sys.exit(0)
    for path, line, what in hits:
        print(f'::error file={path},line={line}::{path}:{line} carries {what} in source. The key arrives from the build secret (RC_ANDROID_KEY / RC_IOS_KEY) and the project is implied by the key; an id in source can rot into a 404 without anything noticing.')
    print(f'iap-source: {len(hits)} offence(s)')
    sys.exit(1)


if __name__ == '__main__':
    main()
