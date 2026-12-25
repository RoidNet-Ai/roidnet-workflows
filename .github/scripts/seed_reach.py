#!/usr/bin/env python3
"""Does every value in a store-frame seed come from a state the app can reach?

The seed is the `SharedPreferences.setMockInitialValues({...})` map inside a
capture harness. The app's own code is the only authority on what that map may
contain: a key the app never writes cannot be in a state a user was ever in, and
a blob whose fields contradict the arithmetic the app applies while writing them
describes a history no user could have had.

This reads both, and fails on four fabrication classes:

  unknown_key     a seeded key the app never writes and never reads
  inert_key       a key the app reads but never writes: the frame draws the
                  default, so the seeded value is not what the picture shows
  invented_field  a field inside a seeded blob that no app code reads
  contradiction   seeded counters the app's own writer cannot produce (two maps
                  it bumps together whose totals disagree, or a key whose only
                  writers store one literal and the seed stores another)

It does not prove reachability: a seed can pass and still be a fiction a user
would have to type. What it removes is the class that shipped - numbers the app
itself would never have written.

Usage:
  seed_reach.py PATH [--mode=audit|block]     # one repo, as CI runs it
  seed_reach.py --all CHECKOUT_ROOT [--json]  # a fleet pass
  seed_reach.py --selftest

In audit mode every finding is printed and the exit is 0; block mode exits 1 on
any finding. The default is block, so a run without a mode still fails.
"""
import argparse
import glob
import json
import os
import re
import sys

SEED_CALL = "SharedPreferences.setMockInitialValues"
WRITE = re.compile(
    r"\.(?:setStringList|setString|setInt|setBool|setDouble|setNum)\(\s*(?:'([^']+)'|([A-Za-z_][\w.]*))"
)
READ = re.compile(
    r"\.(?:getStringList|getString|getInt|getBool|getDouble|getNum|containsKey)\(\s*(?:'([^']+)'|([A-Za-z_][\w.]*))"
)
REMOVE = re.compile(r"\.remove\(\s*(?:'([^']+)'|([A-Za-z_][\w.]*))")
# A store wrapper writes the key through a method of its own: s.set('exam_date', v)
# is a write of 'exam_date', and a reader that only knows SharedPreferences calls
# it a key the app never writes.
WRAPPER_SET = re.compile(r"\.set\(\s*(?:'([^']+)'|([A-Za-z_][\w.]*))")
CONST = re.compile(r"(?:static\s+)?(?:const|final)\s+([A-Za-z_]\w*)\s*=\s*(?:'([^']*)'|(true|false|\d+))")
FIELD_READ = re.compile(r"\[\s*'([^']+)'\s*\]")
FIELD_ARG = re.compile(r"[(]\s*'([^']+)'\s*[,)]")
DAY_INC = re.compile(r"\[today\]\s*=\s*\(?[^;\n]{0,60}?\+\s*1")
ITEM_INC = re.compile(r"\[(?:id|questionId|qid)\]\s*=\s*\(?[^;\n]{0,60}?\+\s*1")
PER_DAY = re.compile(r"(\w+)\[today\]\s*=\s*\(?\s*[\w.]+\[[\w.]+\]\s*\?\?\s*0\s*\)?\s*\+\s*1")
PER_ITEM = re.compile(r"(\w+)\[(\w+)\]\s*=\s*\(\s*[\w.]+\[\2\]\s*\?\?\s*0\s*\)\s*\+\s*1")


def strip_comments(src):
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if c == "/" and i + 1 < n and src[i + 1] == "/":
            while i < n and src[i] != "\n":
                i += 1
        elif c == "/" and i + 1 < n and src[i + 1] == "*":
            i += 2
            while i + 1 < n and not (src[i] == "*" and src[i + 1] == "/"):
                i += 1
            i += 2
        elif c in "'\"":
            q = c
            out.append(c)
            i += 1
            while i < n:
                out.append(src[i])
                if src[i] == "\\":
                    i += 2
                    continue
                if src[i] == q:
                    i += 1
                    break
                i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def balanced(src, start, open_ch="(", close_ch=")"):
    depth, i, n, quote = 0, start, len(src), None
    while i < n:
        c = src[i]
        if quote:
            if c == "\\":
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in "'\"":
            quote = c
        elif c == open_ch:
            depth += 1
        elif c == close_ch:
            depth -= 1
            if depth == 0:
                return src[start + 1:i], i + 1
        i += 1
    return src[start + 1:], n


