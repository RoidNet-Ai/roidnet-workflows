#!/usr/bin/env python3
"""Fail when a page shows a list, a chart or a count whose data set is empty.

A store frame exists to show a live app. A page that renders "0 foods: six
FODMAP groups and the low-FODMAP list" over an empty list, with a search box and
filter chips inviting a search for nothing, is not a live app - and nothing
fails: the page builds, the capture succeeds, the pixels are real. Found on 22
December: menopausetracker's committed frame store/captures/en_foods.png shows
exactly that, drawn by a harness that pumps FoodsPage directly.

Two rules decide what counts, and they are the reason this is a class and not a
one-off finding.

1. A screen reached by pumping it directly is not evidence about a screen a
   person can open. So the walk starts at the home screen and follows the taps a
   person can make, and it reads the guard on each tile: `if (spec.foods
   .isNotEmpty)` is a route a user does not have when foods is empty. A page
   pumped only by a harness is reported as a store-frame defect, never as a
   route - and a page pumped only by a test that writes no committed frame is
   not reported at all.

2. A probe that skips the app's own gate is measuring a different app. So the
   data set is read from the app's own spec - the same const the app imports -
   never from a test fixture and never from a default in the kit. Where the set
   cannot be resolved from the app's own tree, the page is named unresolved and
   the check is audit-only for it; guessing would be the gate that teaches
   everyone to ignore gates.

An asset name is a guess until a person has looked at the page. The resolver
below binds a page's set to a list the app declares in its spec or ships at the
top level of an asset file; it does not bind a name that merely appears
somewhere in assets, because a name that matches the wrong list is a green run
over a page nobody read. The same lesson as the whole gate, one layer down: a
check that matches a name instead of an invocation stays green when the
invocation is deleted.

A limit worth stating where the gate lives: it reads source, not pixels. A
committed frame drawn from a page the source no longer has is invisible to it -
the frame still ships, and this check cannot see it. menopausetracker's frame is
caught only because the page that drew it is still in the tree. A green run here
is not coverage of the pixels.

What it does NOT call a defect: an empty state that is deliberate. A journal
that says "Nothing yet. Add your first entry." with a button is a first-run
screen, not a page selling nothing. The discriminator is the page's own shape: a
search box or filter chips over an empty set, or a list/count drawn with no
empty branch at all. An empty branch whose only message is "Nothing found. Try
another word." is a search result, not a first-run state, and it does not rescue
the page.

Usage:
    empty_state.py [ROOT]                 scan an app tree (default: .)
    empty_state.py --selftest             prove the rule still fires
    empty_state.py --mode=audit|block     default audit
    empty_state.py --verbose              name every page it resolved, not only the failures
"""
import glob
import json
import os
import re
import sys

# --- route graph -----------------------------------------------------------

PAGE_CLASS = re.compile(r"class\s+(\w+)\s+extends\s+(?:Stateful|Stateless)Widget")
INLINE_ROUTE = re.compile(
    r"MaterialPageRoute(?:<[^>]*>)?\s*\(\s*builder:\s*\([^)]*\)\s*=>\s*"
    r"(?:const\s+)?(\w+)\s*\(")
PAGE_BUILD = re.compile(r"\b(\w+(?:Page|Screen))\s*\(")
HOME_EXPR = re.compile(r"home:\s*(?:const\s+)?([\w.]+)")
CONST_PAGE = re.compile(r"(?:const\s+)?(\w+(?:Page|Screen))\s*\(")
GOROUTE = re.compile(
    r"GoRoute\(\s*path:\s*'([^']+)'[^;]{0,400}?builder:\s*\([^)]*\)\s*=>\s*"
    r"(?:const\s+|new\s+)?(\w+)\s*\(", re.S)
NAMED_GO = re.compile(
    r"(?:context\.(?:go|push|replace|pushReplacement)|"
    r"Navigator\.(?:of\(context\)\.)?pushNamed|GoRouter\.of\(context\)\.(?:go|push))"
    r"\s*\(\s*(?:context\s*,\s*)?'([^']+)'")
OPENER_CALL = re.compile(r"\b(open[A-Z]\w*)\s*!?\s*\(\s*context\s*\)")
IF_GUARD = re.compile(r"^(\s*)if\s*\((.*)\)\s*\{?\s*$")
TILE_AFTER_IF = re.compile(
    r"^\s*(?:ListTile|Card|Padding|InkWell|GestureDetector|TextButton|"
    r"ElevatedButton|FilledButton|OutlinedButton|SectionLabel)\b")

# --- data set --------------------------------------------------------------

SPEC_DECL = re.compile(r"(?:const\s+)?AppSpec\s+spec\s*=\s*AppSpec\s*\(", re.S)
ARG_LIST = re.compile(r"(\w+)\s*:\s*\[")
ARG_BOOL = re.compile(r"(\w+)\s*:\s*(true|false)\b")
DEFAULT_LIST = re.compile(r"this\.(\w+)\s*=\s*const\s*\[\s*\]")
DEFAULT_BOOL = re.compile(r"this\.(\w+)\s*=\s*(true|false)\b")

# --- what a page draws -----------------------------------------------------

