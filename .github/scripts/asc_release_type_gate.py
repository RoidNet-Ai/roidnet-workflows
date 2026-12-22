#!/usr/bin/env python3
"""Refuse to submit an Apple version whose releaseType is not AFTER_APPROVAL.

Muhammad's rule (2026-12-21, all apps): never MANUAL. A version approved and
set to MANUAL waits for a developer release that nobody performs, and nothing
announces that it is stuck. So the submit path reads the value back from App
Store Connect and fails before submitting.

    python3 asc_release_type_gate.py <bundle-id> <version-string>
    python3 asc_release_type_gate.py <bundle-id> '*'      # every unshipped version

Reads from ASC, never from the repo: a value in the repo proves nothing about
what Apple holds. Exits 1 - failing the step - when a version is MANUAL, when
the release type cannot be read, or when the version is not found. There is no
flag to skip it.

'*' checks every version that has not shipped yet. A MANUAL value on a shipped
version is history, not a stuck version, and does not block.
"""
import os
import sys
import time

import jwt
import requests

API = "https://api.appstoreconnect.apple.com"

# States in which a version can still be submitted, reviewed or released, so its
# releaseType still decides whether it will ever ship on its own.
LIVE_STATES = {
    "PREPARE_FOR_SUBMISSION", "WAITING_FOR_REVIEW", "IN_REVIEW", "PENDING_CONTRACT",
    "WAITING_FOR_EXPORT_COMPLIANCE", "PENDING_DEVELOPER_RELEASE",
    "PROCESSING_FOR_APP_STORE", "PENDING_APPLE_RELEASE", "REJECTED",
    "METADATA_REJECTED", "DEVELOPER_REJECTED",
}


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
        print("usage: asc_release_type_gate.py <bundle-id> <version-string|*>")
        return 2
    bundle, version = sys.argv[1], sys.argv[2]

    code, d = get("/v1/apps", limit=10, **{"filter[bundleId]": bundle})
    apps = d.get("data") or []
    if code != 200 or not apps:
        print("::error::Cannot read app %s from App Store Connect (HTTP %s). Refusing to submit a version whose release type cannot be verified." % (bundle, code))
        return 1
    app = apps[0]
    name = app["attributes"].get("name", bundle)

    params = {"limit": 50,
              "fields[appStoreVersions]": "versionString,appStoreState,releaseType,platform"}
    if version != "*":
        params["filter[versionString]"] = version
    code, d = get("/v1/apps/%s/appStoreVersions" % app["id"], **params)
    versions = d.get("data") or []
    if code != 200:
        print("::error::Cannot read versions of %s (%s) from App Store Connect (HTTP %s). Refusing to submit a version whose release type cannot be verified." % (name, bundle, code))
        return 1
    if version != "*" and not versions:
        print("::error::No App Store version %s on %s (%s). Refusing to submit a version whose release type cannot be verified." % (version, name, bundle))
        return 1

    bad, seen = [], 0
    for v in versions:
        at = v["attributes"]
        state = at.get("appStoreState")
        rel = at.get("releaseType")
        if version == "*" and state not in LIVE_STATES:
            continue
        seen += 1
        print("Release type check: %s (%s) version %s, state %s, releaseType %s"
              % (name, bundle, at.get("versionString"), state, rel))
        if rel != "AFTER_APPROVAL":
            bad.append((at.get("versionString"), state, rel))

    if seen == 0:
        print("No unshipped version on %s (%s): nothing to gate." % (name, bundle))
        return 0
    if bad:
        for vs, state, rel in bad:
            print("::error::%s (%s) version %s is %s in state %s. Rule (Muhammad, 2026-12-21): never MANUAL - every submission uses automatic release after approval. Set releaseType to AFTER_APPROVAL and run again; a version submitted like this waits for a release nobody performs." % (name, bundle, vs, rel, state))
        return 1
    print("Release type is AFTER_APPROVAL on every version checked: submission may proceed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