def split_top(s):
    parts, depth, cur, quote, i = [], 0, [], None, 0
    while i < len(s):
        c = s[i]
        if quote:
            cur.append(c)
            if c == "\\":
                if i + 1 < len(s):
                    cur.append(s[i + 1])
                i += 2
                continue
            if c == quote:
                quote = None
            i += 1
            continue
        if c in "'\"":
            quote = c
            cur.append(c)
        elif c in "([{<":
            depth += 1
            cur.append(c)
        elif c in ")]}>":
            depth -= 1
            cur.append(c)
        elif c == "," and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(c)
        i += 1
    if "".join(cur).strip():
        parts.append("".join(cur).strip())
    return parts


def parse_map(body):
    """Depth- and quote-aware scan for top-level key: value pairs."""
    out, depth, i, n, quote, key, vstart = [], 0, 0, 0, None, None, None
    n = len(body)
    while i < n:
        c = body[i]
        if quote:
            if c == chr(92):
                i += 2
                continue
            if c == quote:
                quote = None
            i += 1
            continue
        if c.isalpha() and depth == 0 and key is None and vstart is None:
            j = i
            while j < n and (body[j].isalnum() or body[j] == "_"):
                j += 1
            k = j
            while k < n and body[k] in " \t\n\r":
                k += 1
            if k < n and body[k] == ":":
                key, vstart, i = body[i:j], k + 1, k + 1
                continue
        if c in (chr(39), chr(34)) and depth == 0 and key is None and vstart is None:
            j, buf = i + 1, []
            while j < n:
                if body[j] == chr(92):
                    if j + 1 < n:
                        buf.append(body[j + 1])
                    j += 2
                    continue
                if body[j] == c:
                    break
                buf.append(body[j])
                j += 1
            k = j + 1
            while k < n and body[k] in " \t\n\r":
                k += 1
            if k < n and body[k] == ":":
                key, vstart, i = "".join(buf), k + 1, k + 1
                continue
            quote, i = c, i + 1
            continue
        if c in (chr(39), chr(34)):
            quote = c
        elif c in "{[(":
            depth += 1
        elif c in "}])":
            depth -= 1
        elif c == "," and depth == 0 and key is not None:
            out.append((key, body[vstart:i].strip()))
            key, vstart = None, None
        i += 1
    if key is not None:
        out.append((key, body[vstart:].strip()))
    return out


def const_table(src):
    table = {}
    for m in CONST.finditer(src):
        name, sval, nval = m.group(1), m.group(2), m.group(3)
        if sval is not None:
            table[name] = ("str", sval)
        elif nval == "true":
            table[name] = ("bool", True)
        elif nval == "false":
            table[name] = ("bool", False)
        else:
            table[name] = ("int", int(nval))
    return table


def resolve(expr, consts, depth=0):
    if depth > 4:
        return ("dynamic", None)
    e = expr.strip()
    while e.startswith("(") and e.endswith(")"):
        e = e[1:-1].strip()
    e = re.sub(r"\s+as\s+[\w<>?, ]+$", "", e)
    if e.startswith("jsonEncode("):
        inner, _ = balanced(e, e.index("("))
        return resolve(inner, consts, depth + 1)
    if e.startswith("jsonDecode("):
        return ("dynamic", None)
    if e in ("true", "false"):
        return ("bool", e == "true")
    if re.fullmatch(r"-?\d+", e):
        return ("int", int(e))
    if re.fullmatch(r"-?\d+\.\d+", e):
        return ("float", float(e))
    if re.fullmatch(r"'(.*)'", e, re.S) or re.fullmatch(r'"(.*)"', e, re.S):
        return ("str", e[1:-1])
    if e.startswith("{"):
        inner, _ = balanced(e, 0, "{", "}")
        return ("dict", [(k, resolve(v, consts, depth + 1)) for k, v in parse_map(inner)])
    if e.startswith("[") or re.match(r"^<[\w<>?, ]*>\s*\[", e):
        inner, _ = balanced(e, e.index("["), "[", "]")
        return ("list", [resolve(p, consts, depth + 1) for p in split_top(inner)])
    if re.fullmatch(r"[A-Za-z_][\w.]*", e):
        if e in consts:
            return consts[e]
        return ("dynamic", e)
    return ("dynamic", e)


