#!/usr/bin/env python3
"""Fail when the art manifest template cannot pass analyze.

The first adoption of this template (cdlprep, 26 December) red on four duplicate
imports: the header block's imports and a second block pasted after them. The
two art tests passed; the analyze gate is fatal on warnings, so the repo saw a
red and the honest reading of that red was "the shared check is broken".

Nothing in the repo that copies this file can catch that before it copies it, so
this runs where the template lives.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, 'art_manifest_test.dart')
BANK = os.path.join(HERE, 'art_bank.dart')


def main():
    bad = []
    for path in (TEMPLATE, BANK):
        text = open(path, encoding='utf-8').read()
        imports = [l.strip() for l in text.splitlines() if l.strip().startswith('import ')]
        dupes = sorted({i for i in imports if imports.count(i) > 1})
        if dupes:
            bad.append('%s: duplicate import(s): %s' % (os.path.basename(path), ', '.join(dupes)))
        if 'art_manifest_test.dart' in path and "import 'art_bank.dart';" not in imports:
            bad.append('the template does not import art_bank.dart, so bankCount would '
                       'not resolve in any repo that copies it')
    for b in bad:
        print('TEMPLATE: ' + b)
    print('art manifest template: %d file(s) checked, %d problem(s)' % (2, len(bad)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
