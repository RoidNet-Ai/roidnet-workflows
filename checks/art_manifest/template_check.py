#!/usr/bin/env python3
"""Fail when the art manifest template cannot be adopted as it stands.

The template is one file that every app repo copies, so a defect in it is a
defect in every repo that copies it. The first adoption of the two-file version
(cdlprep, 26 December) red on four duplicate imports: the two art tests passed,
the analyze gate is fatal on warnings, and the honest reading of that red was
"the shared check is broken". Nothing in the repo that copies the file can catch
that before it copies it, so this runs where the template lives.

    python3 checks/art_manifest/template_check.py            # check the template
    python3 checks/art_manifest/template_check.py --selftest # prove the checks fire

What it refuses:

  - a duplicate import, or a missing one, so the first adopter cannot red on it
  - anything but exactly one `const String artBank = ...` line: an adopter has to
    be able to see which line is theirs
  - a `writeAs` call outside `_write`, or a `_write` that no longer refuses a path
    inside the repo it is checking. A check that can rewrite shipped art is the
    defect it was written to catch
  - the not-writing test missing

`--selftest` breaks a copy of the template four ways and fails if any break goes
unnoticed, and checks that the untouched copy passes: a checker that has been
blunted reports the template clean, which is the failure mode this whole file is
about.
"""
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, 'art_manifest_test.dart')

REQUIRED_IMPORTS = (
    "import 'dart:convert';",
    "import 'dart:io';",
    "import 'dart:typed_data';",
    "import 'package:flutter_test/flutter_test.dart';",
)
NOT_WRITING_TEST = "this file does not write the art it reads"


def problems(text):
    bad = []
    lines = text.splitlines()
    imports = [l.strip() for l in lines if l.strip().startswith('import ')]
    for want in REQUIRED_IMPORTS:
        if want not in imports:
            bad.append('missing import: %s' % want)
    for dupe in sorted({i for i in imports if imports.count(i) > 1}):
        bad.append('duplicate import: %s' % dupe)
    if any('art_bank.dart' in i for i in imports):
        bad.append('imports art_bank.dart: the template is one file, and a second '
                   'file is the thing this replaced')

    one_line = [l for l in lines if re.match(r'^const String artBank = ', l)]
    if len(one_line) != 1:
        bad.append('expected exactly one `const String artBank = ...` line, found %d'
                   % len(one_line))

    writes = [i for i, l in enumerate(lines) if re.search(r'\.writeAs\w*\(', l)]
    if len(writes) != 1:
        bad.append('expected exactly one writeAs call (inside _write), found %d'
                   % len(writes))
    else:
        start = next((i for i, l in enumerate(lines) if re.match(r'^void _write\(', l)), None)
        end = None
        if start is not None:
            for j in range(start + 1, len(lines)):
                if lines[j] == '}':
                    end = j
                    break
        if start is None or end is None or not (start < writes[0] < end):
            bad.append('the writeAs call is not inside _write, so nothing stops a '
                       'green run from rewriting shipped art')

    if 'void _write(' in text:
        start = next(i for i, l in enumerate(lines) if re.match(r'^void _write\(', l))
        body = '\n'.join(lines[start:start + 20])
        if 'Directory.current' not in body or 'target == repo' not in body:
            bad.append('_write no longer refuses a path inside the repo it checks')
    else:
        bad.append('_write is gone: the template has no single guarded writer')

    if NOT_WRITING_TEST not in text:
        bad.append('the not-writing test is gone: nothing would notice a test that '
                   'rewrites the art it reads')
    if '_stamp(Directory.current)' not in text:
        bad.append('the size and mtime stamp of the shipping graphics is gone')
    return bad


def run(path):
    return problems(open(path, encoding='utf-8').read())


def selftest():
    text = open(TEMPLATE, encoding='utf-8').read()
    failures = []
    cases = [
        ('the untouched template passes', text, False),
        ('a duplicate import fires',
         text.replace("import 'dart:io';", "import 'dart:io';\nimport 'dart:io';", 1), True),
        ('a second artBank line fires',
         text.replace("const String artBank = 'none';",
                      "const String artBank = 'none';\nconst String artBank = 'x';", 1), True),
        ('a write outside _write fires',
         text.replace('void main() {', 'void _sneak() { File(\'a\').writeAsStringSync(\'x\'); }\n\nvoid main() {', 1), True),
        ('a _write that no longer refuses the repo fires',
         text.replace('if (target == repo || target.startsWith(\'$repo/\')) {',
                      'if (false) {', 1), True),
        ('a missing not-writing test fires',
         text.replace("test('this file does not write the art it reads'", "test('x'", 1), True),
    ]
    for name, mutated, want in cases:
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, 'art_manifest_test.dart')
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(mutated)
        found = run(path)
        shutil.rmtree(tmp)
        if bool(found) != want:
            failures.append('%s: expected %s, got %s'
                            % (name, 'a problem' if want else 'no problem',
                               found if found else 'no problem'))
        print('%-50s %s' % (name, 'ok' if bool(found) == want else 'MISSED'))
    for f in failures:
        print('SELFTEST: ' + f)
    return 1 if failures else 0


def main():
    if '--selftest' in sys.argv:
        return selftest()
    found = run(TEMPLATE)
    for f in found:
        print('TEMPLATE: ' + f)
    print('art manifest template: 1 file checked, %d problem(s)' % len(found))
    return 1 if found else 0


if __name__ == '__main__':
    sys.exit(main())
