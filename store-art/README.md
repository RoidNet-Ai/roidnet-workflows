# store-art

The central contract and local validator for store screenshot/art result
sets. App repos own their package, version, scenes and copy; the sizes,
counts and checks live here, once, so every app is judged by the same rule.

- `contract.py` — the explicit pilot contract (below) and the manifest schema.
- `validate.py` — local validator: result folder + source manifest in,
  technical/visual report out. No network, no store, no publishing.
- `tests/test_store_art.py` — local tests on a synthetic full-size set.
- `examples/islamicquiz-manifest.example.json` — manifest template (82 items,
  placeholder hashes; the validator rejects it as-is).

## The contract (per locale, ar and en)

| kind | count | size | tier | capture source |
|---|---|---|---|---|
| `play_phone` | 8 | 1080x1920 | core | Android |
| `play_feature` | 1 | 1024x500 | core | Android |
| `apple_phone` | 10 | 1320x2868 | core | iOS |
| `apple_header` | 1 | 3840x1646 | core | iOS |
| `apple_search` | 1 | 3840x2560 | core | iOS |
| `apple_phone_1179` | 10 | 1179x2556 | extra | iOS |
| `apple_ipad` | 10 | 2048x2732 | extra | iOS |

21 core + 20 extra per locale = **42 core + 40 extra = 82 files**. Sizes are
exact. Scene kinds (`play_phone`, `apple_phone`, `apple_phone_1179`,
`apple_ipad`) share scene indexes 1..10, so index 3 is one scene composed
for each store/size; Play uses indexes 1..8. Feature/header/search are
singletons (index 1).

Known mismatch, deliberately not papered over: `store-sheet`'s renderer
currently writes iPad art at 2064x2752 (13"), which **fails** `apple_ipad`
(2048x2732, 12.9") here, and `control-plane/pipeline.py`'s asset list covers
only the 42 core files. Aligning the renderer/pipeline with this contract —
or changing the contract — is an explicit owner decision before a pilot run;
the validator accepts neither size silently.

## The source manifest

Every result set carries a JSON manifest (schema: `contract.MANIFEST_SCHEMA`):
task id, app package/version, the pinned app **source SHA** and **generator
SHA** for the task, and one item per slot with its relative path, file
SHA-256, capture source (platform, environment, capture time, and for scene
kinds the underlying capture's SHA-256) and visual-review state. The
validator trusts the manifest for what a file claims to be — never the file
name — and then verifies every claim against the bytes.

## Validating locally

```sh
cd store-art
python3 validate.py RESULTS_DIR MANIFEST.json \
    --task-id TASK_ID \
    --expect-source-sha APP_SOURCE_SHA \
    --expect-generator-sha GENERATOR_SHA \
    --seen-task-id EARLIER_TASK_ID \
    --report report.json
```

The expected task id and SHAs come from the **task record**, not from the
manifest: a manifest naming a different (stale) source or generator SHA is
rejected, as is a second result for a task that already has one
(`--seen-task-id`, repeatable). `--allow-unpinned` exists for ad-hoc local
checks and marks the report `sha_pinning: unverified`; it never accepts a
task result.

Checks: PNG signature/chunks/CRCs and decodability, exact contract size,
file SHA-256 vs manifest, exact duplicates, near-duplicate screen content
(16x16 average hash within a locale+kind scene set, and across ar/en for the
same scene), blank/flat frames, completeness of every scene and locale,
unlisted leftover PNGs, paths escaping the results folder, and capture
provenance consistency — an Android capture cannot fill an Apple slot, and
one capture hash cannot be claimed by two platforms, locales or scenes (the
same capture composed at Apple phone / 1179 / iPad sizes for one scene is
the one allowed reuse).

The report separates the two judgments: `technical: pass|fail`,
`visual_review: pending|approved|rejected`, and `overall` =
`rejected` / `technical_pass_pending_visual` / `approved` (Arabic label in
`overall_ar`), with per-item facts and a `problems` list of
`{code, detail, locale, kind, index, path}`. Exit codes: 0 technical pass,
1 rejected, 2 usage/unreadable input; `--require-visual-approved` also
exits 1 while visual review is pending. Pixel decoding uses Pillow when
available (store-sheet already needs it) and falls back to a stdlib PNG
decoder (`--decoder stdlib`), which is correct but slow on large filtered
PNGs.

What this does **not** prove: that a capture truly came from the claimed
device (provenance is attested in the manifest and checked for consistency;
trustworthy provenance must come from the runner that captured it), and
anything visual — text truncation, RTL correctness, app identity, numbers
matching content, or quality against competitors. Those stay with the
separate visual review, which is why technical pass alone never reads as
approved.

## How islamicquiz consumes this (no browser commands)

1. The app repo declares its own config (package `com.roidnet.islamicquiz`,
   version, scenes, copy, generator entry point). Nothing app-specific is
   added here, and no command or repository name is ever taken from the
   browser/dashboard: the dashboard sends only a task id / app id, and a
   trusted local runner resolves the allowlisted app, checks out the pinned
   app source SHA and generator SHA from the task record, captures on
   Android/iOS environments, generates into an isolated output folder, and
   writes the manifest.
2. The runner validates with the task record's pinned values (command
   above). Only a technical pass is handed to visual review; a failed or
   stale result never replaces the last good set.
3. The result record keeps task id, source SHA, generator SHA, per-item
   locale/kind/scene/size/SHA-256/capture source and the report, so the
   review board shows exactly what was received, captured, rejected and why.

`prepare.py` (in the private factory, not in this repo) still pins
roidnet-workflows at `ed7d617d0bb28f6e6f2041d20aba64b1a8415378` per the
handoff note. That pin is **not** changed or bypassed by this addition:
use an independent checkout at the pinned SHA where prepare.py asks for it,
and record in each task's manifest the generator SHA that actually produced
the art. If the two differ, that is visible in the record instead of hidden.

## Tests

```sh
cd store-art
python3 -m unittest discover -s tests -v
```

Generates a synthetic complete 82-file set at real contract sizes in a temp
folder (stdlib only) and covers: valid set (pending and approved visual),
stdlib decoder path, missing scene, wrong size (including 2064x2752 iPad),
exact duplicate, near-duplicate content, blank frame, stale source/generator
SHA, unpinned refusal, Android capture disguised as iOS, capture reuse
across platforms, duplicate task, duplicate slot, SHA-256 mismatch, invalid
PNG, unlisted leftover, path escape, and CLI exit codes.
