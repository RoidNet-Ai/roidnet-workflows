#!/usr/bin/env python3
"""Refuse an app that ships a question bank its manifest never declares.

An app's manifest lists its categories; the app reads the banks those categories
name. A json file sitting in assets/ that holds questions and is named by no
category and no line of the app is content in the APK that nobody can reach: it
ships, it costs size, and it is invisible from inside the app. Found on 22
December in uscivicsprep (classroom, electrical, math, plumbing, reading, safety,
structure, writing) and homeinspectionprep (classroom, math, reading, writing),
both carrying the template's sample banks beside their real ones.

What counts as a bank: a json file under assets/ whose items are objects with an
id and at least one of question, prompt, text, choices or answerIndex. A file is
declared when its stem is a category id in assets/**/manifest.json, or when the
app's lib/ names the file.

Usage:
    bank_manifest.py [ROOT]
    bank_manifest.py --selftest
"""
import glob, json, os, re, sys, tempfile

SKIP_DIRS = {'.git', 'build', '.dart_tool', 'Pods', '.gradle', 'node_modules',
             '.idea', '.vscode', 'ios', 'android'}

def load(path):
    try:
        with open(path, encoding='utf-8', errors='replace') as fh:
            return json.load(fh)
    except Exception:
        return None

def banks(path):
    data = load(path)
    if data is None:
        return False
    items = data if isinstance(data, list) else next(
        (v for v in data.values() if isinstance(v, list)), None)
    if not isinstance(items, list) or len(items) < 3:
        return False
    hits = 0
    for q in items:
        if not isinstance(q, dict) or not isinstance(q.get('id'), str):
            continue
        if any(k in q for k in ('question', 'prompt', 'text', 'choices', 'answerIndex')):
            hits += 1
    return hits >= 3

def lib_text(root):
    parts = []
    for dirpath, dirnames, filenames in os.walk(os.path.join(root, 'lib')):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for n in filenames:
            if n.endswith('.dart'):
                try:
                    parts.append(open(os.path.join(dirpath, n), encoding='utf-8', errors='replace').read())
                except OSError:
                    pass
    return '\n'.join(parts)

def scan(root):
    offenders, notes = [], []
    manifests = sorted(glob.glob(os.path.join(root, 'assets/**/manifest.json'), recursive=True))
    if not manifests:
        notes.append('no asset manifest, nothing to check')
        return offenders, notes
    declared = set()
    for m in manifests[:1]:
        data = load(m) or {}
        for c in (data.get('categories') or data.get('files') or []):
            cid = c.get('id') if isinstance(c, dict) else c
            if isinstance(cid, str):
                declared.add(cid)
    code = lib_text(root)
    present = 0
    for f in sorted(glob.glob(os.path.join(root, 'assets/**/*.json'), recursive=True)):
        stem = os.path.splitext(os.path.basename(f))[0]
        if stem in ('manifest',) or '/i18n/' in f or '/l10n/' in f:
            continue
        if not banks(f):
            continue
        present += 1
        if stem in declared:
            continue
        if stem in code or os.path.basename(f) in code:
            continue
        offenders.append((os.path.relpath(f, root), stem,
                          f"{stem}.json holds questions, is not a manifest category, and no line of lib/ names it"))
    notes.append(f'{present} bank file(s), {len(declared)} declared categor(ies)')
    return offenders, notes

# --- self-test -------------------------------------------------------------

BANK = json.dumps([{"id": "gv-001", "question": "q", "choices": ["a"], "answerIndex": 0},
                   {"id": "gv-002", "question": "q", "choices": ["a"], "answerIndex": 0},
                   {"id": "gv-003", "question": "q", "choices": ["a"], "answerIndex": 0}])
CLEAN = {
    'assets/questions/manifest.json': json.dumps({"categories": [{"id": "government"}]}),
    'assets/questions/government.json': BANK,
    'assets/questions/i18n/ar.json': json.dumps({"gv-001": {"q": "س"}}),
    'lib/main.dart': "void main() {}\n",
}
OFFENCE = {
    'assets/questions/manifest.json': json.dumps({"categories": [{"id": "government"}]}),
    'assets/questions/government.json': BANK,
    'assets/questions/classroom.json': BANK,
    'lib/main.dart': "void main() {}\n",
}
REFERENCED = {
    'assets/questions/manifest.json': json.dumps({"categories": [{"id": "government"}]}),
    'assets/questions/government.json': BANK,
    'assets/questions/exam.json': BANK,
    'lib/exam/loader.dart': "const p = 'assets/questions/exam.json';\n",
}

def build(base, files):
    for rel, text in files.items():
        p = os.path.join(base, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'w', encoding='utf-8').write(text)

def selftest():
    fails = []
    cases = [('clean', CLEAN, False), ('undeclared bank', OFFENCE, True),
             ('a bank lib/ names', REFERENCED, False)]
    for name, files, expect in cases:
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, 'a')
            build(root, files)
            off, _ = scan(root)
            if bool(off) != expect:
                fails.append(f'{name}: expected {"an offence" if expect else "clean"}, got {off}')
    if fails:
        for f in fails:
            print(f'::error::bank manifest check self-test failed: {f}')
        return 1
    print('bank manifest check self-test: an undeclared bank is caught, a declared one and a referenced one pass')
    return 0

def main(argv):
    if '--selftest' in argv:
        return selftest()
    args = [a for a in argv if not a.startswith('-')]
    root = args[0] if args else '.'
    offenders, notes = scan(root)
    for n in notes:
        print(f'note: {n}')
    if not offenders:
        print('bank manifest: clean')
        return 0
    for rel, stem, msg in offenders:
        print(f'::warning file={rel}::{msg}')
    print(f'bank manifest: {len(offenders)} undeclared bank file(s)')
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
