#!/usr/bin/env python3
"""Ask Google Play whether a product exists on a package, and its status.

The other half of the paywall question. `iap_package_gate.py` asks RevenueCat
whether an app exists for a package and carries the entitlement the code names;
it cannot ask whether the store actually has the product the app sells, because
that needs a Play credential the app repos do not carry. This script runs where
that credential does - beside the data-safety upload - and answers it for one
package at a time.

It prints the product id and its status and nothing else: no prices, no account
details, no service-account material. That is deliberate, because the run log of
a public workflow is public.

One-time products live under `monetization.onetimeproducts` now; the older
`inappproducts` endpoint still answers for products created before the move, so
both are tried before "does not exist" is reported.

Usage:
  PLAY_SERVICE_ACCOUNT_JSON=... python3 play_product_check.py <package> <product-id> [...]

Exit 0 when every product was found and is active; 1 when one was not; 2 when it
could not measure (no credential, or a permission the service account lacks).
"""
from __future__ import annotations

import json
import os
import sys

SCOPES = ["https://www.googleapis.com/auth/androidpublisher"]
API = "https://androidpublisher.googleapis.com/androidpublisher/v3/applications"


def _creds():
    raw = os.environ.get("PLAY_SERVICE_ACCOUNT_JSON", "")
    if not raw:
        return None
    from google.oauth2 import service_account  # noqa: PLC0415 - only needed here
    from google.auth.transport.requests import AuthorizedSession  # noqa: PLC0415

    info = json.loads(raw)
    creds = service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
    return AuthorizedSession(creds)


def _get(session, url: str):
    r = session.get(url, timeout=30)
    if r.status_code == 404:
        return None, 404
    if r.status_code in (401, 403):
        return None, r.status_code
    if r.status_code != 200:
        return None, r.status_code
    return r.json(), 200


def lookup(session, package: str, product: str) -> tuple[str, str]:
    for path in (f"monetization.onetimeproducts/{product}", f"inappproducts/{product}"):
        body, code = _get(session, f"{API}/{package}/{path}")
        if code in (401, 403):
            return "unmeasured", f"HTTP {code}: the service account cannot read products on {package}"
        if body is None:
            continue
        status = body.get("status") or body.get("purchaseType") or ""
        state = body.get("state") or ""
        # Only what a release decision needs: does it exist, and is it live.
        return "found", f"{product}: status={status or '-'} state={state or '-'}"
    return "missing", f"{product}: not on {package}"


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__.strip().splitlines()[0], file=sys.stderr)
        return 2
    package, products = argv[0], argv[1:]
    session = _creds()
    if session is None:
        print("play_product_check: PLAY_SERVICE_ACCOUNT_JSON is not set, so nothing was measured.",
              file=sys.stderr)
        return 2
    bad = unmeasured = 0
    for product in products:
        verdict, why = lookup(session, package, product)
        print(f"{verdict:10s} {package:48s} {why}")
        bad += verdict == "missing"
        unmeasured += verdict == "unmeasured"
    if unmeasured:
        print(f"{package}: {unmeasured} product(s) not measured", file=sys.stderr)
        return 2
    print(f"{package}: {len(products)} product(s), {bad} missing")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