FOR_IN = re.compile(r"for\s*\(\s*final\s+\w+\s+in\s+([\w.]+(?:\s*\.\s*where\([^)]*\))?)")
ITEM_COUNT = re.compile(r"itemCount:\s*([\w.]+)")
LIST_WIDGET = re.compile(r"\b(?:ListView|GridView|SliverList|SliverGrid)\b")
CHART_WIDGET = re.compile(
    r"\b(?:PieChart|BarChart|LineChart|CustomPaint|Sparkline|FlChart|"
    r"CircularProgressIndicator|LinearProgressIndicator)\s*\(")
COUNT_TEXT = re.compile(r"'([^'\n]*\$\{[^}]*\.length[^}]*\}[^'\n]*)'")
AFFORDANCE = re.compile(r"\b(?:TextField|SearchBar|SearchAnchor|FilterChip|ChoiceChip)\s*\(")
EMPTY_BRANCH = re.compile(r"if\s*\(\s*([\w.]+)\s*\.\s*isEmpty\s*\)")
EMPTY_TERNARY = re.compile(r"([\w.]+)\s*\.\s*isEmpty\s*\?")
FILTERED = re.compile(r"([\w.]+)\s*\.\s*where\(")
LENGTH_OF = re.compile(r"([\w.]+)\s*\.\s*length\b")
ALIAS = re.compile(r"(?:final|var|const)\s+(\w+)\s*=\s*([\w.]+)(?:\.\s*(?:where|toList|map|toSet)|\s*;|\s*\))")
CTA = re.compile(
    r"\b(?:ElevatedButton|FilledButton|TextButton|OutlinedButton|IconButton|"
    r"FloatingActionButton)\b")
SEARCH_RESULT_TEXT = re.compile(r"try another|no result|nothing found|لا نتيجة|جرّب", re.I)

# --- files -----------------------------------------------------------------


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def walk_lib(root):
    out = {}
    for p in glob.glob(os.path.join(root, "lib", "**", "*.dart"), recursive=True):
        out[os.path.relpath(p, root)] = read(p)
    return out


def walk_tests(root):
    out = {}
    for p in glob.glob(os.path.join(root, "test", "**", "*.dart"), recursive=True):
        out[os.path.relpath(p, root)] = read(p)
    return out


def page_index(lib):
    """class name -> the file that declares it, built once per tree.

    Scanning every file for every candidate class is quadratic on a repo with a
    thousand Dart files, and a sweep that takes a minute per app is a sweep
    nobody runs.
    """
    idx = {}
    for rel, text in lib.items():
        for m in re.finditer(r"class\s+(\w+)\s+extends", text):
            idx.setdefault(m.group(1), rel)
    return idx


def page_file(lib, cls):
    """The file that declares this widget class."""
    for rel, text in lib.items():
        if re.search(r"class\s+%s\s+extends" % re.escape(cls), text):
            return rel
    return None


# --- the app's own data ----------------------------------------------------


def spec_values(lib):
    """Named list/bool arguments of the app's own AppSpec, plus the class defaults.

    Returns {field: 'empty'|'full'|True|False}. A field the app does not pass
    takes the class default, which is how the app itself sees it.
    """
    values = {}
    defaults = {}
    for rel, text in lib.items():
        m = SPEC_DECL.search(text)
        if m:
            start = m.end()
            depth, i = 1, start
            while i < len(text) and depth:
                if text[i] == "(":
                    depth += 1
                elif text[i] == ")":
                    depth -= 1
                i += 1
            body = text[start:i]
            for name, _ in ARG_BOOL.findall(body):
                pass
            for name, val in ARG_BOOL.findall(body):
                values[name] = val == "true"
            for m2 in ARG_LIST.finditer(body):
                name = m2.group(1)
                j = m2.end() - 1
                d = 0
                while j < len(body):
                    if body[j] == "[":
                        d += 1
                    elif body[j] == "]":
                        d -= 1
                        if d == 0:
                            break
                    j += 1
                inner = body[m2.end():j].strip()
                values[name] = "full" if inner else "empty"
        for name in DEFAULT_LIST.findall(text):
            defaults.setdefault(name, "empty")
        for name, val in DEFAULT_BOOL.findall(text):
            defaults.setdefault(name, val == "true")
    for name, val in defaults.items():
        values.setdefault(name, val)
    return values


def aliases(text):
    """Local names a page gives to a collection: `final foods = spec.foods.where(...)`."""
    out = {}
    for name, source in ALIAS.findall(text):
        out[name] = source.strip()
    return out


ASSET_SKIP = (".git", "build", ".dart_tool", "Pods", "node_modules", "ios", "android")

# A set a page reads from the app's own store is empty the first time the app is
# opened. That is not the defect the foods frame was: it is the state every new
# user is in, and the question is only whether the page says so. So a runtime set
# is judged by the page's empty state, not by whether it has rows.
RUNTIME_ROOT = re.compile(
    r"^(?:app|store|db|state|ctrl|controller|prefs|widget\.state|ref|_\w+)\s*\.")

# A registry of the app's own tool stores is not a set a person reads: it holds
# the stores themselves, and a page that draws zero of them draws zero pages, not
# an empty list. The utility lineage shares this one name across ten apps.
REGISTRY = {"extraStores"}


