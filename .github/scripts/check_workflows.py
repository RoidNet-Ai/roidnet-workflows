#!/usr/bin/env python3
"""Refuse a workflow file that GitHub cannot parse, before it reaches main.

Why this exists: a duplicate key in flutter-android-release.yml is not a YAML
error. PyYAML keeps the last one and says nothing, GitHub rejects the whole
called workflow, and every caller's dispatch fails with "X is already defined".
That happened on 22 December with ADMOB_APP_ID and blocked 45 apps for four
minutes. A parse check on the pull request is the gate; a habit is not.

    python3 check_workflows.py [paths...]      # defaults to .github/workflows
"""
import sys
from pathlib import Path

import yaml


class DupLoader(yaml.SafeLoader):
    pass


def _construct_mapping(loader, node, deep=False):
    seen = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise yaml.constructor.ConstructorError(
                None, None, "duplicate key %r" % (key,), key_node.start_mark
            )
        seen.add(key)
    return yaml.SafeLoader.construct_mapping(loader, node, deep=deep)


DupLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping)


def files(argv):
    if argv:
        for a in argv:
            p = Path(a)
            if p.is_dir():
                yield from sorted(p.rglob("*.yml"))
                yield from sorted(p.rglob("*.yaml"))
            else:
                yield p
        return
    yield from sorted(Path(".github/workflows").rglob("*.yml"))
    yield from sorted(Path(".github/workflows").rglob("*.yaml"))


def check(path):
    text = path.read_text(encoding="utf-8")
    try:
        doc = yaml.load(text, Loader=DupLoader)
    except yaml.YAMLError as e:
        return "does not parse: %s" % e
    if not isinstance(doc, dict):
        return "is not a mapping at the top level"
    if "jobs" not in doc:
        return "has no jobs:"
    if not isinstance(doc["jobs"], dict) or not doc["jobs"]:
        return "has an empty jobs:"
    for name, job in doc["jobs"].items():
        if not isinstance(job, dict):
            return "job %r is not a mapping" % name
        uses = job.get("uses")
        steps = job.get("steps")
        if uses and steps:
            return "job %r has both uses: and steps:" % name
        if not uses and not steps:
            return "job %r has neither uses: nor steps:" % name
        if steps is not None and not isinstance(steps, list):
            return "job %r has steps: that is not a list" % name
    return ""


def main(argv):
    bad = 0
    checked = 0
    for path in files(argv):
        if not path.is_file():
            continue
        checked += 1
        problem = check(path)
        if problem:
            bad += 1
            print("::error file=%s::%s %s" % (path, path, problem))
        else:
            print("ok %s" % path)
    if not checked:
        print("::error::No workflow files found to check.")
        return 1
    print("%d checked, %d refused" % (checked, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
