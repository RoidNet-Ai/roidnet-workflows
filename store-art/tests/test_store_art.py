"""Local tests for the store-art contract and validator.

A complete synthetic 82-file set is generated once in a temp folder with the
standard library only (grayscale PNGs, 16x16 block patterns, real contract
sizes), then copied and mutated per test. No network, no store, no CI.

Run from store-art/:
    python3 -m unittest discover -s tests -v
"""
import copy
import hashlib
import json
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import contract  # noqa: E402
import validate  # noqa: E402

STORE_ART = Path(__file__).resolve().parent.parent
TASK_ID = "task-pilot-001"
SOURCE_SHA = "d17161592e3cc4ec0df607db3503b27edbdfa07c"      # app source (example)
GENERATOR_SHA = "369a9a00035d8a6b32a5cf51dbb368ea1446ee2a"   # generator (example)


def write_png(path: Path, width: int, height: int, seed: str,
              tweak_cell=None, solid=None):
    """Grayscale PNG: 16x16 solid blocks from a seeded RNG (filter 0 rows)."""
    rng = random.Random(seed)
    cells = [[solid if solid is not None else rng.randrange(30, 226)
              for _ in range(16)] for _ in range(16)]
    if tweak_cell is not None:
        y, x, delta = tweak_cell
        cells[y][x] = max(0, min(255, cells[y][x] + delta))
    comp = zlib.compressobj(1)
    idat = bytearray()
    for cy in range(16):
        row = bytearray()
        for cx in range(16):
            w = width * (cx + 1) // 16 - width * cx // 16
            row += bytes([cells[cy][cx]]) * w
        h = height * (cy + 1) // 16 - height * cy // 16
        idat += comp.compress((b"\x00" + bytes(row)) * h)
    idat += comp.flush()

    def chunk(ctype, data):
        return (struct.pack(">I", len(data)) + ctype + data
                + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                     + chunk(b"IDAT", bytes(idat)) + chunk(b"IEND", b""))


def seed_for(slot):
    if slot["kind"] in contract.SCENE_KINDS:
        return f"{slot['locale']}-{slot['capture_platform']}-scene{slot['index']}"
    return f"{slot['locale']}-{slot['kind']}"


def build_set(root: Path) -> dict:
    items = []
    for slot in contract.slots():
        rel = f"{slot['locale']}/{slot['kind']}/{slot['index']:02d}.png"
        write_png(root / rel, slot["width"], slot["height"], seed_for(slot))
        capture = {
            "platform": slot["capture_platform"],
            "environment": "android-emulator api35"
                           if slot["capture_platform"] == "android"
                           else "ios-simulator iphone16",
            "captured_at": "2026-12-17T20:00:00+03:00",
        }
        if slot["kind"] in contract.SCENE_KINDS:
            capture["sha256"] = hashlib.sha256(
                f"capture-{slot['locale']}-{slot['capture_platform']}"
                f"-{slot['index']}".encode()).hexdigest()
        items.append({
            "locale": slot["locale"], "kind": slot["kind"],
            "index": slot["index"], "path": rel,
            "sha256": hashlib.sha256((root / rel).read_bytes()).hexdigest(),
            "capture": capture, "visual_review": "pending",
        })
    return {"contract_version": contract.CONTRACT_VERSION, "task_id": TASK_ID,
            "app": {"package": "com.roidnet.islamicquiz", "version": "1.0.0+4"},
            "source_sha": SOURCE_SHA, "generator_sha": GENERATOR_SHA,
            "items": items}


def codes(report):
    return {p["code"] for p in report["problems"]}


def item_of(manifest, locale, kind, index):
    return next(i for i in manifest["items"]
                if (i["locale"], i["kind"], i["index"]) == (locale, kind, index))


class ContractTests(unittest.TestCase):
    def test_totals_42_core_40_extra(self):
        self.assertEqual(contract.totals(),
                         {"core_per_locale": 21, "extra_per_locale": 20,
                          "per_locale": 41, "core": 42, "extra": 40,
                          "total": 82})
        self.assertEqual(len(contract.slots()), 82)

    def test_sizes_per_locale(self):
        want = {"play_phone": (8, 1080, 1920), "play_feature": (1, 1024, 500),
                "apple_phone": (10, 1320, 2868),
                "apple_header": (1, 3840, 1646),
                "apple_search": (1, 3840, 2560),
                "apple_phone_1179": (10, 1179, 2556),
                "apple_ipad": (10, 2048, 2732)}
        for locale in ("ar", "en"):
            for kind, (count, w, h) in want.items():
                got = [s for s in contract.slots()
                       if s["locale"] == locale and s["kind"] == kind]
                self.assertEqual(len(got), count, (locale, kind))
                self.assertTrue(all((s["width"], s["height"]) == (w, h)
                                    for s in got), (locale, kind))


class ValidatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls.tmp.name) / "base"
        cls.manifest = build_set(cls.base)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.work = Path(tempfile.mkdtemp(dir=self.tmp.name))
        self.results = self.work / "results"
        shutil.copytree(self.base, self.results)
        self.manifest = copy.deepcopy(self.manifest)

    def run_validate(self, **kw):
        kw.setdefault("expected_task_id", TASK_ID)
        kw.setdefault("expected_source_sha", SOURCE_SHA)
        kw.setdefault("expected_generator_sha", GENERATOR_SHA)
        return validate.validate(self.results, self.manifest, **kw)

    def refresh_sha(self, item):
        item["sha256"] = hashlib.sha256(
            (self.results / item["path"]).read_bytes()).hexdigest()

    # ------------------------------------------------------------ happy path
    def test_valid_set_pending_visual(self):
        report = self.run_validate()
        self.assertEqual(report["problems"], [])
        self.assertEqual(report["technical"], "pass")
        self.assertEqual(report["visual_review"], "pending")
        self.assertEqual(report["overall"], "technical_pass_pending_visual")
        self.assertEqual(report["sha_pinning"], "verified")
        self.assertEqual(report["source_sha"], SOURCE_SHA)
        self.assertEqual(report["generator_sha"], GENERATOR_SHA)
        self.assertEqual(report["counts"]["present"], 82)
        self.assertEqual(report["counts"]["technical_pass"], 82)

    def test_valid_set_stdlib_decoder(self):
        report = self.run_validate(decoder="stdlib")
        self.assertEqual(report["problems"], [])
        self.assertEqual(report["technical"], "pass")

    def test_visual_approved_and_rejected_are_separate_axis(self):
        for item in self.manifest["items"]:
            item["visual_review"] = "approved"
        report = self.run_validate()
        self.assertEqual((report["technical"], report["overall"]),
                         ("pass", "approved"))
        item_of(self.manifest, "ar", "apple_phone", 1)["visual_review"] = "rejected"
        report = self.run_validate()
        self.assertEqual(report["technical"], "pass")   # bytes are fine...
        self.assertEqual(report["overall"], "rejected")  # ...art is not approved

    # ------------------------------------------------------------- rejections
    def test_missing_scene(self):
        item = item_of(self.manifest, "en", "apple_ipad", 7)
        (self.results / item["path"]).unlink()
        self.manifest["items"].remove(item)
        report = self.run_validate()
        self.assertIn("missing_scene", codes(report))
        self.assertEqual(report["missing"],
                         [{"locale": "en", "kind": "apple_ipad", "index": 7,
                           "tier": "extra"}])
        self.assertEqual(report["overall"], "rejected")

    def test_wrong_size(self):
        item = item_of(self.manifest, "ar", "apple_ipad", 1)
        write_png(self.results / item["path"], 2064, 2752, "ipad13")
        self.refresh_sha(item)
        report = self.run_validate()
        self.assertEqual(codes(report), {"wrong_size"})

    def test_exact_duplicate(self):
        one = item_of(self.manifest, "ar", "apple_phone", 1)
        two = item_of(self.manifest, "ar", "apple_phone", 2)
        shutil.copyfile(self.results / one["path"], self.results / two["path"])
        self.refresh_sha(two)
        report = self.run_validate()
        self.assertIn("exact_duplicate", codes(report))
        self.assertNotIn("similar_content", codes(report))

    def test_similar_content_not_exact(self):
        two = item_of(self.manifest, "ar", "apple_phone", 2)
        slot = {"locale": "ar", "kind": "apple_phone", "index": 1,
                "capture_platform": "ios"}
        write_png(self.results / two["path"], 1320, 2868, seed_for(slot),
                  tweak_cell=(0, 0, 5))  # same screen, trivial change
        self.refresh_sha(two)
        report = self.run_validate()
        self.assertIn("similar_content", codes(report))
        self.assertNotIn("exact_duplicate", codes(report))

    def test_blank_image(self):
        item = item_of(self.manifest, "en", "play_phone", 3)
        write_png(self.results / item["path"], 1080, 1920, "blank", solid=200)
        self.refresh_sha(item)
        self.assertIn("blank_image", codes(self.run_validate()))

    def test_stale_source_and_generator_sha(self):
        report = self.run_validate(expected_source_sha="0" * 40)
        self.assertIn("stale_source_sha", codes(report))
        report = self.run_validate(expected_generator_sha="f" * 40)
        self.assertIn("stale_generator_sha", codes(report))
        # unpinned is refused by default, explicit ad-hoc is marked unverified
        report = validate.validate(self.results, self.manifest)
        self.assertIn("sha_unpinned", codes(report))
        report = validate.validate(self.results, self.manifest,
                                   allow_unpinned=True)
        self.assertEqual(report["technical"], "pass")
        self.assertEqual(report["sha_pinning"], "unverified")

    def test_android_capture_disguised_as_ios(self):
        item = item_of(self.manifest, "ar", "apple_phone", 1)
        item["capture"]["platform"] = "android"
        report = self.run_validate()
        self.assertIn("android_capture_as_ios", codes(report))

    def test_capture_reused_across_platforms(self):
        play = item_of(self.manifest, "ar", "play_phone", 1)
        apple = item_of(self.manifest, "ar", "apple_phone", 1)
        apple["capture"]["sha256"] = play["capture"]["sha256"]
        report = self.run_validate()
        self.assertIn("capture_reused", codes(report))

    def test_duplicate_task_and_duplicate_slot(self):
        report = self.run_validate(seen_task_ids=[TASK_ID])
        self.assertIn("duplicate_task", codes(report))
        self.manifest["items"].append(
            copy.deepcopy(item_of(self.manifest, "en", "play_feature", 1)))
        self.assertIn("duplicate_slot", codes(self.run_validate()))

    def test_sha256_mismatch_and_invalid_png(self):
        item = item_of(self.manifest, "en", "apple_header", 1)
        write_png(self.results / item["path"], 3840, 1646, "different-header")
        self.assertIn("sha256_mismatch", codes(self.run_validate()))
        (self.results / item["path"]).write_bytes(b"not a png at all")
        self.refresh_sha(item)
        self.assertIn("invalid_png", codes(self.run_validate()))

    def test_unlisted_leftover_and_path_escape(self):
        shutil.copyfile(self.results / "ar/play_phone/01.png",
                        self.results / "ar/play_phone/stale.png")
        self.assertIn("unlisted_file", codes(self.run_validate()))
        (self.results / "ar/play_phone/stale.png").unlink()
        item = item_of(self.manifest, "ar", "play_phone", 1)
        item["path"] = "../outside.png"
        self.assertIn("path_escapes_results", codes(self.run_validate()))

    # ------------------------------------------------------------------- CLI
    def test_cli_exit_codes(self):
        manifest_path = self.work / "manifest.json"
        manifest_path.write_text(json.dumps(self.manifest), encoding="utf-8")
        base = [sys.executable, str(STORE_ART / "validate.py"),
                str(self.results), str(manifest_path)]
        pinned = ["--task-id", TASK_ID, "--expect-source-sha", SOURCE_SHA,
                  "--expect-generator-sha", GENERATOR_SHA]
        ok = subprocess.run(base + pinned, capture_output=True, text=True)
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertIn("ينتظر مراجعة بصرية", ok.stdout)
        stale = subprocess.run(base + pinned[:-1] + ["0" * 40],
                               capture_output=True, text=True)
        self.assertEqual(stale.returncode, 1)
        self.assertIn("stale_generator_sha", stale.stdout)
        unpinned = subprocess.run(base, capture_output=True, text=True)
        self.assertEqual(unpinned.returncode, 2)  # pinning flags are required