def resolve_key(key, consts):
    """A map key can be a literal or a static const: LessonAdUnlock.dayKey is
    'la_ad_unlock_day', and a reader that keeps the identifier reports a key the
    app does write as missing."""
    if key and not key.startswith("'"):
        short = key.split(".")[-1]
        if short in consts and consts[short][0] == "str":
            return consts[short][1]
    return key


def renders_a_frame(path, src):
    """The rule is about store frames. A seed in a unit test that never draws a
    picture is a fixture, not a frame, and judging it here would put tests in a
    queue about store art."""
    if re.search(r"matchesGoldenFile|expectLater\s*\(|captureImage", src):
        return True
    name = os.path.basename(path).lower()
    return any(w in name for w in ("shot", "screenshot", "frame", "capture"))


def seed_maps(root):
    out = []
    for path in glob.glob(os.path.join(root, "test", "**", "*.dart"), recursive=True):
        src = strip_comments(open(path, encoding="utf-8", errors="replace").read())
        if SEED_CALL not in src or not renders_a_frame(path, src):
            continue
        for m in re.finditer(SEED_CALL, src):
            inner, _ = balanced(src, src.index("(", m.end() - 1))
            if inner.strip().startswith("{"):
                inner = inner.strip()[1:-1]
            consts = const_table(src)
            out.append({
                "file": os.path.relpath(path, root),
                "line": src[:m.start()].count("\n") + 1,
                "entries": [(resolve_key(k, consts), resolve(v, consts)) for k, v in parse_map(inner)],
            })
    return out


def lib_text(root):
    """Every byte of Dart under lib/, for the one question a regex cannot answer:
    does this key exist in the app at all? A key that appears anywhere - as a
    constant, a parameter, an interpolation prefix - is not a finding, because a
    reader that cannot see every write must not claim a key is unused."""
    return "\n".join(open(p, encoding="utf-8", errors="replace").read()
                     for p in glob.glob(os.path.join(root, "lib", "**", "*.dart"), recursive=True))


