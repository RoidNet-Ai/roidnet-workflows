#!/usr/bin/env python3
"""Upload a Play Data safety CSV to the Android Publisher API.

The endpoint is write-only: there is no GET, so the HTTP status is the only
evidence an upload happened. 204 means accepted. Anything else is a failure and
is printed with the response body, because a rejected form that reports success
is the worst outcome available here.

Usage:
  play_data_safety.py --package com.roidnet.asvabprep --csv apps/data-safety/asvabprep.csv
  play_data_safety.py --all --dashboard .        # every CSV in apps/data-safety

Auth: PLAY_SERVICE_ACCOUNT_JSON (raw JSON or base64 of it).
"""
import argparse
import base64
import json
import os
import sys

SCOPE = "https://www.googleapis.com/auth/androidpublisher"
URL = ("https://androidpublisher.googleapis.com/androidpublisher/v3/"
       "applications/%s/dataSafety")


def credentials():
    raw = os.environ.get("PLAY_SERVICE_ACCOUNT_JSON", "").strip()
    if not raw:
        sys.exit("PLAY_SERVICE_ACCOUNT_JSON is empty: no service account, nothing uploaded")
    if not raw.startswith("{"):
        try:
            raw = base64.b64decode(raw).decode("utf-8")
        except Exception:
            sys.exit("PLAY_SERVICE_ACCOUNT_JSON is neither JSON nor base64 JSON")
    info = json.loads(raw)
    try:
        from google.oauth2 import service_account
        import google.auth.transport.requests as tr
    except ImportError:
        sys.exit("google-auth is not installed (pip install google-auth requests)")
    creds = service_account.Credentials.from_service_account_info(info, scopes=[SCOPE])
    creds.refresh(tr.Request())
    return creds.token


def package_for(csv_path):
    """The CSV file name is the package suffix: <id>.csv -> com.roidnet.<id>."""
    name = os.path.basename(csv_path)[:-4]
    return "com.roidnet." + name


# An app that is not in Play Console yet has no Data safety form to fill, so the
# API answers 404 "Package not found". That is a state, not a failure: the app
# can be built and its bundle uploaded later. Treating it as an error made the
# release workflow of every new app fail before it could compile anything, and
# the build job depends on this one. Every other answer stays fatal.
SKIPPED = "skipped"


def upload(token, package, csv_text):
    import requests
    body = {"safetyLabels": csv_text}
    r = requests.post(URL % package, json=body, timeout=60, headers={
        "Authorization": "Bearer " + token,
        "Content-Type": "application/json",
    })
    if r.status_code == 204:
        print("OK    %s  204 accepted" % package)
        return True
    if r.status_code == 404 and "Package not found" in (r.text or ""):
        print("SKIP  %s  not in Play Console yet: no Data safety form to fill. "
              "The CSV stays in the dashboard and is posted once the app exists."
              % package)
        return SKIPPED
    print("FAIL  %s  HTTP %s" % (package, r.status_code))
    print("      body: %s" % (r.text[:2000] or "(empty)"))
    if r.status_code in (401, 403):
        print("      401/403 means the service account is not allowed to write "
              "Data safety for this app, or the Android Publisher API is not "
              "enabled for the project. That is a permissions finding, not a "
              "bad CSV.")
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--package")
    ap.add_argument("--csv")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--dashboard", default=".")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    targets = []
    if args.all:
        d = os.path.join(args.dashboard, "apps", "data-safety")
        for name in sorted(os.listdir(d)):
            if name.endswith(".csv"):
                targets.append((package_for(name), os.path.join(d, name)))
    elif args.package and args.csv:
        targets.append((args.package, args.csv))
    else:
        ap.error("give --package with --csv, or --all with --dashboard")

    if not targets:
        sys.exit("no CSVs found under %s/apps/data-safety" % args.dashboard)

    skipped = []
    for package, path in targets:
        with open(path, "rb") as f:
            text = f.read().decode("utf-8")
        if "PSL_DATA_COLLECTION_COLLECTS_PERSONAL_DATA" not in text:
            sys.exit("%s does not look like a Play Data safety CSV" % path)
        if args.dry_run:
            print("DRY   %s  %d bytes  (%s)" % (package, len(text), path))
            continue
        token = credentials()
        result = upload(token, package, text)
        if result == SKIPPED:
            skipped.append(package)
        elif not result:
            sys.exit(1)
    if skipped:
        print("%d app(s) skipped, not in Play Console yet: %s"
              % (len(skipped), ", ".join(skipped)))


if __name__ == "__main__":
    main()