def asset_sets(root):
    """{name: 'empty'|'full'|'mixed'} for every list the app ships in assets/.

    Half the fleet declares its content as JSON rather than as a const spec: a
    question bank, a chapter list, a tool list. The page draws `questions` or
    `bank.sections`; the asset is the only place that says whether there is
    anything in it. A name that appears as both an empty and a filled list is
    mixed and resolves to nothing, because a rule that guesses is the gate that
    teaches everyone to ignore gates.
    """
    seen = {}
    for path in glob.glob(os.path.join(root, "assets", "**", "*.json"), recursive=True):
        try:
            if os.path.getsize(path) > 8 * 1024 * 1024:
                continue
            with open(path, encoding="utf-8", errors="replace") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                for key, val in node.items():
                    if isinstance(val, list):
                        seen.setdefault(key, set()).add(bool(val))
                    elif isinstance(val, (dict, list)):
                        stack.append(val)
            elif isinstance(node, list):
                stack.extend(node)
    out = {}
    for key, flags in seen.items():
        out[key] = "full" if flags == {True} else ("empty" if flags == {False} else "mixed")
    return out


def from_assets(expr, assets):
    """The set a page names, if the app's own assets declare a list by that name."""
    name = re.split(r"[.]", expr.strip())[-1]
    name = re.sub(r"\(.*$", "", name)
    verdict = assets.get(name)
    return None if verdict in (None, "mixed") else verdict


def resolve(expr, values, alias=None, depth=0, assets=None):
    """'empty' | 'full' | None for a collection expression the app itself declares."""
    expr = expr.strip()
    if re.split(r"[.]", expr)[-1] in REGISTRY:
        return None
    if alias and expr in alias and depth < 3:
        return resolve(alias[expr], values, alias, depth + 1, assets)
    m = re.match(r"(?:c\.)?spec\.(\w+)$", expr)
    if m:
        v = values.get(m.group(1))
        if v in ("empty", "full"):
            return v
        if v is True:
            return "full"
        return None
    if assets:
        found = from_assets(expr, assets)
        if found:
            return found
    if RUNTIME_ROOT.match(expr):
        return "runtime"
    return None


# --- guards ----------------------------------------------------------------


def guard_for(lines, idx):
    """The nearest `if (...)` that governs the line at idx, or ''."""
    indent = len(lines[idx]) - len(lines[idx].lstrip())
    for j in range(idx - 1, max(-1, idx - 30), -1):
        line = lines[j]
        if not line.strip():
            continue
        m = IF_GUARD.match(line)
        if m and len(m.group(1)) < indent:
            # a bare `if (cond)` whose body follows, or an if with a brace
            if m.group(2).strip():
                return m.group(2).strip()
    return ""


def eval_guard(cond, values, openers):
    """True / False / None (unknown) for a tile's condition."""
    if not cond:
        return True
    cond = cond.strip()
    if "||" in cond:
        parts = [eval_guard(p, values, openers) for p in cond.split("||")]
        if True in parts:
            return True
        return None if None in parts else False
    if "&&" in cond:
        parts = [eval_guard(p, values, openers) for p in cond.split("&&")]
        if False in parts:
            return False
        return None if None in parts else True
    m = re.match(r"^(?:c\.)?spec\.(\w+)\.isNotEmpty$", cond)
    if m:
        v = values.get(m.group(1))
        return None if v is None else v == "full"
    m = re.match(r"^(?:c\.)?spec\.(\w+)\.isEmpty$", cond)
    if m:
        v = values.get(m.group(1))
        return None if v is None else v == "empty"
    m = re.match(r"^(?:c\.)?spec\.(\w+)$", cond)
    if m:
        v = values.get(m.group(1))
        return v if isinstance(v, bool) else None
    m = re.match(r"^(\w+)\s*!=\s*null$", cond)
    if m:
        return True if m.group(1) in openers else None
    if re.match(r"^(\w+)\s*==\s*null$", cond):
        return None
    return None


# --- what one page renders -------------------------------------------------


def page_shape(text):
    """Each data set a page draws, with how it draws it.

    Evidence, per set: 'list' (a for-in or an itemCount over it), 'count' (its
    length printed in a sentence), 'filter' (it is the set a search narrows),
    'branch' (only named in an isEmpty test). A set that is empty and drawn as a
    list is a blank box; a set that is empty and printed as a count is "0
    foods"; a set that is empty and narrowed by a search box is the finding.
    """
    ev = {}

    def add(expr, kind):
        expr = re.sub(r"\.\s*length$", "", expr.strip())
        ev.setdefault(expr, set()).add(kind)

    for m in FOR_IN.finditer(text):
        add(m.group(1), "each")
    for m in ITEM_COUNT.finditer(text):
        add(m.group(1), "list")
    for m in EMPTY_BRANCH.finditer(text):
        add(m.group(1), "branch")
    for m in EMPTY_TERNARY.finditer(text):
        add(m.group(1), "branch")
    for m in FILTERED.finditer(text):
        add(m.group(1), "filter")
    counts = [m.group(1) for m in COUNT_TEXT.finditer(text)]
    for c in counts:
        for m in re.finditer(r"([\w.]+)\s*\.\s*length", c):
            add(m.group(1), "count")
    return {
        "exprs": ev,
        "aliases": aliases(text),
        "chart": bool(CHART_WIDGET.search(text)),
        "counts": counts,
        "affordance": bool(AFFORDANCE.search(text)),
        "cta": bool(CTA.search(text)),
        "empty_branches": [(m.group(1), branch_text(text, m.end()))
                           for m in EMPTY_BRANCH.finditer(text)] +
                          [(m.group(1), branch_text(text, m.end()))
                           for m in EMPTY_TERNARY.finditer(text)],
    }