class StdlibDecoderTests(unittest.TestCase):
    def test_unfilter_all_filter_types(self):
        width, bpp = 3, 3
        rows = [bytes([10, 20, 30, 40, 50, 60, 70, 80, 90]),
                bytes([15, 25, 35, 45, 55, 65, 75, 85, 95]),
                bytes([200, 0, 128, 255, 64, 32, 1, 2, 3]),
                bytes([90, 80, 70, 60, 50, 40, 30, 20, 10]),
                bytes([5, 250, 5, 250, 5, 250, 5, 250, 5])]

        def paeth(a, b, c):
            p, pa, pb, pc = a + b - c, abs(a + b - c - a), abs(a + b - c - b), abs(a + b - c - c)
            return a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)

        encoded = bytearray()
        prev = bytes(width * bpp)
        for ftype, row in enumerate(rows):  # one row per filter type 0..4
            encoded.append(ftype)
            for i, value in enumerate(row):
                left = row[i - bpp] if i >= bpp else 0
                up, up_left = prev[i], (prev[i - bpp] if i >= bpp else 0)
                pred = {0: 0, 1: left, 2: up, 3: (left + up) >> 1,
                        4: paeth(left, up, up_left)}[ftype]
                encoded.append((value - pred) & 0xFF)
            prev = row
        self.assertEqual(validate._unfilter(bytes(encoded), width, len(rows), bpp),
                         rows)

    def test_parse_png_rejects_bad_crc(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "x.png"
            write_png(path, 64, 64, "crc")
            raw = bytearray(path.read_bytes())
            raw[-20] ^= 0xFF  # inside IDAT data
            with self.assertRaises(validate.PngError):
                validate.parse_png(bytes(raw))


if __name__ == "__main__":
    unittest.main()
