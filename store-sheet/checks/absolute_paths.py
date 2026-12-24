#!/usr/bin/env python3
"""Fail a build whose art scripts read paths outside the repo.

The defect this exists for: nine store compositors named an absolute path on the
machine that ran them - /usr/share/fonts/truetype/noto/NotoSans-Bold.ttf,
/tmp/storeshots, /tmp/interx/InterVariable.ttf - so the frames could only be
rebuilt on that machine, by someone who still had those files. The art then ages
silently, and the next person concludes the repo cannot reproduce it.

A path under the repo, or one built from __file__, is fine. A path that starts at
/usr, /tmp, /home, /opt, /var, /etc, /mnt or /media is not: the repo does not
hold it, so it is not reproducible by definition.

Usage:
    absolute_paths.py APP_ROOT
    absolute_paths.py --selftest
"""
import glob
import os
import re
import sys

# Where a literal absolute path may legitimately point on a CI runner: the
# toolchain's own directories, which the runner provides and the build does not
# read art from. Everything else is a machine dependency.
ALLOWED = ('/usr/lib/', '/usr/local/lib/', '/opt/hostedtoolcache/', '/proc/self/')
BAD_ROOTS = ('/usr/', '/tmp/', '/home/', '/opt/', '/var/', '/etc/', '/mnt/', '/media/', '/root/')
SCAN = ('*.py', '*.dart', '*.sh', '*.js', '*.mjs', '*.ts')
SKIP_DIRS = ('.git', 'build', '.dart_tool', 'node_modules', 'Pods', '.gradle')

LITERAL = re.compile(r"""(['"])(/[^'"\n]{2,})\1""")


def candidates(root):
    for pat in SCAN:
        for path in glob.glob(os.path.join(root, '**', pat), recursive=True):
            rel = os.path.relpath(path, root)
            if any(f'{os.sep}{d}{os.sep}' in f'{os.sep}{rel}' for d in SKIP_DIRS):
                continue
            yield path, rel


def scan(root):
    """Return [(rel, line_no, path)] for every absolute path outside the repo."""
    hits = []
    root_abs = os.path.abspath(root)
    for path, rel in candidates(root):
        try:
            text = open(path, encoding='utf-8', errors='ignore').read()
        except OSError:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            for _, lit in LITERAL.findall(line):
                if not lit.startswith(BAD_ROOTS):
                    continue
                if lit.startswith(ALLOWED):
                    continue
                # a path that happens to be inside this checkout is the repo's own
                if lit.startswith(root_abs):
                    continue
                hits.append((rel, i, lit))
    return hits


def selftest():
    import tempfile
    fails = []

    def repo(files):
        root = tempfile.mkdtemp()
        for rel, text in files.items():
            p = os.path.join(root, rel)
            os.makedirs(os.path.dirname(p) or root, exist_ok=True)
            open(p, 'w', encoding='utf-8').write(text)
        return root

    def expect(label, cond, detail=''):
        if not cond:
            fails.append(f'{label}{": " + detail if detail else ""}')

    r = repo({'store/make.py': "FONT = '/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf'\n"})
    h = scan(r)
    expect('a system font is a hit', len(h) == 1, str(h))
    expect('the line is named', h and h[0][1] == 1, str(h))

    r = repo({'store/make.py': "SHOTS = '/tmp/storeshots'\n"})
    expect('a scratch capture dir is a hit', len(scan(r)) == 1)

    r = repo({'store/make.py': "FONT = os.path.join(ROOT, 'assets/fonts/Inter.ttf')\n"
                               "HERE = os.path.dirname(os.path.abspath(__file__))\n"})
    expect('a path built from the repo is not a hit', not scan(r), str(scan(r)))

    r = repo({'store/make.py': "OTF = '/usr/lib/jvm/fonts/x.ttf'\n"})
    expect('a toolchain lib path is allowed', not scan(r))

    r = repo({'lib/a.dart': "const p = '/home/runner/work/x';\n"})
    expect('a dart literal is scanned too', len(scan(r)) == 1)

    r = repo({'store/make.py': "URL = 'https://example.com/a/b'\n"})
    expect('a url is not a path', not scan(r))

    r = repo({'.git/hooks/x.py': "P = '/usr/share/x'\n"})
    expect('git internals are skipped', not scan(r))

    if fails:
        for x in fails:
            print(f'::error::absolute path gate self-test failed: {x}')
        return 1
    print('absolute path gate self-test: system and scratch paths are hits, repo-relative '
          'paths and toolchain libs are not, dart is scanned, urls and .git are not')
    return 0


def main(argv):
    if '--selftest' in argv:
        return selftest()
    args = [a for a in argv if not a.startswith('-')]
    root = args[0] if args else '.'
    if not os.path.isdir(root):
        print(f'::error::absolute path gate: {root} is not a directory')
        return 1
    hits = scan(root)
    if not hits:
        print('absolute path gate: every path in the drawing code is inside the repo')
        return 0
    for rel, line, lit in hits:
        print(f'::error::{rel}:{line}: {lit} is outside the repo, so a frame built from it '
              f'cannot be rebuilt here. Hold the file in the repo, or build the path from __file__.')
    print(f'absolute path gate: {len(hits)} path(s) the repo does not hold')
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