def lib_scan(root):
    keys_write, keys_read, fields, counter_pairs = {}, {}, set(), set()
    blob_fields = set()
    increments = set()
    paths = glob.glob(os.path.join(root, "lib", "**", "*.dart"), recursive=True)
    # Key constants are declared wherever their owner lives, so a per-file table
    # misses every key held in a shared config: thirty apps write is_premium
    # through a const in a billing file and a per-file reader called it unknown.
    all_consts = {}
    for p in paths:
        all_consts.update(const_table(strip_comments(open(p, encoding="utf-8", errors="replace").read())))
    for path in paths:
        src = strip_comments(open(path, encoding="utf-8", errors="replace").read())
        consts = all_consts
        rel = os.path.relpath(path, root)

        def key_of(lit, ident):
            if lit:
                return lit
            if ident and ident.split(".")[-1] in consts and consts[ident.split(".")[-1]][0] == "str":
                return consts[ident.split(".")[-1]][1]
            return None

        for m in WRITE.finditer(src):
            k = key_of(m.group(1), m.group(2))
            if k:
                keys_write.setdefault(k, []).append({
                    "file": rel, "line": src[:m.start()].count("\n") + 1,
                    "expr": src[m.end():m.end() + 200]})
        for m in READ.finditer(src):
            k = key_of(m.group(1), m.group(2))
            if k:
                keys_read.setdefault(k, []).append({"file": rel, "line": src[:m.start()].count("\n") + 1})
        for m in WRAPPER_SET.finditer(src):
            k = key_of(m.group(1), m.group(2))
            if k:
                keys_write.setdefault(k, []).append({
                    "file": rel, "line": src[:m.start()].count("\n") + 1, "expr": "wrapper"})
        for m in REMOVE.finditer(src):
            k = key_of(m.group(1), m.group(2))
            if k:
                keys_write.setdefault(k, []).append({
                    "file": rel, "line": src[:m.start()].count("\n") + 1, "expr": "remove"})
        fields.update(m.group(1) for m in FIELD_READ.finditer(src))
        fields.update(m.group(1) for m in FIELD_ARG.finditer(src))
        # The keys the app itself puts inside a blob it encodes. A harness that
        # builds the inner maps programmatically - looping over real question ids -
        # writes a value the resolver cannot fold to a literal, and the reader that
        # called every such value fabricated also called the app's own writer
        # fabricated: realestateprep seeds attempts/correct/missedStreak, which
        # app_state.dart writes in the same encoded map, and the gate failed main
        # for it. The authority is the app's own encoder, so read its keys here.
        for m in re.finditer(r"jsonEncode\s*\(", src):
            inner, _ = balanced(src, m.end() - 1)
            brace = inner.find("{")
            if brace < 0:
                continue
            body, _ = balanced(inner, brace, "{", "}")
            for k, _v in parse_map(body):
                kk = k.strip()
                if len(kk) >= 2 and kk[0] == kk[-1] and kk[0] in ("'", '"'):
                    kk = kk[1:-1]
                if re.fullmatch(r"[A-Za-z_]\w*", kk):
                    blob_fields.add(kk)
        # A field name can be held in a constant: flags[kDueDateKey] is a read of
        # 'due_date'. Only a constant actually used as an index counts - treating
        # every string constant as a field name hides a dead key that happens to
        # share its text with an unrelated constant.
        for im in re.finditer(r"\[\s*([A-Za-z_][\w.]*)\s*\]", src):
            v = consts.get(im.group(1).split(".")[-1])
            if isinstance(v, tuple) and v[0] == "str":
                fields.add(v[1])
        if DAY_INC.search(src):
            increments.add("day")
        if ITEM_INC.search(src):
            increments.add("item")

        for m in re.finditer(r"(?:Future<[^>]*>|void|int|String)\s+\w+\s*\(", src):
            sig_end = balanced(src, m.end() - 1)[1]
            brace = src.find("{", sig_end)
            if brace < 0:
                continue
            body, _ = balanced(src, brace, "{", "}")
            per_day = PER_DAY.findall(body)
            per_item = PER_ITEM.findall(body)
            if per_day and per_item:
                counter_pairs.add((per_day[0], per_item[0][0]))
    templates = {k for k in keys_write if "$" in k}
    return keys_write, keys_read, fields, counter_pairs, increments, templates, blob_fields


def as_dict(value):
    if value and value[0] == "dict":
        return dict(value[1])
    return None