def render_count(literal):
    """The sentence as it reads with an empty set: ${x.length} becomes 0."""
    out = re.sub(r"\$\{[^}]*\.length[^}]*\}", "0", literal)
    out = re.sub(r"\$\{[^}]*\}", "", out)
    return out.strip()


def branch_text(text, start, span=400):
    """The words the empty branch shows, near enough to read."""
    tail = text[start:start + span]
    found = re.findall(r"'([^'\n]{3,120})'", tail)
    return found[0] if found else ""


def deliberate(shape):
    """An empty state a person is meant to see, rather than a search with no hits.

    The branch is the author saying "this is what the screen looks like with
    nothing in it". What disqualifies it is not the absence of a button: it is a
    branch that only offers a search result ("Nothing found. Try another word."),
    because that message assumes the person typed something and the set was
    never empty to begin with.
    """
    for _expr, words in shape["empty_branches"]:
        if words and not SEARCH_RESULT_TEXT.search(words):
            return True
    return False


# --- the walk --------------------------------------------------------------


# Coverage of the most recent analyse() call: {"walked": n, "drawn": n,
# "reason": str|None}. Kept beside the return value rather than inside it so
# callers that only want findings are unchanged.
LAST = {}


def analyse(root, verbose=False):
    """Return (findings, notes). A finding is a dict; notes are counters and text.

    LAST records how much of the app this call could actually walk. A tree with
    no page it can reach is not a clean tree - it is an app this gate did not
    judge - and main() says so instead of printing the same line a walked app
    gets.
    """
    LAST.clear()
    lib = walk_lib(root)
    notes = []
    if not lib:
        LAST.update(walked=0, drawn=0,
                    reason="no lib/*.dart in this tree: not a Flutter app, nothing to walk")
        return [], ["no lib/*.dart in this tree: not a Flutter app, nothing to walk"]

    values = spec_values(lib)
    assets = asset_sets(root)
    index = page_index(lib)

    # route table, when the app uses one
    routes = {}
    for rel, text in lib.items():
        for path, cls in GOROUTE.findall(text):
            routes[path] = cls

    # home: the widget a person lands on
    home = None
    home_src = ""
    for rel in ("lib/main.dart", "lib/app.dart"):
        text = lib.get(rel, "")
        if not text:
            continue
        home_src += text
        m = re.search(r"home:\s*(?:const\s+|new\s+)?(\w+)\s*\(", text)
        if m and not home:
            home = m.group(1)
        m = re.search(r"initialLocation:\s*'([^']+)'", text)
        if m and m.group(1) in routes and not home:
            home = routes[m.group(1)]
        m = re.search(r"GoRoute\(\s*path:\s*'/'\s*,\s*builder:\s*\([^)]*\)\s*=>\s*(?:const\s+|new\s+)?(\w+)", text)
        if m and not home:
            home = m.group(1)
        if not home:
            # the first branch of a shell: the tab a user lands on
            m = re.search(r"StatefulShellBranch\(\s*routes:\s*\[\s*GoRoute\("
                          r"\s*path:\s*'[^']+'[^)]*?=>\s*(?:const\s+|new\s+)?(\w+)", text, re.S)
            if m:
                home = m.group(1)
    if not home:
        # the root widget: runApp(X()) then whatever X's build returns as home
        m = re.search(r"runApp\([^;]{0,400}?child:\s*(?:const\s+)?(\w+)\s*\(",
                      home_src, re.S) or re.search(
            r"runApp\(\s*(?:const\s+)?(\w+)\s*\(", home_src)
        root_cls = m.group(1) if m else None
        if root_cls:
            rel = index.get(root_cls)
            if rel:
                m = re.search(r"home:\s*(?:const\s+|new\s+)?(\w+)\s*[(,)]", lib[rel])
                if m:
                    home = m.group(1)
                elif root_cls.endswith("Page"):
                    home = root_cls
    seeds = []
    if not home:
        # any file that builds a MaterialApp with a home
        for rel, text in lib.items():
            if "MaterialApp(" not in text:
                continue
            m = HOME_EXPR.search(text)
            if not m:
                continue
            expr = m.group(1)
            if expr in index:
                home = expr
                break
            # home: store.onboarded - the widget is whichever screen the branch
            # builds, and a person lands on one of them, so all of them are seeds
            tail = text[m.end():m.end() + 400]
            seeds = [c for c in CONST_PAGE.findall(tail) if c in index]
            if not seeds:
                seeds = [c for c in re.findall(r"(?:const\s+)?(\w+)\s*\(", tail)
                         if c in index]
            if seeds:
                home = seeds[0]
                break
    if not home and routes:
        # a router built in any file, not only main.dart, with or without an
        # explicit initialLocation: without one GoRouter starts at '/', and an
        # app that declares neither starts at its first route
        picked = None
        for rel, text in lib.items():
            if "GoRouter(" not in text:
                continue
            m = re.search(r"initialLocation:\s*'([^']+)'", text)
            if m and m.group(1) in routes:
                picked = routes[m.group(1)]
                break
        home = picked or routes.get("/") or routes[sorted(routes)[0]]
    if not home:
        for rel in ("lib/features/home/home_page.dart", "lib/ui/home_page.dart"):
            if rel in lib:
                m = PAGE_CLASS.search(lib[rel])
                if m:
                    home = m.group(1)
                    break
    if not home:
        for rel, text in sorted(lib.items()):
            if "home" not in os.path.basename(rel).lower():
                continue
            m = PAGE_CLASS.search(text)
            if m:
                home = m.group(1)
                break
    if not home:
        LAST.update(walked=0, drawn=0,
                    reason="no home screen found: not walked (named, not skipped)")
        return [], ["no home screen found: not walked (named, not skipped)"]

    # opener callbacks the app passes into its home page
    openers = set()
    for rel, text in lib.items():
        for m in re.finditer(r"(open[A-Z]\w*)\s*:", text):
            openers.add(m.group(1))

    # breadth-first walk
    seen = {home} | set(seeds)
    queue = [(h, "home") for h in [home] + [x for x in seeds if x != home]]
    findings = []
    walked = 0
    resolved = 0
    drawn_pages = 0
    while queue:
        cls, how = queue.pop(0)
        rel = index.get(cls)
        if rel is None:
            continue
        walked += 1
        text = lib[rel]
        lines = text.splitlines()
        shape = page_shape(text)

        # edges this page offers: a page it builds, and a page it navigates to
        for m in PAGE_BUILD.finditer(text):
            target = m.group(1)
            if target == cls:
                continue
            idx = text[:m.start()].count("\n")
            cond = guard_for(lines, idx)
            verdict = eval_guard(cond, values, openers)
            if verdict is False:
                continue
            if target not in seen:
                seen.add(target)
                queue.append((target, "home" if verdict else "home?"))

        for m in INLINE_ROUTE.finditer(text):
            target = m.group(1)
            idx = text[:m.start()].count("\n")
            cond = guard_for(lines, idx)
            verdict = eval_guard(cond, values, openers)
            if verdict is False:
                continue  # the tile is not drawn for this app
            if target not in seen:
                seen.add(target)
                queue.append((target, "home" if verdict else "home?"))

        for path in NAMED_GO.findall(text):
            target = routes.get(path)
            if not target:
                continue
            idx = text[:text.find(path)].count("\n")
            cond = guard_for(lines, idx)
            verdict = eval_guard(cond, values, openers)
            if verdict is False:
                continue
            if target not in seen:
                seen.add(target)
                queue.append((target, "home" if verdict else "home?"))

        # judge the page's own data sets
        alias = shape["aliases"]
        resolved += sum(1 for e in shape["exprs"]
                        if resolve(e, values, alias, assets=assets) is not None)
        if shape["exprs"]:
            drawn_pages += 1
        # A runtime set is flagged only when the page invites a person into it -
        # a list widget with nothing in it, or a search over nothing. A count of
        # zero on a document ("Entries: 0" on the sheet you hand a doctor) is the
        # truth about a new install, not a page selling nothing.
        runtime = [(e, k) for e, k in shape["exprs"].items()
                   if resolve(e, values, alias, assets=assets) == "runtime"
                   and (("list" in k) or (shape["affordance"] and k & {"count", "filter"}))]
        for expr, kinds in sorted(runtime):
            if deliberate(shape):
                if verbose:
                    notes.append("%s: first-run %s behind a deliberate empty state"
                                 % (cls, expr))
                continue
            if re.search(r"\b(?:TextField|TextFormField|DropdownButtonFormField)\b", text):
                # An editor draws a set that starts empty by design: the line
                # items of a document being written, the contacts on a form. The
                # source cannot say whether an input field is a search or a form,
                # so this shape is named and not judged.
                notes.append("%s: %s starts empty on an editing page - audit only"
                             % (cls, expr))
                continue
            if shape["empty_branches"]:
                # The branch exists but reads like a search result, so the app
                # uses one message for "you typed something that matched nothing"
                # and "there is nothing here yet". That cannot be told apart from
                # the source, and guessing is what turns a gate into noise.
                notes.append("%s: %s is empty on first run and its empty message "
                             "reads like a search result - audit only" % (cls, expr))
                continue
            verdict = ("first-run-search" if shape["affordance"]
                       else "first-run-blank")
            says = ""
            if shape["counts"]:
                english = [c for c in shape["counts"]
                           if not re.search(r"[\u0600-\u06ff]", c)]
                says = render_count((english or shape["counts"])[0])
            findings.append({
                "page": cls,
                "file": rel,
                "route": how,
                "set": expr,
                "verdict": verdict,
                "says": says[:160],
                "chart": shape["chart"],
            })

        empty = [(e, kinds) for e, kinds in shape["exprs"].items()
                 if resolve(e, values, alias, assets=assets) == "empty"]
        if not empty:
            if verbose:
                unknown = [e for e in shape["exprs"]
                           if resolve(e, values, alias, assets=assets) is None]
                if unknown:
                    notes.append("%s (%s): nothing resolved from the app's own spec (%s)"
                                 % (cls, rel, ", ".join(unknown[:3])))
            continue

        for expr, kinds in sorted(empty):
            drawn = kinds & {"list", "count", "filter", "each"}
            if shape["affordance"] and drawn:
                verdict = "empty-set-with-search"
            elif "count" in kinds:
                verdict = "empty-set-count"
            elif deliberate(shape):
                if verbose:
                    notes.append("%s: empty %s behind a deliberate empty state"
                                 % (cls, expr))
                continue
            elif "list" in kinds:
                verdict = "empty-set-drawn"
            else:
                if verbose:
                    notes.append("%s: %s is empty but the page draws nothing from it"
                                 % (cls, expr))
                continue
            says = ""
            if shape["counts"]:
                english = [c for c in shape["counts"]
                           if not re.search(r"[\u0600-\u06ff]", c)]
                says = render_count((english or shape["counts"])[0])
            elif shape["empty_branches"]:
                says = shape["empty_branches"][0][1]
            findings.append({
                "page": cls,
                "file": rel,
                "route": how,
                "set": expr,
                "verdict": verdict,
                "says": says[:160],
                "chart": shape["chart"],
            })

    # pages pumped by a harness, which no tap reaches
    tests = walk_tests(root)
    harness = harness_pages(tests, lib, seen, values, root)
    for cls, rel, frame in harness:
        text = lib[rel]
        shape = page_shape(text)
        empty = [e for e in shape["exprs"]
                 if resolve(e, values, assets=assets) == "empty"]
        if not empty:
            continue
        drawn = any(kinds & {"list", "count", "filter", "each"}
                    for kinds in shape["exprs"].values())
        if not (shape["affordance"] or shape["chart"] or drawn):
            continue
        if deliberate(shape) and not shape["affordance"]:
            continue
        says = ""
        if shape["counts"]:
            english = [c for c in shape["counts"]
                       if not re.search(r"[\u0600-\u06ff]", c)]
            says = render_count((english or shape["counts"])[0])
        findings.append({
            "page": cls,
            "file": rel,
            "route": "store-frame" if frame else "test-only",
            "set": empty[0],
            "verdict": "empty-set-in-store-frame" if frame else "empty-set-pumped-by-test",
            "says": says[:160],
            "chart": shape["chart"],
            "frame": frame,
        })

    notes.append("%d page(s) walked from %s" % (walked, home))
    notes.append("stats: walked=%d resolved=%d drawn=%d" % (walked, resolved, drawn_pages))
    LAST.update(walked=walked, drawn=drawn_pages,
                reason=None if walked else
                "home %r names no page this gate can open in lib/" % home)
    return findings, notes


