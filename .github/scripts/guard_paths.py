#!/usr/bin/env python3
"""Every path a workflow runs out of the guard checkout must exist in it.

The compliance job checks the guard out sparse and then runs its files by path. On
22 December that pairing broke silently: the sparse list carried .github/scripts, the
self-test ran store-sheet/checks/price_gate.py, and the file was never fetched - so
every caller's compliance job died on a missing file before it had judged the app at
all, and the wiring check stayed green because the step was wired.

Wiring a step is not the same as the step being able to run. This asserts the second
thing: the paths the workflow names exist in the tree it names them from.

    python3 .github/scripts/guard_paths.py            # judge this checkout
    python3 .github/scripts/guard_paths.py --selftest # prove it catches a missing file
"""
import pathlib
import re
import sys
import tempfile

WORKFLOW = ".github/workflows/flutter-check.yml"
PATTERN = re.compile(r"\.shared-guard/([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)")


def referenced(root: pathlib.Path) -> list[str]:
    path = root / WORKFLOW
    if not path.exists():
        raise SystemExit(
            f"guard paths: {WORKFLOW} is not in the guard checkout at {root}. The "
            f"sparse checkout must carry .github/workflows, or this check cannot "
            f"read the workflow it is checking.")
    text = path.read_text(encoding="utf-8")
    return sorted(set(PATTERN.findall(text)))


def missing(root: pathlib.Path) -> list[str]:
    return [p for p in referenced(root) if not (root / p).exists()]


def main(argv: list[str]) -> int:
    if "--selftest" in argv:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / WORKFLOW).parent.mkdir(parents=True)
            (root / "present.py").write_text("print('ok')\n", encoding="utf-8")
            (root / WORKFLOW).write_text(
                "run: python3 .shared-guard/present.py --selftest\n"
                "run: python3 .shared-guard/absent/nothing.py --selftest\n",
                encoding="utf-8")
            caught = missing(root)
            if caught != ["absent/nothing.py"]:
                print(f"guard paths selftest: expected the absent file to be caught, "
                      f"got {caught}")
                return 1
            print("guard paths self-test: a referenced file that is not in the checkout "
                  "is caught, a present one is not")
            return 0

    # The guard checkout, not the caller's tree: this script runs as
    # .shared-guard/.github/scripts/guard_paths.py from the app's working
    # directory, and the workflow it reads lives beside it in the guard.
    root = pathlib.Path(__file__).resolve().parents[2]
    gone = missing(root)
    if gone:
        for p in gone:
            print(f"::error file={WORKFLOW}::the workflow runs .shared-guard/{p}, which "
                  f"is not in the checkout it runs from")
        print(f"guard paths: {len(gone)} referenced file(s) missing; the compliance job "
              f"would fail on the path rather than on the app")
        return 1
    print(f"guard paths: every file the workflow runs out of the guard checkout is "
          f"there ({len(referenced(root))} checked)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
