"""Every S.t('...') in lib/ must exist in every locale table and be non-empty.

A key that is missing falls back to an empty string at runtime, so the screen
loses words instead of showing a wrong one. That is invisible to a check that
compares the table against itself, so this compares the code against the table.

The table is read with a small scanner rather than a regex: a value may hold
braces ({n}, {pct}%) and a regex that stops at the first '}' silently drops
the key, which is how a check ends up reporting a missing key that is there.
"""
import re, sys, pathlib

CALL = re.compile(r"S\.t\(\s*'([^']+)'\s*\)")
KEY = re.compile(r"'([A-Za-z0-9_]+)'\s*:\s*\{")


def _read_string(src, i):
    """src[i] is the opening quote; return (value, index after closing quote)."""
    assert src[i] == "'"
    i += 1
    out = []
    while i < len(src):
        c = src[i]
        if c == '\\':
            out.append(src[i:i + 2]); i += 2; continue
        if c == "'":
            return ''.join(out), i + 1
        out.append(c); i += 1
    return ''.join(out), i


def _brace_block(src, i):
    """src[i] is '{'; return (inner text, index after the matching '}')."""
    depth = 0
    start = i + 1
    while i < len(src):
        c = src[i]
        if c == "'":
            _, i = _read_string(src, i); continue
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return src[start:i], i + 1
        i += 1
    return src[start:], len(src)


def table(src):
    keys = {}
    for m in KEY.finditer(src):
        inner, _ = _brace_block(src, m.end() - 1)
        vals, i = {}, 0
        while i < len(inner):
            c = inner[i]
            if c == "'":
                lang, i = _read_string(inner, i)
                while i < len(inner) and inner[i] in ' :\n\r\t':
                    i += 1
                if i < len(inner) and inner[i] == "'":
                    val, i = _read_string(inner, i)
                    if re.fullmatch(r'[a-z]{2}', lang):
                        vals[lang] = val
                continue
            i += 1
        if vals:
            keys[m.group(1)] = vals
    return keys


def check(root):
    root = pathlib.Path(root)
    path = None
    for p in root.rglob('*.dart'):
        try:
            if 'l10n' in str(p) and 'static String t(' in p.read_text(encoding='utf-8', errors='ignore'):
                path = p
                break
        except OSError:
            pass
    if path is None:
        return None
    keys = table(path.read_text(encoding='utf-8', errors='ignore'))
    langs = sorted({l for v in keys.values() for l in v})
    used = set()
    for p in (root / 'lib').rglob('*.dart'):
        used.update(CALL.findall(p.read_text(encoding='utf-8', errors='ignore')))
    return {'locales': langs, 'used': len(used), 'table': len(keys),
            'missing': sorted(k for k in used if k not in keys),
            'partial': sorted(k for k in used if k in keys and set(keys[k]) != set(langs)),
            'empty': sorted(k for k in used if k in keys and any(v.strip() == '' for v in keys[k].values()))}


if __name__ == '__main__':
    bad = 0
    for root in sys.argv[1:]:
        r = check(root)
        name = pathlib.Path(root).name
        if r is None:
            print(f'{name}: no S.t table'); continue
        red = bool(r['missing'] or r['partial'] or r['empty'])
        bad += 1 if red else 0
        extra = ''
        if r['missing']:
            extra += f" | missing {r['missing']}"
        if r['partial']:
            extra += f" | partial {r['partial']}"
        if r['empty']:
            extra += f" | empty {r['empty']}"
        print(f"{name}: {'/'.join(r['locales'])} | keys referenced {r['used']} | in table {r['table']}{extra}")
    print(f'APPS RED: {bad}')