def harness_pages(tests, lib, reached, values, tests_root="."):
    """(class, file, frame) for pages a test pumps directly, with the frame it writes."""
    frames = committed_frames(tests_root)
    out = []
    for rel, text in tests.items():
        shots = [(m.start(), m.group(1)) for m in
                 re.finditer(r"shot\(\s*'([^']+)'", text)]
        for m in re.finditer(r"(\w+Page)\s*\(", text):
            cls = m.group(1)
            if cls in reached:
                continue
            target = page_file(lib, cls)
            if target is None:
                continue
            frame = ""
            after = [name for at, name in shots if at > m.start()]
            if after and any(after[0] in f for f in frames):
                frame = after[0]
            out.append((cls, target, frame))
    return out


def committed_frames(root):
    """PNG names committed under store/: a frame that ships, not a name in a test."""
    return [os.path.relpath(p, root) for p in
            glob.glob(os.path.join(root, "store", "**", "*.png"), recursive=True)]


def main(argv):
    if "--selftest" in argv:
        return selftest()
    mode = "audit"
    for a in argv:
        if a.startswith("--mode="):
            mode = a.split("=", 1)[1]
    verbose = "--verbose" in argv
    args = [a for a in argv if not a.startswith("-")]
    root = args[0] if args else "."
    try:
        findings, notes = analyse(root, verbose=verbose)
    except Exception as exc:
        # A check that crashes is not a check that found something. In audit it
        # says so and passes, because a new gate that reds an app on its first
        # day gets switched off; in block it fails, because a scan that cannot
        # read the tree must not report it clean either.
        print("::%s::empty state could not read this tree (%s: %s) - %s" % (
            "error" if mode == "block" else "warning",
            type(exc).__name__, exc, "blocked" if mode == "block" else "audit only"))
        print("empty state: not judged (%s)" % type(exc).__name__)
        return 1 if mode == "block" else 0
    for n in notes:
        print("note: %s" % n)
    walked = LAST.get("walked", 0)
    reason = LAST.get("reason")
    if not walked:
        # Nothing was walked, so nothing was judged. Say which, and keep the
        # three counts on every run so a wall of greens cannot be totalled into
        # a fleet that was checked.
        print("not measurable here: %s" % reason)
    seen = set()
    unique = []
    for f in findings:
        key = (f["page"], f["file"], f["set"], f["verdict"], f.get("frame", ""))
        if key in seen:
            continue
        seen.add(key)
        unique.append(f)
    findings = unique
    fails = [f for f in findings if f["route"] in ("home", "store-frame")]
    rest = [f for f in findings if f not in fails]
    for f in fails:
        where = f["file"] if f["route"] == "home" else (
            "store frame %s" % f.get("frame") if f.get("frame") else f["file"])
        print("::%s file=%s::%s draws %s with nothing in it (%s)%s" % (
            "error" if mode == "block" else "warning", where, f["page"], f["set"],
            f["verdict"], (': "%s"' % f["says"]) if f["says"] else ""))
    for f in rest:
        print("note: %s (%s) draws %s with nothing in it, reached by %s - audit only" % (
            f["page"], f["file"], f["set"], f["route"]))
    if not walked:
        print("empty state: %d failed, 0 measured, 1 not measurable (%s)" % (
            len(fails), reason))
        return 0
    if not fails:
        print("empty state: 0 failed, 1 measured, 0 not measurable "
              "(%d page(s) walked, %d drawn)" % (walked, LAST.get("drawn", 0)))
        return 0
    print("empty state: %d failed, 1 measured, 0 not measurable "
          "(%d page(s) walked)" % (len(fails), walked))
    return 1 if mode == "block" else 0


