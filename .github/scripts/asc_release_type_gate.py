#!/usr/bin/env python3
"""Refuse to submit an Apple version whose releaseType is not AFTER_APPROVAL.

Muhammad's rule (2026-12-21, all apps): never MANUAL. A version approved and
set to MANUAL waits for a developer release that nobody performs, and nothing
announces that it is stuck. So the submit path reads the value back from App
Store Connect and fails before submitting.

    python3 asc_release_type_gate.py <bundle-id> <version-string>

Reads from ASC, never from the repo: a value in the repo proves nothing about
what Apple holds. Exits 1 - failing the step - when the version is MANUAL, when
the release type cannot be read, or when the version is not found. There is no
flag to skip it.
"""
import os
import sys
import time

import jwt
import requests

API = "https://api.appstoreconnect.apple.com"


def token():
    now = int(time.time())
    return jwt.encode(
        {"iss": os.environ["ASC_ISSUER_ID"], "iat": now, "exp": now + 900,
         "aud": "appstoreconnect-v1"},
        os.environ["ASC_KEY_P8"], algorithm="ES256",
        headers={"kid": os.environ["ASC_KEY_ID"], "typ": "JWT"})


def get(path, **params):
    r = requests.get(API + path, headers={"Authorization": "Bearer " + token()},
                     params=params, timeout=60)
    return r.status_code, (r.json() if r.content else {})


def main():
    if len(sys.argv) != 3:
        print("usage: asc_release_type_gate.py <bundle-id> <version-string>")
        return 2
    bundle, version = sys.argv[1], sys.argv[2]

    code, d = get("/v1/apps", limit=10, **{"filter[bundleId]": bundle})
    apps = d.get("data") or []
    if code != 200 or not apps:
        print("::error::Cannot read app %s from App Store Connect (HTTP %s). Refusing to submit a version whose release type cannot be verified." % (bundle, code))
        return 1
    app = apps[0]

    code, d = get("/v1/apps/%s/appStoreVersions" % app["id"], limit=50,
                  **{"filter[versionString]": version,
                     "fields[appStoreVersions]": "versionString,appStoreState,releaseType,platform"})
    versions = d.get("data") or []
    if code != 200 or not versions:
        print("::error::No App Store version %s on %s (HTTP %s). Refusing to submit a version whose release type cannot be verified." % (version, bundle, code))
        return 1

    v = versions[0]
    at = v["attributes"]
    release_type = at.get("releaseType")
    state = at.get("appStoreState")
    print("Release type check: %s %s, version %s, state %s, releaseType %s"
          % (app["attributes"].get("name", bundle), bundle, at.get("versionString"), state, release_type))

    if release_type != "AFTER_APPROVAL":
        print("::error::%s %s is %s. Rule (Muhammad, 2026-12-21): never MANUAL - every submission uses automatic release after approval. Set releaseType to AFTER_APPROVAL and run again; a version submitted like this would wait for a release nobody performs." % (bundle, at.get("versionString"), release_type))
        return 1
    print("Release type is AFTER_APPROVAL: submission may proceed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
