#!/usr/bin/env python3
"""Flag any workflow that can submit, release or promote a store listing.

Rule (Muhammad, standing since 27 November 2026): nothing is published or
submitted for review without his word. Uploads go to Play internal track and
TestFlight, listings stay drafts, and a person decides when a release is sent.

Why this exists. On 25 December a dispatch of migrainediary_publish.yml moved
an app to WAITING_FOR_REVIEW on App Store Connect, and that version was set to
release automatically on approval, so nobody had to touch anything again for it
to go live. The mechanism was not a rogue script: publish and submit were the
same workflow with a dropdown between them, so the last step of "get this app
to the store" was a submission. Removing those modes fixes today's files. A
static scan is what stops the next workflow, written next month by an agent
finishing its own task, from putting the capability back.

    python3 no_store_submit.py [PATH]           # defaults to .
    python3 no_store_submit.py --mode=audit|block
    python3 no_store_submit.py --selftest

It reads .github/workflows/*.yml and *.yaml, and it looks for the acts, not the
words: a submission written to App Store Connect, a Play commit that sends
changes for review, a promotion to the production track, a production release
set to completed, and a dispatch choice whose value is one of those acts. A
comment line is not scanned - a comment cannot submit anything, and quoting the
forbidden string while explaining why it is forbidden must stay possible.

Two more checks, because they are how this comes back:

* A workflow whose NAME promises a store action ("publish", "submit", "release",
  "promote", "send for review") while its body makes no store call at all. A name
  is a job description: migrainediary_publish.yml was named for what it did, and
  a lane reading it would reasonably think publishing was its job and add the
  step the file no longer had. A name that promises an act the file does not
  perform is itself the trap.
* A workflow that uploads a bundle and commits a track in the same file. Those
  two steps in one file are what made publishing and submitting one action with
  a dropdown between them; a lane that already has the upload does not have to
  decide anything to add the commit.

A line that genuinely needs one of these carries `# no-store-submit-allow:
<reason>` on it or on the line above, which makes the exception visible in the
diff that adds it.

--mode=audit prints the findings and exits 0; --mode=block exits 1. The fleet
flips to block once it is clean, the same way clock_seam did.
"""
import os
import re
import sys

PATTERNS = [
    ("APPLE_SUBMIT", re.compile(r"submitted['\"]?\s*[:=]\s*True")),
    ("PLAY_SEND_REVIEW", re.compile(r"changesNotSentForReview\s*[=:]\s*['\"]?false|changesNotSentForReview%3Dfalse")),
    ("PLAY_PROMOTE", re.compile(r"track_promote_to\s+production")),
    ("PLAY_PROD_COMPLETED", re.compile(r"""["']track["']\s*:\s*["']production["'][^\n]*["']status["']\s*:\s*["']completed["']|["']status["']\s*:\s*["']completed["'][^\n]*["']track["']\s*:\s*["']production["']""")),
    ("MODE_VALUE", re.compile(r"options:\s*\[[^\]]*\b(submit|resubmit|release|promote|send|apple-submit|play-send|asc-submit|production)\b[^\]]*\]")),
]
ALLOW = re.compile(r"no-store-submit-allow\s*:", re.IGNORECASE)
WORKFLOW_DIRS = (os.path.join(".github", "workflows"),)

# What counts as a store call, for the "name promises, body does not" check.
STORE_CALL = re.compile(
    r"appstoreconnect|androidpublisher|reviewSubmissions|appStoreVersions|tracks/|"
    r"fastlane\s+supply|asc_[a-z_]+\.py|play_[a-z_]+\.py|store_[a-z_]+\.py|"
    r"altool|xcrun\s+altool|ios/asc|tools/store", re.I)
NAME_PROMISE = re.compile(r"\b(publish|submit|release|promote|send for review)\b", re.I)
NAME_STORE = re.compile(r"app store|asc|play|store|production|testflight|app review", re.I)
UPLOAD = re.compile(r"uploadType=media|edits/\$?\{?eid\}?/bundles|appbundle|bundletool|\.aab", re.I)
COMMIT = re.compile(r":commit")


def workflow_files(root):
    for rel in WORKFLOW_DIRS:
        d = os.path.join(root, rel)
        if not os.path.isdir(d):
            continue
        for name in sorted(os.listdir(d)):
            if name.endswith((".yml", ".yaml")):
                yield os.path.join(d, name)


def scan_text(text):
    """Return [(line_no, code, line)] for one workflow body."""
    hits = []
    lines = text.splitlines()
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if ALLOW.search(line) or (i and ALLOW.search(lines[i - 1])):
            continue
        for code, pat in PATTERNS:
            if pat.search(line):
                hits.append((i + 1, code, stripped[:160]))
                break
    return hits


