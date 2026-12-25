#!/usr/bin/env python3
"""Write or verify store/art_manifest.txt: the sha256 of every shipping graphic.

The defect this exists for: a composed frame changes and nothing goes red, so the change
reaches a store page with only a person looking as the defence. awscloudpractitioner's
feature graphic still said 1,107 questions against a bank of 1,247 while the generator's
output was current, and no text gate could see paint.

    python3 scripts/art_manifest.py --write .     # rewrite the manifest for this repo
    python3 scripts/art_manifest.py --check .     # exit 1 when a shipping file moved

A repo with no manifest passes --check with a note: the gate exists to verify what a repo
claims, not to invent a claim for it. Format matches the five repos that already do this -
`path<TAB>sha256` with a comment header - so their manifests keep working.
"""
import hashlib
import os
import pathlib
import re
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import frame_paths  # noqa: E402  (states where frames live and how they are drawn)

MANIFEST = "store/art_manifest.txt"
IMG = re.compile(r"\.(png|jpg|jpeg|webp)$", re.I)
SHIPS = re.compile(r"^(store/|fastlane/screenshots/|fastlane/metadata/|\.github/store-icons/)")
SKIP = ("assets/", "android/", "ios/", "test/", "integration_test/")


def shipping_files(root):
    out = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True).stdout.splitlines()
    for path in out:
        if not IMG.search(path) or path.startswith(SKIP):
            continue
        if SHIPS.search(path):
            yield path


def digest(root, path):
    h = hashlib.sha256()
    with open(os.path.join(root, path), "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write(root):
    files = sorted(shipping_files(root))
    if not files:
        print("no shipping graphics found; nothing written")
        return 1
    lines = [
        "# Shipping graphics the store uploads, and the sha256 of each.",
        "# Written by RoidNet-Ai/roidnet-workflows .github/scripts/art_manifest.py "
        "--write; checked by --check.",
        "# The script lives in the kit, not in this repo: an app has no scripts/art_manifest.py.",
        "# A line that no longer matches is a graphic that changed without the manifest,",
        "# which is how a stale count or a stale screenshot reaches a store page.",
    ]
    for path in files:
        lines.append(f"{path}\t{digest(root, path)}")
    os.makedirs(os.path.join(root, "store"), exist_ok=True)
    with open(os.path.join(root, MANIFEST), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"wrote {MANIFEST}: {len(files)} shipping graphics")
    return 0


def check(root):
    path = os.path.join(root, MANIFEST)
    if not os.path.exists(path):
        print(f"note: no {MANIFEST} in this repo, nothing to verify")
        return 0
    bad, checked = [], 0
    listed = set()
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        rel, want = parts[0], parts[1]
        listed.add(rel)
        full = os.path.join(root, rel)
        if not os.path.exists(full):
            bad.append(f"{rel}: listed in the manifest but not on disk")
            continue
        checked += 1
        got = digest(root, rel)
        if got != want:
            bad.append(f"{rel}: sha256 {got[:16]}... but the manifest says {want[:16]}...")
    missing = [p for p in shipping_files(root) if p not in listed]
    for rel in missing[:5]:
        print(f"note: {rel} ships and is not in the manifest (run --write)")
    if len(missing) > 5:
        print(f"note: ... and {len(missing) - 5} more shipping graphics are not in the manifest")
    if bad:
        for b in bad:
            print("FAIL " + b)
        print(f"\n{len(bad)} shipping graphic(s) changed without the manifest.")
        # A generator that draws with system fonts produces different bytes on a
        # different machine, so a byte difference is not by itself a picture that
        # changed. Say which of the two this repo can be judged on: the committed
        # bytes are still compared here, but a re-render claim would be about the
        # machine rather than the repo.
        try:
            vendored, why = frame_paths.fonts_vendored(root)
        except NameError:
            vendored, why = True, ""
        if not vendored:
            print("note: cannot verify byte-identical output: the generator uses system "
                  "fonts (%s). A re-render on another machine can change these bytes "
                  "without changing the picture." % why)
        return 1
    print(f"ok: {checked} shipping graphics match the manifest")
    return 0


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    root = args[0] if args else "."
    if "--write" in sys.argv:
        return write(root)
    if "--check" in sys.argv:
        return check(root)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
