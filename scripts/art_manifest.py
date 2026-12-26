#!/usr/bin/env python3
"""Write or verify store/art_manifest.txt: the sha256 of every shipping graphic.

The defect this exists for: a composed frame changes and nothing goes red, so the change
reaches a store page with only a person looking as the defence. awscloudpractitioner's
feature graphic still said 1,107 questions against a bank of 1,247 while the generator's
output was current, and no text gate could see paint.

    python3 scripts/art_manifest.py --write .     # rewrite the manifest for this repo
    python3 scripts/art_manifest.py --check .     # exit 1 when a shipping file moved,
                                                  # or a Play screenshot is past 2:1
    python3 scripts/art_manifest.py --ratio .     # only the 2:1 rule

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


PLAY_SHOT = re.compile(r"^fastlane/metadata/android/[^/]+/images/phoneScreenshots/.+\.png$")
PLAY_MAX_RATIO = 2.0


def png_size(root, path):
    """Width and height out of the IHDR, without decoding the image."""
    with open(os.path.join(root, path), "rb") as fh:
        head = fh.read(24)
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        return None
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def play_ratio(root, files=None):
    """Google Play's 2:1 rule, on the files a repo would upload.

    "The maximum dimension of your screenshot can't be more than twice as long as the
    minimum dimension" (Play Console Help, preview assets). A phone capture straight off
    a 20:9 panel is 2.22:1 and is refused at upload, so a repo whose committed Play art
    is a raw capture is a repo one upload away from a rejected listing - or, worse, from
    replacing live in-spec art with art Play will not take.

    Measured over the fleet on 26 Dec 2026: of 41 public repos with committed Play art,
    five hold 1170x2532 (2.164:1) and one holds 1290x2796 (2.167:1); two hold 1080x2160,
    which is exactly 2.00:1 and passes. Only Play is checked: the App Store's 1320x2868
    is 2.17:1 by Apple's own requirement and must not be flagged here.
    """
    bad, checked = [], 0
    for rel in (files if files is not None else shipping_files(root)):
        if not PLAY_SHOT.search(rel):
            continue
        if not os.path.exists(os.path.join(root, rel)):
            continue  # a manifest line with no file is --check's finding, not this rule's
        size = png_size(root, rel)
        if not size:
            continue
        checked += 1
        w, h = size
        if max(w, h) > PLAY_MAX_RATIO * min(w, h):
            bad.append(f"{rel}: {w}x{h} is {max(w, h) / min(w, h):.3f}:1, past Play's 2:1 cap "
                       f"- the longest side may be at most twice the shortest")
    return checked, bad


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
    shots, ratio_bad = play_ratio(root)
    missing = [p for p in shipping_files(root) if p not in listed]
    for rel in missing[:5]:
        print(f"note: {rel} ships and is not in the manifest (run --write)")
    if len(missing) > 5:
        print(f"note: ... and {len(missing) - 5} more shipping graphics are not in the manifest")
    if bad or ratio_bad:
        for b in bad + ratio_bad:
            print("FAIL " + b)
        # Two different findings, two different numbers: a hash mismatch is art that
        # changed without the writer, a ratio failure is art the store will refuse.
        # One summary line for both said "changed without the manifest" about frames
        # whose bytes had not moved at all.
        if bad:
            print(f"\n{len(bad)} shipping graphic(s) changed without the manifest.")
        if ratio_bad:
            print(f"\n{len(ratio_bad)} Play screenshot(s) past the 2:1 cap.")
        return 1
    print(f"ok: {checked} shipping graphics match the manifest, "
          f"{shots} Play phone screenshots inside the 2:1 cap")
    return 0


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    root = args[0] if args else "."
    if "--write" in sys.argv:
        return write(root)
    if "--check" in sys.argv:
        return check(root)
    if "--ratio" in sys.argv:
        shots, bad = play_ratio(root)
        for b in bad:
            print("FAIL " + b)
        print(f"{shots} Play phone screenshots checked, {len(bad)} past the 2:1 cap")
        return 1 if bad else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