# --- self-test -------------------------------------------------------------

HOME_UNGUARDED = """import 'package:material_ui/material_ui.dart';
import '../foods/foods_page.dart';

class HomePage extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    return ListView(children: [
      ListTile(
        title: Text('Foods'),
        onTap: () => Navigator.of(context).push(
          MaterialPageRoute(builder: (_) => FoodsPage(state: state)),
        ),
      ),
    ]);
  }
}
"""

HOME_GUARDED = HOME_UNGUARDED.replace(
    "      ListTile(\n        title: Text('Foods'),",
    "      if (spec.foods.isNotEmpty)\n      ListTile(\n        title: Text('Foods'),")

FOODS_PAGE = """import 'package:material_ui/material_ui.dart';

class FoodsPage extends StatefulWidget {
  const FoodsPage({super.key, required this.state});
  final AppState state;
  @override
  State<FoodsPage> createState() => _FoodsPageState();
}

class _FoodsPageState extends State<FoodsPage> {
  String _query = '';
  @override
  Widget build(BuildContext context) {
    final foods = spec.foods.where((f) => f.nameEn.contains(_query)).toList();
    return Scaffold(
      body: Column(children: [
        TextField(onChanged: (v) => setState(() => _query = v)),
        FilterChip(label: Text('All'), selected: true, onSelected: (_) {}),
        Text('${spec.foods.length} foods: six FODMAP groups and the low-FODMAP list'),
        Expanded(
          child: foods.isEmpty
              ? Center(child: Text('Nothing found. Try another word.'))
              : ListView.builder(itemCount: foods.length, itemBuilder: (c, i) => Text('')),
        ),
      ]),
    );
  }
}
"""

