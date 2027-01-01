#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Does the tree hold the frames the composer says it draws?

The defect this exists for: a repo shipped ten Apple frames and eight Play frames
while its config declared four and three, and every one of them passed a
dimension check, because 1080x1920 is a canvas the composer does draw. Same
canvas, different set, and a caption is not a dimension.

Three rules, each learned from a repo that broke one of them:

  * the comparison is the composer's own frame list against the tree, per set and
    per language, and it names the frames that exist in one and not the other -
    a count cannot be acted on, a file name can;
  * the frame list comes from the composer the workflow actually invokes. A repo
    with two composers has to say which one draws the set; without that line the
    answer is "not measurable", not a guess about which file is live;
  * "not measurable" is its own exit state and names the file it looked for, so a
    repo with no frame list cannot come out green by accident. That is the same
    distinction as a gate that can fail: a check that never ran is not a pass.

Needs no captures and takes seconds.

    python3 checks/frame_reproduction.py --repo /path/to/clone
    python3 checks/frame_reproduction.py --repo . --json

Exit 0 the tree matches the composer, 1 it does not, 2 not measurable.
"""
import argparse, ast, glob, json, os, re, sys

SETS = {
    # config list name -> the directories it may be drawn into, under
    # store/screenshots. A repo that draws the tablet set into app-store-ipad and
    # one that uses ipad are both right; the composer decides, not this file.
    "APPLE": ("app-store",),
    "PLAY": ("google-play",),
    "IPAD": ("ipad", "app-store-ipad"),
}
WORKFLOWS = (".github/workflows/screenshots.yml", ".github/workflows/captures.yml",
             ".github/workflows/store.yml", ".github/workflows/check.yml")


def composer_from_workflow(repo):
    """The script the workflow invokes to draw the set, or None."""
    for rel in WORKFLOWS:
        path = os.path.join(repo, rel)
        if not os.path.isfile(path):
            continue
        text = open(path, encoding="utf-8", errors="replace").read()
        for line in text.splitlines():
            m = re.search(r"python3?\s+([\w./-]*(?:render|compose)[\w./-]*\.py)", line)
            if m:
                return rel, m.group(1)
    return None, None


def find_composers(repo):
    """Every set_config-like file, and every render-like one."""
    configs, renders = [], []
    for pattern in ("store/screenshots/tools/set_config*.py", "**/set_config*.py"):
        configs += glob.glob(os.path.join(repo, pattern), recursive=True)
    for pattern in ("store/screenshots/tools/render*.py", "**/render*.py"):
        renders += glob.glob(os.path.join(repo, pattern), recursive=True)
    return sorted(set(configs)), sorted(set(renders))


def _bound(node, default):
    """A slice bound as an int, including the negative form `[:-1]`."""
    if node is None:
        return default
    if isinstance(node, ast.Constant) and isinstance(node.value, int):
        return node.value
    if (isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub)
            and isinstance(node.operand, ast.Constant)
            and isinstance(node.operand.value, int)):
        return -node.operand.value
    return default


def declared_lists(config_path):
    """{list name: [capture names]} read with ast - the module is not executed.

    Executing it would need the app's own modules and a palette; the lists are
    literals, and a literal can be read without running anything.
    """
    tree = ast.parse(open(config_path, encoding="utf-8").read(), filename=config_path)
    out = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if not isinstance(target, ast.Name) or target.id not in SETS:
                continue
            if isinstance(node.value, ast.List):
                names = []
                for elt in node.value.elts:
                    if isinstance(elt, ast.Tuple) and elt.elts:
                        first = elt.elts[0]
                        if isinstance(first, ast.Constant) and isinstance(first.value, str):
                            names.append(first.value)
                out[target.id] = names
            elif isinstance(node.value, ast.BinOp):
                # IPAD = APPLE[:-1] + [...]: the head is a slice of a list this
                # file already declared, the tail is a literal. Reading only the
                # tail said a ten-frame set declared one frame.
                names = []
                head = node.value.left
                if (isinstance(head, ast.Subscript) and isinstance(head.value, ast.Name)
                        and isinstance(head.slice, ast.Slice)
                        and head.value.id in out):
                    base = out[head.value.id]
                    lo = _bound(head.slice.lower, 0)
                    hi = _bound(head.slice.upper, None)
                    names.extend(base[lo:hi])
                tail = node.value.right
                if isinstance(tail, ast.List):
                    for elt in tail.elts:
                        if isinstance(elt, ast.Tuple) and elt.elts:
                            first = elt.elts[0]
                            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                                names.append(first.value)
                out[target.id] = names
    return out


def tree_frames(repo, directories, lang):
    """(directory used, frames) for the first of these that exists."""
    for directory in directories:
        d = os.path.join(repo, "store", "screenshots", directory, lang)
        if os.path.isdir(d):
            return directory, sorted(os.path.basename(p)
                                     for p in glob.glob(os.path.join(d, "*.png")))
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--langs", default="en,ar")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    repo = os.path.abspath(args.repo)
    wf, invoked = composer_from_workflow(repo)
    configs, renders = find_composers(repo)

    if not configs:
        print("not measurable: no composer frame list under %s (looked for "
              "store/screenshots/tools/set_config*.py)" % repo)
        return 2
    if len(configs) > 1 and not invoked:
        print("not measurable: %d composer configs and the workflow names none of "
              "them - say which one draws the set: %s"
              % (len(configs), ", ".join(os.path.relpath(c, repo) for c in configs)))
        return 2
    config = configs[0]
    if invoked:
        # The invoked script lives beside its own config; prefer that one.
        beside = os.path.join(os.path.dirname(os.path.join(repo, invoked)),
                              "set_config.py")
        if os.path.isfile(beside):
            config = beside
    rel_config = os.path.relpath(config, repo)
    if not renders:
        print("not measurable: no renderer under %s to read the composer from" % repo)
        return 2

    lists = declared_lists(config)
    if not lists:
        print("not measurable: %s declares none of APPLE, PLAY or IPAD" % rel_config)
        return 2

    problems, checked = [], 0
    report = {"composer": rel_config, "workflow": wf, "invoked": invoked, "sets": {}}
    for name, directories in SETS.items():
        if name not in lists:
            continue
        expected = lists[name]
        entry = {"declared": len(expected), "languages": {}}
        for lang in [x for x in args.langs.split(",") if x]:
            directory, frames = tree_frames(repo, directories, lang)
            if frames is None:
                entry["languages"][lang] = {"missing_dir": True}
                problems.append("%s/%s: no directory for the %s set (looked for %s)"
                                % (directories[0], lang, name, ", ".join(directories)))
                continue
            checked += 1
            want = ["%02d.png" % (i + 1) for i in range(len(expected))]
            extra = [f for f in frames if f not in want]
            absent = [f for f in want if f not in frames]
            entry["languages"][lang] = {"declared": len(want), "in_tree": len(frames),
                                        "extra": extra, "absent": absent}
            for f in absent:
                problems.append("%s/%s/%s is declared and not in the tree"
                                % (directory, lang, f))
            for f in extra:
                problems.append("%s/%s/%s is in the tree and not declared"
                                % (directory, lang, f))
        report["sets"][name] = entry

    if args.json:
        print(json.dumps({"ok": not problems, "checked": checked,
                          "problems": problems, **report}, indent=1))
    else:
        print("composer: %s%s" % (rel_config,
                                  " (invoked by %s)" % wf if wf else
                                  " (no workflow names it; read directly)"))
        for name, entry in report["sets"].items():
            for lang, d in entry["languages"].items():
                if d.get("missing_dir"):
                    print("  %-5s %-2s  no directory" % (name, lang))
                else:
                    print("  %-5s %-2s  declared %d, in tree %d%s"
                          % (name, lang, d["declared"], d["in_tree"],
                             "" if not (d["extra"] or d["absent"])
                             else "  +%d -%d" % (len(d["extra"]), len(d["absent"]))))
        for p in problems:
            print("MISMATCH " + p)
        print("%d set(s) per language checked, %d problem(s)" % (checked, len(problems)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
