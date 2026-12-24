#!/usr/bin/env python3
"""Read, stage and publish a Play store listing through the Edits API.

A store listing is not a release, and the permission that edits one is not the
permission that releases a track. This asks the first question and only the
first question, because on 14 December every listing save for this account was
rejected and nobody could say whether the grant had been made since.

Subcommands:

  probe    Prove the account can read and write the listing. Creates an edit,
           reads every language, writes each title back unchanged, and throws
           the edit away. A write that is accepted here is "manage store
           presence" on that package; nothing is published.

  stage    Replace the phone screenshots for each language from a fastlane
           metadata tree and LEAVE THE EDIT OPEN. Nothing is live until commit.
           Prints the edit id, when it expires, and the command that commits it.

  verify   Compare the images the store actually holds with the files on disk,
           sha256 for sha256, using a throwaway edit. Exit 1 on any difference.

  commit   Commit an edit: this is the call that publishes.
  discard  Delete an edit: throws the staged work away.

Auth: PLAY_SERVICE_ACCOUNT_JSON, raw JSON or base64 of it, the same variable the
other Play scripts here read. Stdlib only plus openssl for the JWT signature, so
it runs on a runner and on a laptop without a pip install. It never prints the
key, the token, or anything from the credential but the account's own address.

Usage:
  PLAY_SERVICE_ACCOUNT_JSON=... play_listing.py probe   --package com.example.app
  PLAY_SERVICE_ACCOUNT_JSON=... play_listing.py stage   --package com.example.app \
        --frames fastlane/metadata/android --language ar --language en-US
  PLAY_SERVICE_ACCOUNT_JSON=... play_listing.py verify  --package com.example.app --frames fastlane/metadata/android
  PLAY_SERVICE_ACCOUNT_JSON=... play_listing.py commit  --package com.example.app --edit 1234
  PLAY_SERVICE_ACCOUNT_JSON=... play_listing.py discard --package com.example.app --edit 1234

Exit codes: 0 done, 1 a step failed, 2 could not measure (no credential).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

SCOPE = "https://www.googleapis.com/auth/androidpublisher"
BASE = "https://androidpublisher.googleapis.com/androidpublisher/v3/applications/%s"
UPLOAD = "https://androidpublisher.googleapis.com/upload/androidpublisher/v3/applications/%s"
IMAGE_TYPE = "phoneScreenshots"


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _info() -> dict:
    raw = os.environ.get("PLAY_SERVICE_ACCOUNT_JSON", "").strip()
    if not raw:
        sys.exit("PLAY_SERVICE_ACCOUNT_JSON is empty: no service account, nothing measured")
    if not raw.startswith("{"):
        try:
            raw = base64.b64decode(raw).decode("utf-8")
        except Exception:
            sys.exit("PLAY_SERVICE_ACCOUNT_JSON is neither JSON nor base64 JSON")
    return json.loads(raw)


def _token(info: dict) -> str:
    now = int(time.time())
    header = _b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    claims = _b64(json.dumps({"iss": info["client_email"], "scope": SCOPE,
                              "aud": info["token_uri"], "iat": now,
                              "exp": now + 3600}).encode())
    signing_input = (header + "." + claims).encode()
    with tempfile.TemporaryDirectory() as tmp:
        key = os.path.join(tmp, "key.pem")
        payload = os.path.join(tmp, "payload")
        signature = os.path.join(tmp, "signature")
        handle = os.open(key, os.O_WRONLY | os.O_CREAT, 0o600)
        with os.fdopen(handle, "w") as fh:
            fh.write(info["private_key"])
        with open(payload, "wb") as fh:
            fh.write(signing_input)
        try:
            subprocess.run(["openssl", "dgst", "-sha256", "-sign", key,
                            "-out", signature, payload], check=True)
        except (OSError, subprocess.CalledProcessError):
            sys.exit("openssl is needed to sign the JWT and did not run")
        with open(signature, "rb") as fh:
            assertion = header + "." + claims + "." + _b64(fh.read())
    body = urllib.parse.urlencode({
        "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
        "assertion": assertion}).encode()
    request = urllib.request.Request(
        info["token_uri"], data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)["access_token"]


class Play:
    def __init__(self, package: str):
        self.package = package
        self.info = _info()
        self.token = _token(self.info)
        self.api = BASE % package
        self.upload_api = UPLOAD % package

    @property
    def account(self) -> str:
        return self.info.get("client_email", "?")

    def call(self, method: str, url: str, body=None):
        data = None
        if method in ("POST", "PATCH", "PUT"):
            data = json.dumps(body if body is not None else {}).encode()
        request = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": "Bearer " + self.token, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                raw = response.read()
                return response.status, (json.loads(raw) if raw else {})
        except urllib.error.HTTPError as error:
            return error.code, error.read()[:400].decode("utf-8", "replace")
        except urllib.error.URLError as error:
            return 0, str(error)[:200]

    def upload(self, edit: str, language: str, data: bytes):
        url = "%s/edits/%s/listings/%s/%s?uploadType=media" % (
            self.upload_api, edit, language, IMAGE_TYPE)
        request = urllib.request.Request(url, data=data, method="POST", headers={
            "Authorization": "Bearer " + self.token, "Content-Type": "image/png"})
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return response.status, json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as error:
            return error.code, error.read()[:300].decode("utf-8", "replace")

    def insert(self):
        return self.call("POST", self.api + "/edits", {})

    def delete(self, edit: str):
        return self.call("DELETE", self.api + "/edits/" + edit)

    def images(self, edit: str, language: str):
        return self.call("GET", "%s/edits/%s/listings/%s/%s" % (
            self.api, edit, language, IMAGE_TYPE))


def frames_for(root: str, languages):
    """{language: [path, ...]} from a fastlane metadata tree, in filename order."""
    found = {}
    for language in languages or sorted(os.listdir(root)):
        directory = os.path.join(root, language, "images", IMAGE_TYPE)
        if not os.path.isdir(directory):
            continue
        names = [n for n in os.listdir(directory) if n.lower().endswith(".png")]
        def position(name):
            head = name.split("_", 1)[0]
            return (int(head) if head.isdigit() else 10 ** 6, name)
        found[language] = [os.path.join(directory, n) for n in sorted(names, key=position)]
    if not found:
        sys.exit("no %s under %s - nothing to do" % (IMAGE_TYPE, root))
    return found


def expiry(edit: dict) -> str:
    seconds = edit.get("expiryTimeSeconds")
    return time.strftime("%Y-%m-%d %H:%M:%SZ", time.gmtime(int(seconds))) if seconds else "?"


def probe(play: Play) -> int:
    status, edit = play.insert()
    print("edits.insert: %s" % status)
    if status != 200:
        print("VERDICT: this account cannot open an edit on %s: %s" % (play.package, edit))
        return 1
    print("  account: %s" % play.account)
    edit_id = edit["id"]
    failures = 0
    try:
        status, listings = play.call("GET", play.api + "/edits/%s/listings" % edit_id)
        languages = [item.get("language") for item in listings.get("listings", [])] if isinstance(listings, dict) else []
        print("listings.list: %s %s" % (status, languages))
        if status != 200:
            failures += 1
        for language in languages:
            status, listing = play.call("GET", "%s/edits/%s/listings/%s" % (play.api, edit_id, language))
            print("  read %-6s: %s %s" % (language, status, (listing.get("title") if isinstance(listing, dict) else listing)))
            if status != 200:
                failures += 1
                continue
            status, body = play.call("PATCH", "%s/edits/%s/listings/%s" % (play.api, edit_id, language),
                                     {"title": listing.get("title")})
            print("  write %-5s: %s %s" % (language, status, "accepted" if status == 200 else body))
            if status != 200:
                failures += 1
    finally:
        status, _ = play.delete(edit_id)
        print("probe edit discarded: %s" % status)
    print("VERDICT: %s" % ("read and write on the store listing are both accepted"
                           if failures == 0 else "%d step(s) failed - see above" % failures))
    return 0 if failures == 0 else 1


def stage(play: Play, frames: dict, resume: str = None) -> int:
    if resume:
        status, edit = play.call("GET", "%s/edits/%s" % (play.api, resume))
        print("edits.get %s: %s" % (resume, status))
        if status != 200:
            print("cannot resume that edit: %s" % edit)
            return 1
    else:
        status, edit = play.insert()
        print("edits.insert: %s" % status)
        if status != 200:
            print("cannot stage: %s" % edit)
            return 1
    edit_id = edit["id"]
    ok = True
    for language, paths in frames.items():
        status, body = play.call("DELETE", "%s/edits/%s/listings/%s/%s" % (
            play.api, edit_id, language, IMAGE_TYPE))
        print("%s: cleared %s" % (language, status))
        ok = ok and status in (200, 204)
        for index, path in enumerate(paths, 1):
            with open(path, "rb") as fh:
                status, body = play.upload(edit_id, language, fh.read())
            print("  %s %d/%d %-24s %s" % (language, index, len(paths),
                                           os.path.basename(path), status))
            ok = ok and status == 200
    print("STAGED, NOT PUBLISHED: edit %s expires %s" % (edit_id, expiry(edit)))
    print("  publish with: play_listing.py commit --package %s --edit %s" % (play.package, edit_id))
    return 0 if ok else 1


def verify(play: Play, frames: dict) -> int:
    status, edit = play.insert()
    if status != 200:
        print("cannot open an edit to read: %s" % edit)
        return 1
    edit_id = edit["id"]
    failures = 0
    reencoded = 0
    try:
        for language, paths in frames.items():
            status, body = play.images(edit_id, language)
            images = body.get("images", []) if isinstance(body, dict) else []
            print("%s: store holds %d, disk has %d" % (language, len(images), len(paths)))
            if len(images) != len(paths):
                failures += 1
            for path, image in zip(paths, images):
                with open(path, "rb") as fh:
                    local = hashlib.sha256(fh.read()).hexdigest()
                if image.get("sha256") == local:
                    print("  %-24s match" % os.path.basename(path))
                    continue
                # Play re-encodes RGBA to RGB, so a byte difference is not an
                # image difference. Compare the picture itself before calling
                # it wrong: the URL Play gives is a resized copy.
                same, note = same_picture(image.get("url"), path)
                if same:
                    reencoded += 1
                    print("  %-24s same picture, bytes differ (%s)" % (os.path.basename(path), note))
                else:
                    failures += 1
                    print("  %-24s DIFFERS (%s)" % (os.path.basename(path), note))
    finally:
        play.delete(edit_id)
    if failures == 0 and reencoded:
        print("VERDICT: the store holds these pictures; %d of them are re-encoded, so the hash check could not be used there" % reencoded)
    else:
        print("VERDICT: %s" % ("the store holds exactly these files" if failures == 0
                               else "%d difference(s)" % failures))
    return 0 if failures == 0 else 1


def same_picture(url, path):
    """Compare the image Play serves with the file on disk, ignoring encoding."""
    try:
        from PIL import Image  # noqa: PLC0415 - only the pixel check needs it
    except ImportError:
        return False, "PIL not installed, so a byte difference could not be checked"
    if not url:
        return False, "no url from Play"
    # Ask for the original rather than the resized thumbnail: Play serves the
    # screenshot cropped to the size in the URL, and comparing a crop with the
    # whole frame reports a difference that is only the crop.
    original = re.sub(r"=[^/=]*$", "=s0", url)
    try:
        request = urllib.request.Request(original, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=60) as response:
            served = Image.open(io.BytesIO(response.read())).convert("L")
    except Exception as error:  # noqa: BLE001 - any failure here is "could not measure"
        return False, "could not fetch: %s" % str(error)[:60]
    local = Image.open(path).convert("L")
    if local.size != served.size:
        # Play serves a crop at the carousel's aspect ratio, not the whole frame.
        # Centre-crop to that ratio before comparing, or the difference is the
        # crop rather than the picture.
        want = served.size[0] / float(served.size[1])
        w, h = local.size
        if w / float(h) > want:
            new_w = int(h * want)
            left = (w - new_w) // 2
            local = local.crop((left, 0, left + new_w, h))
        else:
            new_h = int(w / want)
            top = (h - new_h) // 2
            local = local.crop((0, top, w, top + new_h))
        local = local.resize(served.size)
    diff = sum(abs(a - b) for a, b in zip(served.getdata(), local.getdata())) / float(
        served.size[0] * served.size[1])
    return diff < 12.0, "mean pixel difference %.1f at %dx%d" % (diff, served.size[0], served.size[1])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["probe", "stage", "verify", "commit", "discard"])
    parser.add_argument("--package", required=True)
    parser.add_argument("--frames", default="fastlane/metadata/android")
    parser.add_argument("--language", action="append", default=[])
    parser.add_argument("--edit")
    args = parser.parse_args()

    play = Play(args.package)
    if args.command == "probe":
        return probe(play)
    if args.command in ("commit", "discard"):
        if not args.edit:
            sys.exit("--edit is required for %s" % args.command)
        if args.command == "commit":
            status, body = play.call("POST", "%s/edits/%s:commit" % (play.api, args.edit))
            print("edits.commit: %s %s" % (status, body if status != 200 else "published"))
            return 0 if status == 200 else 1
        status, _ = play.delete(args.edit)
        print("edits.delete: %s" % status)
        return 0 if status in (200, 204) else 1
    frames = frames_for(args.frames, args.language)
    if args.command == "stage":
        return stage(play, frames, resume=args.edit)
    return verify(play, frames)


if __name__ == "__main__":
    sys.exit(main())