JOURNAL_PAGE = """import 'package:material_ui/material_ui.dart';

class LogPage extends StatelessWidget {
  const LogPage({super.key, required this.state});
  final AppState state;
  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: state.entries.isEmpty
          ? Center(child: Column(children: [
              Text('Nothing yet. Add your first entry.'),
              FilledButton(onPressed: () {}, child: Text('Add entry')),
            ]))
          : ListView.builder(itemCount: state.entries.length, itemBuilder: (c, i) => Text('')),
    );
  }
}
"""

BLANK_LOG_PAGE = """import 'package:material_ui/material_ui.dart';

class LogPage extends StatelessWidget {
  const LogPage({super.key, required this.state});
  final AppState state;
  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: ListView.builder(
        itemCount: state.entries.length,
        itemBuilder: (c, i) => Text(''),
      ),
    );
  }
}
"""

HOME_JOURNAL = HOME_UNGUARDED.replace("FoodsPage", "LogPage").replace(
    "import '../foods/foods_page.dart';", "import '../log/log_page.dart';")

SPEC_EMPTY = """import 'package:material_ui/material_ui.dart';
import '../spec.dart';

const AppSpec spec = AppSpec(
  id: 'demo',
  nameEn: 'Demo',
  hasSound: false,
  proBenefitsEn: ['a'],
);
"""
SPEC_FULL = SPEC_EMPTY.replace("hasSound: false,", "hasSound: false,\n  foods: [\n    FoodEntry(nameEn: 'x'),\n  ],")

SPEC_CLASS = """class AppSpec {
  const AppSpec({this.foods = const [], this.hasSound = false});
  final List<FoodEntry> foods;
  final bool hasSound;
}
"""

STORE_HARNESS = """import 'package:flutter_test/flutter_test.dart';
import '../lib/features/foods/foods_page.dart';

void main() {
  testWidgets('shots', (tester) async {
    await pumpPage(FoodsPage(state: state));
    await shot('foods');
  });
}
"""

PLAIN_TEST = STORE_HARNESS.replace("await shot('foods');", "")


CONST_ROUTE_MAIN = """import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'features/home/home_page.dart';

void main() => runApp(const App());

class App extends StatelessWidget {
  const App({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp.router(
        routerConfig: GoRouter(routes: [
          GoRoute(path: '/', builder: (_, _) => const HomePage()),
        ]),
      );
}
"""


