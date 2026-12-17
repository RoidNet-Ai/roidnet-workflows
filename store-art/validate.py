"""Local validator for a store-art result set.

    python3 validate.py RESULTS_DIR MANIFEST.json \
        --task-id TASK --expect-source-sha SHA --expect-generator-sha SHA

The results folder holds the PNG files; the manifest (source record, schema
in contract.MANIFEST_SCHEMA) says what each file claims to be. Claims are
never inferred from file names. Every claim that can be checked against the
bytes is checked: PNG structure and CRCs, exact contract size, SHA-256 of
the file, exact duplicates, near-duplicate screen content (average hash),
completeness of scenes and locales, and the capture source (an Android
capture does not fill an Apple slot, and one capture cannot be claimed by
two platforms, two locales or two scenes).

SHA pinning: the expected task id and the expected source/generator SHAs
come from the task record, supplied by the caller -- not from the manifest,
which could assert anything. A result whose manifest names a different
(stale) source or generator SHA is rejected. --allow-unpinned exists for
ad-hoc local checks and is reported as unverified in the output; it is not
a way to accept a task result.

Technical success and visual approval are separate axes in the report:
technical pass/fail, visual pending/approved/rejected, and an overall state
of rejected, technical_pass_pending_visual or approved. This tool never
approves art visually; it only carries the recorded visual state through.

Exit codes: 0 technical pass, 1 rejected, 2 usage or unreadable input.
With --require-visual-approved, a pending visual review also exits 1.

Pixel decoding uses Pillow when importable (store-sheet already needs it)
and otherwise a standard-library PNG decoder. The stdlib decoder is correct
but slow on large filtered PNGs; Pillow is the practical choice for a full
82-file set. Average hashes are comparable within one run/decoder only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import sys
import zlib
from datetime import datetime
from pathlib import Path

import contract

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
AHASH_SIZE = 16                 # 16x16 average hash = 256 bits
DEFAULT_SIMILARITY = 8          # hamming distance, same locale+kind, scenes
DEFAULT_CROSS_LOCALE = 2        # same kind+scene across ar/en: near-identical
BLANK_STDDEV = 1.0              # thumbnail stddev (0..255) below this is blank


# ---------------------------------------------------------------- PNG layer

class PngError(ValueError):
    pass


def parse_png(raw: bytes) -> dict:
    """Structural PNG check: signature, chunk CRCs, IHDR, IDAT, IEND.

    Returns header facts and the concatenated IDAT payload. Raises PngError
    with a short reason for anything malformed. Does not decode pixels.
    """
    if len(raw) < 8 or raw[:8] != PNG_SIGNATURE:
        raise PngError("not a PNG (bad signature)")
    pos, idat, header, seen_iend = 8, bytearray(), None, False
    while pos + 8 <= len(raw):
        length = struct.unpack(">I", raw[pos:pos + 4])[0]
        ctype = raw[pos + 4:pos + 8]
        end = pos + 8 + length
        if end + 4 > len(raw):
            raise PngError(f"truncated chunk {ctype!r}")
        data = raw[pos + 8:end]
        crc = struct.unpack(">I", raw[end:end + 4])[0]
        if zlib.crc32(ctype + data) & 0xFFFFFFFF != crc:
            raise PngError(f"CRC mismatch in chunk {ctype.decode('latin1')}")
        if header is None and ctype != b"IHDR":
            raise PngError("first chunk is not IHDR")
        if ctype == b"IHDR":
            if header is not None or length != 13:
                raise PngError("malformed IHDR")
            width, height, depth, color, comp, filt, interlace = struct.unpack(
                ">IIBBBBB", data)
            if width == 0 or height == 0 or comp != 0 or filt != 0:
                raise PngError("malformed IHDR fields")
            if color not in (0, 2, 3, 4, 6) or depth not in (1, 2, 4, 8, 16):
                raise PngError(f"unsupported color type {color} / depth {depth}")
            header = {"width": width, "height": height, "bit_depth": depth,
                      "color_type": color, "interlace": interlace}
        elif ctype == b"IDAT":
            idat += data
        elif ctype == b"PLTE":
            header["palette"] = data
        elif ctype == b"IEND":
            seen_iend = True
            break
        pos = end + 4
    if header is None:
        raise PngError("missing IHDR")
    if not idat:
        raise PngError("missing IDAT")
    if not seen_iend:
        raise PngError("missing IEND")
    header["idat"] = bytes(idat)
    return header


_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def _unfilter(raw: bytes, width: int, height: int, bpp: int) -> list[bytes]:
    """Reverse PNG row filters. raw is the inflated IDAT stream."""
    stride = width * bpp
    if len(raw) != height * (stride + 1):
        raise PngError(
            f"inflated IDAT is {len(raw)} bytes, expected "
            f"{height * (stride + 1)} for {width}x{height}")
    rows, prev, pos = [], bytearray(stride), 0
    for _ in range(height):
        ftype = raw[pos]
        line = bytearray(raw[pos + 1:pos + 1 + stride])
        pos += stride + 1
        if ftype == 0:
            pass
        elif ftype == 1:  # Sub
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif ftype == 2:  # Up, bytewise add without cross-byte carry (SWAR)
            a = int.from_bytes(line, "big")
            b = int.from_bytes(prev, "big")
            mask = int.from_bytes(b"\x7f" * stride, "big")
            line = bytearray((((a & mask) + (b & mask)) ^ ((a ^ b) & ~mask))
                             .to_bytes(stride, "big"))
        elif ftype == 3:  # Average
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:  # Paeth
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pred) & 0xFF
        else:
            raise PngError(f"unknown row filter {ftype}")
        rows.append(bytes(line))
        prev = line
    return rows


def _gray_at(row: bytes, x: int, color: int, palette) -> int:
    """Grayscale value of pixel x in a reconstructed 8-bit row."""
    if color == 0:
        return row[x]
    if color == 3:
        i = row[x] * 3
        if palette is None or i + 2 >= len(palette):
            raise PngError("palette index out of range")
        r, g, b = palette[i], palette[i + 1], palette[i + 2]
    elif color == 2:
        r, g, b = row[x * 3], row[x * 3 + 1], row[x * 3 + 2]
    elif color == 4:
        return row[x * 2]
    else:  # 6, alpha ignored like Pillow's convert('L')
        r, g, b = row[x * 4], row[x * 4 + 1], row[x * 4 + 2]
    return (r * 299 + g * 587 + b * 114) // 1000


def thumbnail_stdlib(header: dict, size: int = AHASH_SIZE) -> list[int]:
    """size*size grayscale thumbnail via the stdlib decoder (sampled cells).

    Supports 8/16-bit non-interlaced PNGs. Each thumbnail cell averages a
    4x4 sample grid inside the cell, which is plenty for near-duplicate
    detection and keeps large images cheap once rows are reconstructed.
    """
    if header["interlace"]:
        raise PngError("interlaced PNG needs Pillow to decode")
    depth, color = header["bit_depth"], header["color_type"]
    if depth not in (8, 16):
        raise PngError(f"bit depth {depth} needs Pillow to decode")
    width, height = header["width"], header["height"]
    channels = _CHANNELS[color]
    bpp = channels * (depth // 8)
    try:
        inflated = zlib.decompress(header["idat"])
    except zlib.error as exc:
        raise PngError(f"IDAT does not inflate: {exc}") from exc
    rows = _unfilter(inflated, width, height, bpp)
    if depth == 16:  # keep the high byte of each sample
        rows = [row[0::2] for row in rows]
    palette = header.get("palette")
    thumb = []
    for ty in range(size):
        for tx in range(size):
            total = 0
            for sy in range(4):
                y = min(height - 1, int((ty + (sy + 0.5) / 4) * height / size))
                row = rows[y]
                for sx in range(4):
                    x = min(width - 1, int((tx + (sx + 0.5) / 4) * width / size))
                    total += _gray_at(row, x, color, palette)
            thumb.append(total // 16)
    return thumb


def thumbnail_pillow(path: Path, size: int = AHASH_SIZE) -> list[int]:
    from PIL import Image  # local import: optional dependency
    with Image.open(path) as img:
        img.load()
        small = img.convert("L").resize((size, size), Image.BOX)
        return list(small.getdata())


def average_hash(thumb: list[int]) -> int:
    mean = sum(thumb) / len(thumb)
    bits = 0
    for value in thumb:
        bits = (bits << 1) | (1 if value > mean else 0)
    return bits


def _stddev(values: list[int]) -> float:
    mean = sum(values) / len(values)
    return math.sqrt(sum((v - mean) ** 2 for v in values) / len(values))


# ----------------------------------------------------------------- validator

def _is_iso8601(value) -> bool:
    if not isinstance(value, str) or not value:
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def validate(results_dir, manifest, *, expected_task_id=None,
             expected_source_sha=None, expected_generator_sha=None,
             seen_task_ids=(), decoder="auto", allow_unpinned=False,
             similarity=DEFAULT_SIMILARITY,
             cross_locale_similarity=DEFAULT_CROSS_LOCALE) -> dict:
    """Validate a result set. `manifest` is the parsed source record dict.

    Returns the report dict described in the module docstring. Never raises
    for a bad result set -- badness is reported; raises only for a results
    folder that does not exist.
    """
    root = Path(results_dir)
    if not root.is_dir():
        raise FileNotFoundError(f"results folder not found: {root}")
    root = root.resolve()

    problems = []

    def problem(code, detail, item=None):
        entry = {"code": code, "detail": detail}
        if item is not None:
            entry.update({k: item.get(k) for k in ("locale", "kind", "index", "path")})
            item.setdefault("problems", []).append(code)
        problems.append(entry)

    report = {
        "contract_version": contract.CONTRACT_VERSION,
        "decoder": decoder,
        "task_id": None, "app": None,
        "source_sha": None, "generator_sha": None,
        "sha_pinning": "unverified",
        "technical": "fail", "visual_review": "pending",
        "overall": "rejected",
        "overall_ar": "مرفوض",
        "counts": {"expected": contract.totals()["total"],
                   **{k: contract.totals()[k] for k in ("core", "extra")},
                   "present": 0, "technical_pass": 0},
        "problems": problems, "items": [], "missing": [],
    }

    if not isinstance(manifest, dict):
        problem("manifest_not_object", "manifest is not a JSON object")
        return report

    # --- task identity and SHA pinning (expected values come from the task)
    if manifest.get("contract_version") != contract.CONTRACT_VERSION:
        problem("contract_version_mismatch",
                f"manifest contract_version={manifest.get('contract_version')!r}, "
                f"expected {contract.CONTRACT_VERSION}")
    task_id = manifest.get("task_id")
    report["task_id"] = task_id if isinstance(task_id, str) else None
    if not isinstance(task_id, str) or not task_id.strip():
        problem("missing_task_id", "manifest has no task_id")
    elif task_id in set(seen_task_ids or ()):
        problem("duplicate_task",
                f"task {task_id!r} already has a result; a second result "
                "for the same task is refused")
    if expected_task_id is not None and task_id != expected_task_id:
        problem("task_id_mismatch",
                f"manifest task_id={task_id!r}, task expects {expected_task_id!r}")

    app = manifest.get("app") if isinstance(manifest.get("app"), dict) else {}
    report["app"] = {"package": app.get("package"), "version": app.get("version")}
    if not isinstance(app.get("package"), str) or not contract.PACKAGE.fullmatch(app["package"]):
        problem("bad_package", f"app.package={app.get('package')!r} is not a package id")
    if not isinstance(app.get("version"), str) or not app["version"].strip():
        problem("bad_version", "app.version is missing")

    pinned = True
    for field, expected in (("source_sha", expected_source_sha),
                            ("generator_sha", expected_generator_sha)):
        value = manifest.get(field)
        report[field] = value if isinstance(value, str) else None
        if not isinstance(value, str) or not contract.GIT_SHA.fullmatch(value):
            problem(f"bad_{field}", f"{field}={value!r} is not a 40-hex git SHA")
            pinned = False
        elif expected is None:
            pinned = False
        elif value != expected:
            problem(f"stale_{field}",
                    f"manifest {field}={value} does not match the task's "
                    f"pinned {expected}; stale or foreign result refused")
    report["sha_pinning"] = "verified" if pinned else "unverified"
    if not pinned and not allow_unpinned and (
            expected_source_sha is None or expected_generator_sha is None):
        problem("sha_unpinned",
                "no expected source/generator SHA supplied by the task; "
                "the manifest's SHAs are self-asserted and unverified")

    # --- items against the contract slots
    raw_items = manifest.get("items")
    if not isinstance(raw_items, list):
        problem("items_not_list", "manifest items is not a list")
        raw_items = []

    expected_slots = {contract.slot_key(s["locale"], s["kind"], s["index"]): s
                      for s in contract.slots()}
    seen_slots, items = {}, []
    for raw in raw_items:
        if not isinstance(raw, dict):
            problem("item_not_object", f"item is not an object: {raw!r}")
            continue
        item = {"locale": raw.get("locale"), "kind": raw.get("kind"),
                "index": raw.get("index"), "path": raw.get("path"),
                "problems": []}
        items.append(item)
        key = contract.slot_key(item["locale"], item["kind"], item["index"])
        slot = expected_slots.get(key)
        if slot is None:
            problem("unknown_slot",
                    f"no contract slot for locale={item['locale']!r} "
                    f"kind={item['kind']!r} index={item['index']!r}", item)
            continue
        item.update({"tier": slot["tier"], "store": slot["store"],
                     "expected_width": slot["width"],
                     "expected_height": slot["height"]})
        if key in seen_slots:
            problem("duplicate_slot",
                    f"slot {key} appears more than once in the manifest", item)
        seen_slots.setdefault(key, item)
        for field in ("source_sha", "generator_sha"):
            if field in raw and raw[field] != manifest.get(field):
                problem(f"item_{field}_mismatch",
                        f"item {field}={raw[field]!r} differs from the "
                        f"task record {manifest.get(field)!r}", item)
        visual = raw.get("visual_review", "pending")
        item["visual_review"] = visual
        if visual not in contract.VISUAL_STATES:
            problem("bad_visual_state", f"visual_review={visual!r}", item)
            item["visual_review"] = "pending"
        _check_capture(raw, slot, item, problem)
        _check_file(root, raw, slot, item, problem, decoder)

    for key, slot in expected_slots.items():
        if key not in seen_slots:
            entry = {"locale": slot["locale"], "kind": slot["kind"],
                     "index": slot["index"], "tier": slot["tier"]}
            report["missing"].append(entry)
            problem("missing_scene",
                    f"missing {slot['locale']} {slot['kind']} #{slot['index']} "
                    f"({slot['width']}x{slot['height']})", dict(entry))

    _check_duplicates_and_similarity(items, problem, similarity,
                                     cross_locale_similarity)
    _check_unlisted_files(root, items, problem)

    report["items"] = items
    report["counts"]["present"] = len(seen_slots)
    report["counts"]["technical_pass"] = sum(
        1 for i in items if not i["problems"])
    visuals = [i.get("visual_review", "pending") for i in items]
    if visuals and all(v == "approved" for v in visuals) \
            and len(seen_slots) == len(expected_slots):
        report["visual_review"] = "approved"
    elif "rejected" in visuals:
        report["visual_review"] = "rejected"
    else:
        report["visual_review"] = "pending"

    technical_pass = not problems
    report["technical"] = "pass" if technical_pass else "fail"
    if not technical_pass or report["visual_review"] == "rejected":
        report["overall"], report["overall_ar"] = "rejected", "مرفوض"
    elif report["visual_review"] == "approved":
        report["overall"], report["overall_ar"] = "approved", "ناجح تقنيا ومعتمد بصريا"
    else:
        report["overall"] = "technical_pass_pending_visual"
        report["overall_ar"] = "ناجح تقنيا، ينتظر مراجعة بصرية"
    return report


def _check_capture(raw, slot, item, problem):
    capture = raw.get("capture")
    if not isinstance(capture, dict):
        problem("missing_capture_source",
                "item has no capture source record; state is not inferred "
                "from the file name", item)
        return
    platform = capture.get("platform")
    item["capture_platform"] = platform
    item["capture_sha256"] = capture.get("sha256")
    if platform not in contract.CAPTURE_PLATFORMS:
        problem("bad_capture_platform", f"capture.platform={platform!r}", item)
    elif platform != slot["capture_platform"]:
        if slot["capture_platform"] == "ios" and platform == "android":
            problem("android_capture_as_ios",
                    "underlying capture is Android; it cannot fill an Apple "
                    "slot however it was resized", item)
        else:
            problem("capture_platform_mismatch",
                    f"capture platform {platform} does not match slot "
                    f"platform {slot['capture_platform']}", item)
    if not isinstance(capture.get("environment"), str) \
            or not capture["environment"].strip():
        problem("missing_capture_environment",
                "capture.environment (device/emulator/simulator) is missing", item)
    if not _is_iso8601(capture.get("captured_at")):
        problem("bad_captured_at",
                f"capture.captured_at={capture.get('captured_at')!r} is not ISO-8601",
                item)
    sha = capture.get("sha256")
    if slot["kind"] in contract.SCENE_KINDS and sha is None:
        problem("missing_capture_sha256",
                "scene items must record the underlying capture's SHA-256", item)
    elif sha is not None and not (isinstance(sha, str) and contract.SHA256.fullmatch(sha)):
        problem("bad_capture_sha256", f"capture.sha256={sha!r}", item)


def _check_file(root, raw, slot, item, problem, decoder):
    rel = raw.get("path")
    if not isinstance(rel, str) or not rel:
        problem("missing_path", "item path is missing", item)
        return
    path = (root / rel)
    try:
        resolved = path.resolve()
    except (OSError, RuntimeError):
        problem("bad_path", f"path {rel!r} cannot be resolved", item)
        return
    if resolved != root and root not in resolved.parents:
        problem("path_escapes_results",
                f"path {rel!r} resolves outside the results folder", item)
        return
    if not resolved.is_file():
        problem("file_missing", f"file not found: {rel}", item)
        return
    raw_bytes = resolved.read_bytes()
    digest = hashlib.sha256(raw_bytes).hexdigest()
    item["sha256"] = digest
    item["bytes"] = len(raw_bytes)
    claimed = raw.get("sha256")
    if not (isinstance(claimed, str) and contract.SHA256.fullmatch(claimed)):
        problem("bad_sha256", f"item sha256={claimed!r} is not 64-hex", item)
    elif claimed != digest:
        problem("sha256_mismatch",
                f"file SHA-256 {digest} != manifest {claimed}; "
                "stale or replaced file refused", item)
    try:
        header = parse_png(raw_bytes)
    except PngError as exc:
        problem("invalid_png", str(exc), item)
        return
    item["width"], item["height"] = header["width"], header["height"]
    if (header["width"], header["height"]) != (slot["width"], slot["height"]):
        problem("wrong_size",
                f"{header['width']}x{header['height']}, contract requires "
                f"{slot['width']}x{slot['height']}", item)
    thumb = None
    use_pillow = decoder == "pil" or (decoder == "auto" and _pillow_available())
    try:
        thumb = thumbnail_pillow(resolved) if use_pillow \
            else thumbnail_stdlib(header)
    except Exception as exc:  # decode failure is a rejection, not a crash
        problem("png_decode_failed", f"{type(exc).__name__}: {exc}", item)
    if thumb is not None:
        item["ahash"] = f"{average_hash(thumb):064x}"
        item["_ahash_int"] = average_hash(thumb)
        if _stddev(thumb) < BLANK_STDDEV:
            problem("blank_image",
                    "image is (near-)flat; a blank or solid frame is not a "
                    "store screenshot", item)


_PILLOW = None


def _pillow_available() -> bool:
    global _PILLOW
    if _PILLOW is None:
        try:
            import PIL  # noqa: F401
            _PILLOW = True
        except ImportError:
            _PILLOW = False
    return _PILLOW


def _check_duplicates_and_similarity(items, problem, similarity, cross_locale):
    by_sha, by_capture = {}, {}
    for item in items:
        if item.get("sha256"):
            by_sha.setdefault(item["sha256"], []).append(item)
        if item.get("capture_sha256"):
            by_capture.setdefault(item["capture_sha256"], []).append(item)
    for digest, group in by_sha.items():
        if len(group) > 1:
            names = ", ".join(f"{i['locale']}/{i['kind']}#{i['index']}" for i in group)
            for item in group:
                problem("exact_duplicate",
                        f"identical file bytes (SHA-256 {digest[:12]}...) "
                        f"used for {names}", item)
    for digest, group in by_capture.items():
        if len(group) < 2:
            continue
        # One capture may be composed at several sizes for the same scene,
        # locale and platform (Apple phone / 1179 / iPad). Anything else --
        # another platform, locale or scene -- is reuse, not composition.
        signature = {(i["locale"], i.get("capture_platform"), i["index"])
                     for i in group}
        if len(signature) > 1:
            names = ", ".join(
                f"{i['locale']}/{i['kind']}#{i['index']}"
                f"({i.get('capture_platform')})" for i in group)
            for item in group:
                problem("capture_reused",
                        f"same underlying capture (SHA-256 {digest[:12]}...) "
                        f"claimed by {names}", item)

    hashed = [i for i in items if "_ahash_int" in i]
    for a in range(len(hashed)):
        for b in range(a + 1, len(hashed)):
            x, y = hashed[a], hashed[b]
            if x.get("sha256") and x["sha256"] == y.get("sha256"):
                continue  # already reported as exact duplicate
            distance = bin(x["_ahash_int"] ^ y["_ahash_int"]).count("1")
            same_group = (x["locale"], x["kind"]) == (y["locale"], y["kind"]) \
                and x["kind"] in contract.SCENE_KINDS
            cross = x["kind"] == y["kind"] and x["index"] == y["index"] \
                and x["locale"] != y["locale"] \
                and x["kind"] in contract.SCENE_KINDS
            if same_group and distance <= similarity:
                for item, other in ((x, y), (y, x)):
                    problem("similar_content",
                            f"screen content near-identical to "
                            f"{other['locale']}/{other['kind']}#{other['index']} "
                            f"(average-hash distance {distance}/256); "
                            "distinct scenes must show distinct screens", item)
            elif cross and distance <= cross_locale:
                for item, other in ((x, y), (y, x)):
                    problem("similar_content_cross_locale",
                            f"near-identical to the {other['locale']} version "
                            f"of the same scene (distance {distance}/256); "
                            "each locale needs its own capture", item)
    for item in items:
        item.pop("_ahash_int", None)


def _check_unlisted_files(root, items, problem):
    listed = set()
    for item in items:
        rel = item.get("path")
        if isinstance(rel, str) and rel:
            listed.add((root / rel).resolve())
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.suffix.lower() == ".png" \
                and path.resolve() not in listed:
            problem("unlisted_file",
                    f"PNG in results folder but not in the manifest: "
                    f"{path.relative_to(root)} (stale leftover refused)")


# ----------------------------------------------------------------------- CLI

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate a store-art result set against the central contract.")
    parser.add_argument("results_dir")
    parser.add_argument("manifest")
    parser.add_argument("--task-id", help="task id from the task record")
    parser.add_argument("--expect-source-sha",
                        help="pinned app source SHA from the task record")
    parser.add_argument("--expect-generator-sha",
                        help="pinned generator SHA from the task record")
    parser.add_argument("--allow-unpinned", action="store_true",
                        help="ad-hoc local check without task pinning "
                             "(reported as unverified; never for accepting "
                             "a task result)")
    parser.add_argument("--seen-task-id", action="append", default=[],
                        help="task id that already has a result (repeatable)")
    parser.add_argument("--decoder", choices=("auto", "pil", "stdlib"),
                        default="auto")
    parser.add_argument("--similarity", type=int, default=DEFAULT_SIMILARITY,
                        help="average-hash distance at/below which two scenes "
                             "count as near-identical (default %(default)s/256)")
    parser.add_argument("--require-visual-approved", action="store_true",
                        help="exit 1 unless visual review is also approved")
    parser.add_argument("--report", help="write the JSON report to this path")
    args = parser.parse_args(argv)

    if not args.allow_unpinned and not (
            args.task_id and args.expect_source_sha and args.expect_generator_sha):
        parser.error("--task-id, --expect-source-sha and "
                     "--expect-generator-sha are required (from the task "
                     "record), or pass --allow-unpinned for an ad-hoc check")
    try:
        manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"cannot read manifest: {exc}", file=sys.stderr)
        return 2
    try:
        report = validate(
            args.results_dir, manifest,
            expected_task_id=args.task_id,
            expected_source_sha=args.expect_source_sha,
            expected_generator_sha=args.expect_generator_sha,
            seen_task_ids=args.seen_task_id,
            decoder=args.decoder, similarity=args.similarity,
            allow_unpinned=args.allow_unpinned)
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if args.report:
        Path(args.report).write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    counts = report["counts"]
    print(f"{report['overall_ar']} | technical={report['technical']} "
          f"visual={report['visual_review']} "
          f"present={counts['present']}/{counts['expected']} "
          f"(core {counts['core']} + extra {counts['extra']}) "
          f"sha_pinning={report['sha_pinning']} "
          f"task={report['task_id']} source={report['source_sha']} "
          f"generator={report['generator_sha']}")
    for entry in report["problems"]:
        where = "/".join(str(entry[k]) for k in ("locale", "kind", "index")
                         if entry.get(k) is not None)
        print(f"  REJECT {entry['code']}" + (f" [{where}]" if where else "")
              + f": {entry['detail']}")
    if report["technical"] != "pass":
        return 1
    if args.require_visual_approved and report["visual_review"] != "approved":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