def check(root):
    keys_write, keys_read, fields, counter_pairs, increments, templates, blob_fields = lib_scan(root)
    seeds = seed_maps(root)
    repo = os.path.basename(root.rstrip("/"))
    findings = []
    if not seeds:
        return {"repo": repo, "seeds": 0, "verdict": "no-seed", "findings": []}
    for seed in seeds:
        for key, value in seed["entries"]:
            where = seed["file"] + ":" + str(seed["line"])
            if not key:
                continue
            # upc_p$i is one key per item: upc_p0 is a key the app writes.
            if key not in keys_write and any(key.startswith(t.split("$")[0]) for t in templates):
                keys_write[key] = [{"file": "(interpolated)", "line": 0, "expr": "template"}]
            if key not in keys_write and key not in keys_read:
                text = lib_text(root)
                # The literal, not a substring: 'locale' is inside 'localeCode',
                # and a substring probe would clear every key that shares a
                # prefix with a real one - which is how three locale seeds went
                # quiet in one run.
                probe = key.split("$")[0] if "$" in key else key
                # Quoted only. A bare word is not a key: kpssales' app.dart has
                # `locale:` as a MaterialApp argument, and a word-boundary probe
                # read that as the key and cleared three real findings.
                if "$" in key:
                    # a seeded key built by interpolation: the app writes
                    # 'dd_day_$...', so the prefix is the thing to look for
                    if probe and probe in text:
                        continue
                elif probe and (("'" + probe + "'") in text or ('"' + probe + '"') in text):
                    continue
                findings.append({"class": "unknown_key", "key": key, "where": where,
                                 "detail": "nothing under lib/ writes or reads this key"})
                continue
            if key not in keys_write:
                r0 = keys_read[key][0]
                findings.append({"class": "inert_key", "key": key, "where": where,
                                 "detail": "read at %s:%d, never written: the frame draws the default"
                                           % (r0["file"], r0["line"])})
                continue
            lits = set()
            for w in keys_write[key]:
                m = re.match(r"\s*(true|false|-?\d+)\s*[,)]", w["expr"])
                if m:
                    lits.add(m.group(1))
            if lits and value[0] in ("bool", "int") and str(value[1]).lower() not in {x.lower() for x in lits}:
                findings.append({"class": "contradiction", "key": key, "where": where,
                                 "detail": "every writer stores one of %s; the seed says %r"
                                           % (sorted(lits), value[1])})
            writes_blob = any("jsonEncode" in w["expr"] for w in keys_write[key])
            # A language pass picks which translation the frame is shot in; both
            # values are settings the app has, so the choice itself is not a
            # fiction. Every other computed value is the harness authoring state.
            language_key = re.search(r"(?i)locale|lang", key) is not None
            if value[0] == "dynamic" and writes_blob and not language_key:
                findings.append({"class": "computed_seed", "key": key, "where": where,
                                 "detail": "the harness computes %r itself; the app never produces it"
                                           % (value[1],)})
            d = as_dict(value)
            if d:
                for f, fv in d.items():
                    if fv[0] == "dict":
                        # tasks.t1, daily.2026-12-13, flags.due_date: the app
                        # generates those keys itself, so they are ids, not
                        # schema, and a seed naming ids is reachable.
                        continue
                    if (fv[0] == "dynamic" and writes_blob and f not in blob_fields
                            and not (language_key or re.search(r"(?i)locale|lang", f))):
                        findings.append({"class": "computed_seed", "key": key + "." + f, "where": where,
                                         "detail": "the harness computes %r itself (%r); the app never produces it"
                                                   % (f, fv[1])})
                for f, fv in d.items():
                    if fv[0] == "dict":
                        continue
                    text = lib_text(root)
                    if f not in fields and not re.search(r"\b" + re.escape(f) + r"\b", text):
                        findings.append({"class": "invented_field", "key": key + "." + f, "where": where,
                                         "detail": "no app code reads this field"})
                if {"day", "item"} <= increments and "daily" in d and "attempts" in d:
                    counter_pairs = counter_pairs | {("daily", "attempts")}
                for per_day, per_item in counter_pairs:
                    day, item = as_dict(d.get(per_day)), as_dict(d.get(per_item))
                    if day and item:
                        td = sum(v[1] for v in day.values() if v[0] == "int")
                        ti = sum(v[1] for v in item.values() if v[0] == "int")
                        if td != ti:
                            findings.append({"class": "contradiction", "key": key, "where": where,
                                             "detail": "%s totals %d but %s totals %d; the app bumps both once per answer"
                                                       % (per_day, td, per_item, ti)})
    return {"repo": repo, "seeds": len(seeds),
            "verdict": "fabricated" if findings else "clean", "findings": findings}


LIB_REC = (
    "class P { P.fromJson(Map j): a = j['attempts'], d = j['daily'];\n"
    " Future<void> save() => _p.setString('p', jsonEncode(toJson()));\n"
    " Future<void> rec() async { final attempts = Map.from(s.attempts);\n"
    "  attempts[id] = (s.attempts[id] ?? 0) + 1;\n"
    "  final daily = Map.from(s.daily); daily[today] = (s.daily[today] ?? 0) + 1;\n"
    "  await _save(); } }\n"
)