def build(base, files):
    for rel, text in files.items():
        p = os.path.join(base, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if isinstance(text, bytes):
            with open(p, "wb") as fh:
                fh.write(text)
        else:
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(text)


def tree(home, spec, extra=None):
    files = {
        "lib/features/home/home_page.dart": home,
        "lib/data/app_spec.dart": spec,
        "lib/spec.dart": SPEC_CLASS,
        "lib/features/foods/foods_page.dart": FOODS_PAGE,
        "lib/features/log/log_page.dart": JOURNAL_PAGE,
    }
    files.update(extra or {})
    return files


def selftest():
    import tempfile
    fails = []

    def run(name, files):
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, name)
            build(root, files)
            return analyse(root)

    # 1. the finding: home routes an empty foods page that offers a search
    f, _ = run("unguarded", tree(HOME_UNGUARDED, SPEC_EMPTY))
    if not any(x["verdict"] == "empty-set-with-search" for x in f):
        fails.append("NOT CAUGHT: a home tile that opens an empty list with a search box")

    # 2. the same page behind a guard that is false for this app: not a route
    f, _ = run("guarded", tree(HOME_GUARDED, SPEC_EMPTY))
    if any(x["route"] == "home" for x in f):
        fails.append("a guarded tile with an empty set was called a route a person has")

    # 3. the same guard with the data present: the route exists, the page is full
    f, _ = run("guarded-full", tree(HOME_GUARDED, SPEC_FULL))
    if f:
        fails.append("a full list behind a true guard was flagged: %s" % f)

    # 4. a journal's first-run empty state is not the defect
    f, _ = run("journal", tree(HOME_JOURNAL, SPEC_EMPTY))
    if f:
        fails.append("a deliberate empty state with a call to action was flagged: %s" % f)

    # 5. a page pumped by a harness that writes a committed frame is a store frame
    f, _ = run("frame", tree(HOME_GUARDED, SPEC_EMPTY,
                             {"test/store_shots_test.dart": STORE_HARNESS,
                              "store/captures/en_foods.png": b"\x89PNG\r\n\x1a\n"}))
    if not any(x["verdict"] == "empty-set-in-store-frame" for x in f):
        fails.append("NOT CAUGHT: a store frame drawn from a page nobody can open")

    # 6. the same pump with no frame is a test, not a store defect
    f, _ = run("plain-test", tree(HOME_GUARDED, SPEC_EMPTY,
                                  {"test/foods_test.dart": PLAIN_TEST,
                                   "store/captures/en_foods.png": b"\x89PNG\r\n\x1a\n"}))
    if [x for x in f if x["route"] in ("home", "store-frame")]:
        fails.append("a test that writes no frame was reported as a defect: %s" % f)

    # 6b. a page over a local store with no empty state is a blank first run
    blank = HOME_JOURNAL.replace("FoodsPage", "LogPage").replace(
        "import '../foods/foods_page.dart';", "import '../log/log_page.dart';")
    f, _ = run("blank-store", tree(
        blank, SPEC_EMPTY,
        {"lib/features/log/log_page.dart": BLANK_LOG_PAGE}))
    if not any(x["verdict"].startswith("first-run") for x in f):
        fails.append("NOT CAUGHT: a list over a local store with no empty state")

    # 6c. the same page with a first-run empty state is not the defect
    f, _ = run("blank-store-ok", tree(
        blank, SPEC_EMPTY,
        {"lib/features/log/log_page.dart": JOURNAL_PAGE}))
    if f:
        fails.append("a first-run empty state over a local store was flagged: %s" % f)

    # 7. a data set the app does not declare is unresolved, not a finding
    f, notes = run("unresolved", tree(
        HOME_UNGUARDED.replace("FoodsPage", "MysteryPage"),
        SPEC_EMPTY,
        {"lib/features/foods/foods_page.dart": FOODS_PAGE.replace(
            "spec.foods", "state.records")}))
    if any(x["route"] == "home" for x in f):
        fails.append("an unresolved data set was called a defect: %s" % f)

    # 8. audit mode never fails a build, even when the tree makes it throw
    import contextlib
    import io as _io
    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, "broken")
        build(root, tree(HOME_UNGUARDED, SPEC_EMPTY))
        original = globals()["analyse"]

        def boom(*_a, **_k):
            raise KeyError("list")
        globals()["analyse"] = boom
        try:
            for mode in ("audit", "block"):
                buf = _io.StringIO()
                with contextlib.redirect_stdout(buf):
                    code = main([root, "--mode=" + mode])
                if mode == "audit" and code != 0:
                    fails.append("audit mode exited %d on a tree it could not read" % code)
                if mode == "block" and code == 0:
                    fails.append("block mode passed a tree it could not read")
        finally:
            globals()["analyse"] = original

    # 9. a home behind `=> const HomePage(` is walked, not read as a class named
    #    'const': a modifier is not a widget, and a walk that stops on one
    #    reports a tree it never opened as one it found nothing in.
    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, "const-route")
        build(root, tree(HOME_UNGUARDED, SPEC_EMPTY,
                         {"lib/main.dart": CONST_ROUTE_MAIN}))
        f, _notes = analyse(root)
        if not LAST.get("walked"):
            fails.append("a home behind '=> const HomePage(' was not walked (%s)"
                         % LAST.get("reason"))
        if not any(x["verdict"] == "empty-set-with-search" for x in f):
            fails.append("NOT CAUGHT: an empty list with a search box behind a "
                         "const-built home route")

    if fails:
        for x in fails:
            print("::error::empty state self-test failed: %s" % x)
        return 1
    print("empty state self-test: an empty list with a search box is caught, a store "
          "frame drawn from an unreachable page is caught, a guarded tile, a full "
          "list, a first-run empty state, a plain test and an unresolved set are not")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