def scan(root):
    out = []
    for path in workflow_files(root):
        rel = os.path.relpath(path, root)
        try:
            text = open(path, encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        for line_no, code, line in scan_text(text):
            out.append((rel, line_no, code, line))
        body = "\n".join(l for l in text.splitlines() if not l.strip().startswith("#"))
        name = ""
        for l in body.splitlines():
            if l.startswith("name:"):
                name = l[5:].strip()
                break
        if "DISABLED" in name:
            continue
        if NAME_PROMISE.search(name) and NAME_STORE.search(name) and not STORE_CALL.search(body):
            out.append((rel, 1, "NAME_PROMISES_NO_ACTION",
                        "name says %r but the file makes no store call" % name[:80]))
        if UPLOAD.search(body) and COMMIT.search(body):
            ln = next((i + 1 for i, l in enumerate(text.splitlines()) if ":commit" in l), 1)
            out.append((rel, ln, "UPLOAD_AND_COMMIT",
                        "uploads a bundle and commits a track in the same file"))
    return out


CASES = [
    ("clean.yml", "name: x\non:\n  workflow_dispatch:\n    inputs:\n      mode:\n        options: [inspect, audit]\njobs:\n  a:\n    steps:\n      - run: python3 tool.py inspect\n", False),
    ("apple.yml", 'name: x\njobs:\n  a:\n    steps:\n      - run: |\n          call("PATCH", "/v1/reviewSubmissions/" + sid, {"data": {"attributes": {"submitted": True}}})\n', True),
    ("play.yml", "name: x\njobs:\n  a:\n    steps:\n      - run: python3 tool.py send --commit changesNotSentForReview=false\n", True),
    ("promote.yml", "name: x\njobs:\n  a:\n    steps:\n      - run: fastlane supply --track_promote_to production --release_status completed\n", True),
    ("prod_completed.yml", 'name: x\njobs:\n  a:\n    steps:\n      - run: echo \'{"track": "production", "releases": [{"status": "completed"}]}\'\n', True),
    ("mode.yml", "name: x\non:\n  workflow_dispatch:\n    inputs:\n      mode:\n        options: [inspect, submit]\njobs:\n  a:\n    steps:\n      - run: echo hi\n", True),
    ("allowed.yml", 'name: x\njobs:\n  a:\n    steps:\n      # no-store-submit-allow: reads the submitted date, writes nothing\n      - run: echo \'{"submitted": True}\'\n', False),
    ("comment.yml", "name: x\n# a comment may say changesNotSentForReview=false and submit freely\njobs:\n  a:\n    steps:\n      - run: echo hi\n", False),
    ("name_promise.yml", "name: Play publish (production)\non:\n  workflow_dispatch:\njobs:\n  a:\n    steps:\n      - run: echo hi\n", True),
    ("name_promise_real.yml", "name: Play publish (production)\njobs:\n  a:\n    steps:\n      - run: python3 tools/store/play_publish.py inspect\n", False),
    ("release_apk.yml", "name: Release APK\njobs:\n  a:\n    steps:\n      - run: gh release upload v1 app.apk\n", False),
    ("upload_commit.yml", "name: Play upload\njobs:\n  a:\n    steps:\n      - run: curl -X POST '$UB/edits/$eid/bundles?uploadType=media'\n      - run: curl -X POST '$B/edits/$eid:commit'\n", True),
    ("draft.yml", 'name: x\non:\n  workflow_dispatch:\n    inputs:\n      mode:\n        options: [audit, prepare_production_draft]\njobs:\n  a:\n    steps:\n      - run: echo \'{"track": "production", "releases": [{"status": "draft"}]}\'\n', False),
]


def selftest():
    import tempfile
    bad = 0
    for name, body, want in CASES:
        d = tempfile.mkdtemp()
        wf = os.path.join(d, ".github", "workflows")
        os.makedirs(wf)
        open(os.path.join(wf, name), "w").write(body)
        got = bool(scan(d))
        if got != want:
            print("::error::selftest: %s expected %s, got %s" % (name, want, got))
            bad += 1
    print("no-store-submit selftest: %d case(s), %d wrong" % (len(CASES), bad))
    return 1 if bad else 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    mode = "block"
    for a in argv[1:]:
        if a.startswith("--mode="):
            mode = a.split("=", 1)[1]
    root = next((a for a in argv[1:] if not a.startswith("-")), ".")
    hits = scan(root)
    # An upload and a track commit in one file is reported, never failed: that is
    # how every normal Play upload looks (build, upload, commit a draft), and a
    # rule that reds it would push people to split files for the wrong reason.
    # The acts that end in a listing going live are the ones that fail.
    # Two findings are advisory, never failing. An upload and a track commit in
    # one file is how every normal Play upload looks, and a rule that reds it
    # would push people to split files for the wrong reason. A name that promises
    # a store action is a reading of a name plus a reading of the calls, and it
    # was wrong once already: exam6_asc.yml calls tools/exam6_asc.py, whose name
    # the store-call pattern does not match, so the file looked empty of store
    # work while it was doing some. A heuristic reports; only the acts fail.
    advisory = [h for h in hits if h[2] in ("UPLOAD_AND_COMMIT", "NAME_PROMISES_NO_ACTION")]
    blocking = [h for h in hits if h[2] not in ("UPLOAD_AND_COMMIT", "NAME_PROMISES_NO_ACTION")]
    for rel, line_no, code, line in hits:
        level = "error" if (code not in ("UPLOAD_AND_COMMIT", "NAME_PROMISES_NO_ACTION") and mode == "block") else "warning"
        print("::%s file=%s,line=%d::%s - nothing is published or submitted for review without "
              "Muhammad's word (rule of 2026-11-27). A person submits in the store console. %s"
              % (level, rel, line_no, code, line))
    if hits:
        print("no-store-submit: %d line(s) can submit, release or promote; %d advisory finding(s) "
              "reported only" % (len(blocking), len(advisory)))
        return 1 if (blocking and mode == "block") else 0
    print("no-store-submit: no workflow can submit, release or promote a listing")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