LIB_BLOB = (
    "class S { Future<void> save() => _p.setString('p',"
    " jsonEncode({'attempts': s.attempts, 'daily': s.daily})); }\n"
)

FIXTURES = {
    "clean": ("class S { Future<void> setLocale(String v) => _p.setString('locale', v); }\n",
              "void main(){ SharedPreferences.setMockInitialValues({'locale': 'ar'}); }\n", "clean"),
    "unknown": ("class S { Future<void> f() => _p.setString('locale', v); }\n",
                "void main(){ SharedPreferences.setMockInitialValues({'medicines': '[]'}); }\n", "unknown_key"),
    "inert": ("class S { String get l => _p.getString('locale') ?? 'en'; }\n",
              "void main(){ SharedPreferences.setMockInitialValues({'locale': 'ar'}); }\n", "inert_key"),
    "invented": (LIB_REC,
                 "void main(){ SharedPreferences.setMockInitialValues({'p': jsonEncode({'attempts': {'a': 1}, 'daily': {'d': 1}, 'ghost': 3})}); }\n",
                 "invented_field"),
    # A harness that builds the inner maps itself is not fabricating them: the app's
    # own encoder writes those fields (realestateprep's app_state.dart encodes
    # attempts/correct/missedStreak and the seed computes all three). The gate must
    # still refuse a computed field the app's encoder never writes, which is the
    # fixture below it - otherwise the widening would be a gate that proves nothing.
    "computed_nested_ok": (LIB_BLOB,
                           "void main(){ final demo = {'a': 1};"
                           " SharedPreferences.setMockInitialValues({'p': jsonEncode({'attempts': demo, 'daily': {'d': 1}})}); }\n",
                           "clean"),
    "computed_nested_ghost": (LIB_BLOB,
                              "void main(){ final demo = {'a': 1};"
                              " SharedPreferences.setMockInitialValues({'p': jsonEncode({'attempts': demo, 'ghost': demo})}); }\n",
                              "computed_seed"),
    "contradiction": (LIB_REC,
                      "void main(){ SharedPreferences.setMockInitialValues({'p': jsonEncode({'attempts': {'a': 1, 'b': 1, 'c': 1}, 'daily': {'d': 1}})}); }\n",
                      "contradiction"),
}


def selftest():
    import tempfile
    ok = True
    for name, (lib, harness, want) in FIXTURES.items():
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "lib"))
            os.makedirs(os.path.join(d, "test"))
            open(os.path.join(d, "lib", "a.dart"), "w").write(lib)
            open(os.path.join(d, "test", "shot_test.dart"), "w").write(harness)
            res = check(d)
            classes = {f["class"] for f in res["findings"]}
            good = (res["verdict"] == "clean") if want == "clean" else (want in classes)
            ok = ok and good
            print("  %s  %s: verdict=%s classes=%s" % ("PASS" if good else "FAIL", name,
                                                       res["verdict"], sorted(classes)))
    print("selftest", "passed" if ok else "FAILED")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path", nargs="?", help="repo root to check")
    ap.add_argument("--mode", default="block", choices=("audit", "block"))
    ap.add_argument("--repo")
    ap.add_argument("--all")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    roots = []
    if a.path:
        roots = [a.path]
    elif a.repo:
        roots = [a.repo]
    elif a.all:
        roots = [os.path.join(a.all, n) for n in sorted(os.listdir(a.all))
                 if os.path.isdir(os.path.join(a.all, n, "lib"))]
    else:
        ap.error("one of --repo, --all, --selftest")
    results = [check(r) for r in roots]
    if a.json:
        print(json.dumps(results, indent=2))
    else:
        for r in results:
            if r["verdict"] == "no-seed":
                continue
            print("%s: %s (%d seed map(s))" % (r["repo"], r["verdict"], r["seeds"]))
            for f in r["findings"]:
                print("  [%s] %s at %s: %s" % (f["class"], f["key"], f["where"], f["detail"]))
    bad = any(r["verdict"] == "fabricated" for r in results)
    if a.mode == "audit":
        print("audit: %d repo(s) with findings, not failing this run" % sum(1 for r in results if r["verdict"] == "fabricated"))
        return 0
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
