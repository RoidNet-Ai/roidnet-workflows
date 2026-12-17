"""Central store-art contract: what a complete result set is, for every app.

This module is the single definition of the pilot contract. App repos declare
their own package, version, scenes and copy; they do not redefine sizes or
counts. The validator (validate.py) checks a result folder plus its source
manifest against this contract and nothing else.

Per locale (ar and en alike):

  core (21 per locale, 42 total)
    play_phone    8 x 1080x1920   Google Play phone screenshots
    play_feature  1 x 1024x500    Google Play feature graphic
    apple_phone  10 x 1320x2868   App Store phone screenshots (6.9")
    apple_header  1 x 3840x1646   App Store header art
    apple_search  1 x 3840x2560   App Store search-result art
  extra (20 per locale, 40 total)
    apple_phone_1179 10 x 1179x2556  App Store phone screenshots (6.1")
    apple_ipad       10 x 2048x2732  App Store iPad screenshots (12.9")

82 files in total. Sizes are exact: a file of any other size does not fill
the slot, however close. Note that store-sheet's renderer currently writes
iPad art at 2064x2752 (13"); that output does not satisfy apple_ipad here.
Changing either the renderer or this contract is an owner decision, made
explicitly, not by quietly accepting both sizes.

Scene identity: phone and iPad kinds share scene indexes 1..10, so index 3
is the same scene composed for Play (indexes 1..8), Apple phones and iPad.
play_feature, apple_header and apple_search are singletons with index 1.
"""
from __future__ import annotations

import re

CONTRACT_VERSION = 1
LOCALES = ("ar", "en")

# kind -> (tier, store, capture platform, count, width, height)
# The capture platform is the platform of the underlying app screenshot the
# art was composed from. An Android capture resized into an Apple frame is
# still an Android capture and does not fill an Apple slot.
KINDS = {
    "play_phone":       ("core",  "play",  "android", 8,  1080, 1920),
    "play_feature":     ("core",  "play",  "android", 1,  1024, 500),
    "apple_phone":      ("core",  "apple", "ios",     10, 1320, 2868),
    "apple_header":     ("core",  "apple", "ios",     1,  3840, 1646),
    "apple_search":     ("core",  "apple", "ios",     1,  3840, 2560),
    "apple_phone_1179": ("extra", "apple", "ios",     10, 1179, 2556),
    "apple_ipad":       ("extra", "apple", "ios",     10, 2048, 2732),
}

# Kinds whose art is one scene of the app; the rest are composed singletons.
SCENE_KINDS = ("play_phone", "apple_phone", "apple_phone_1179", "apple_ipad")
SINGLETON_KINDS = ("play_feature", "apple_header", "apple_search")

CAPTURE_PLATFORMS = ("android", "ios")
VISUAL_STATES = ("pending", "approved", "rejected")

GIT_SHA = re.compile(r"[0-9a-f]{40}\Z")
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
PACKAGE = re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+\Z")


def slots():
    """Every slot of a complete set, as dicts, in a stable order."""
    out = []
    for locale in LOCALES:
        for kind, (tier, store, platform, count, width, height) in KINDS.items():
            for index in range(1, count + 1):
                out.append({
                    "locale": locale, "kind": kind, "index": index,
                    "tier": tier, "store": store,
                    "capture_platform": platform,
                    "width": width, "height": height,
                })
    return out


def slot_key(locale, kind, index):
    return (locale, kind, index)


def totals():
    core = sum(c for tier, _s, _p, c, _w, _h in KINDS.values() if tier == "core")
    extra = sum(c for tier, _s, _p, c, _w, _h in KINDS.values() if tier == "extra")
    per_locale = core + extra
    return {
        "core_per_locale": core,
        "extra_per_locale": extra,
        "per_locale": per_locale,
        "core": core * len(LOCALES),
        "extra": extra * len(LOCALES),
        "total": per_locale * len(LOCALES),
    }


# The manifest (source record) a result set must carry. The validator trusts
# this record for what each file claims to be -- never the file name -- and
# then verifies every claim it can against the bytes on disk.
MANIFEST_SCHEMA = {
    "contract_version": "int, must equal CONTRACT_VERSION",
    "task_id": "str, the task this result answers; one result per task",
    "app": {"package": "str, e.g. com.roidnet.islamicquiz",
            "version": "str, e.g. 1.0.0+4"},
    "source_sha": "40-hex git SHA of the app source the captures came from",
    "generator_sha": "40-hex git SHA of the generator (roidnet-workflows) "
                     "checkout that produced the art",
    "items": [{
        "locale": "ar | en",
        "kind": "one of KINDS",
        "index": "int, 1..count for the kind (scene index for scene kinds)",
        "path": "path of the PNG relative to the results folder",
        "sha256": "64-hex SHA-256 of the file bytes",
        "capture": {
            "platform": "android | ios, platform of the underlying capture",
            "environment": "str, where it was captured, e.g. "
                           "'android-emulator api35' or 'ios-simulator iphone16'",
            "captured_at": "ISO-8601 timestamp of the capture",
            "sha256": "64-hex SHA-256 of the underlying capture file; "
                      "required for scene kinds, optional for singletons",
        },
        "visual_review": "pending | approved | rejected (default pending)",
    }],
}
