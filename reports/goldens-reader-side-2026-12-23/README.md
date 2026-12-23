# Reader-side measurement of committed test pictures, 23 Dec 2026

What produced it: a fleet-wide check across all 1,164 repos in RoidNet-Ai, run 23 Dec 2026 by the goldens agent, after the clock-seam census's 90 was withdrawn. The census asked whether a directory is compared; this asks who reads it.

Method. The org's repo list came from the API with the org token. Every repo's complete file list came from a blobless shallow clone (`git clone --filter=blob:none --depth 1` then `git ls-tree -r HEAD`), which costs one round trip per repo and no API calls. The 414 repos that keep PNG or JPG files under `test/` or `integration_test/` were then fetched as codeload tarballs and grepped locally. For every directory holding committed pictures, two questions: does any file outside `test/` name the directory, and does any file anywhere use `matchesGoldenFile`.

Result. 414 repos keep committed pictures under `test/`. 64 picture directories are compared by a real `matchesGoldenFile`. 15 have a code reader outside `test/` - the store compositors. **61 repos have a directory that a test writes, that nothing compares, and that no code outside `test/` reads: 747 PNGs.** They are all `test/goldens`, 8 to 30 files each, written by `test/screenshot_test.dart`, in repos that commit `store/frames` but contain no compositor at all - the frames were composed once outside the repo and the goldens were left behind.

The mechanism. 57 of the 61 tests carry a comment saying the directory is excluded from git - "Output lands in test/goldens/ (excluded from git)" - and the files are tracked. Nobody looked at what was committed because the code said it was not committed.

Caveat. A reader that builds the path without naming the directory (`os.path.join(ROOT, "test", "goldens")`) is missed by a string match. Each of the 61 was therefore also checked for the bare directory name in every code file outside `test/` (`.dart`, `.py`, `.sh`, `.yml`, `.rb`, `.kt`, `.swift`, `.js`) and none was found; 38 of the 61 mention it only in prose. So 61 is the answer for code that exists in the repo, and it cannot see a compositor that lives outside it.

Files. `real-orphans.json` lists the 61 repo names. `priv.json` holds the per-directory evidence: directory, file count, writer test, files that mention it, whether a comparison exists.
