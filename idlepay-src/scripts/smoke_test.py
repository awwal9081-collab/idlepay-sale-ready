"""Walks the real signup-to-payout flow against a LOCAL API (ENVIRONMENT=development) and prints PASS/FAIL per step.

  python smoke_test.py --partner-key ipk_...

It needs the dev verification link, so when asked run:
  docker compose exec api python -m app.dev_verify <the email shown>
and paste the token (the text after #token=).
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

PASSWORD = "Smoke-Test-Password-12345!"


def call(base, method, path, body=None, headers=None):
    request = urllib.request.Request(base + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.loads(error.read())
        except Exception:
            return error.code, {}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-url", default="http://localhost:8000")
    parser.add_argument("--partner-key", required=True)
    args = parser.parse_args()
    if urlsplit(args.api_url).hostname not in {"localhost", "127.0.0.1", "::1", "api"}:
        print("Refusing: smoke test credits money, so it only runs against a local API.", file=sys.stderr)
        return 1
    base, failures = args.api_url.rstrip("/"), 0

    def check(name, ok, detail=""):
        nonlocal failures
        print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
        failures += 0 if ok else 1
        return ok

    email = f"smoke-{uuid.uuid4().hex[:8]}@example.com"
    status, _ = call(base, "POST", "/auth/register", {"email": email, "password": PASSWORD, "age_confirmed": True, "terms_version": "1.0"})
    check("register", status == 202, status)
    print(f"\nRun: docker compose exec api python -m app.dev_verify {email}")
    token = input("Paste the token (after #token=): ").strip()
    status, _ = call(base, "POST", "/auth/verify", {"token": token, "password": PASSWORD})
    if not check("verify email", status == 200, status):
        return 1
    status, tokens = call(base, "POST", "/auth/login", {"email": email, "password": PASSWORD})
    if not check("login", status == 200 and tokens.get("access_token"), status):
        return 1
    auth = {"Authorization": "Bearer " + tokens["access_token"]}
    _, me = call(base, "GET", "/auth/me", headers=auth)
    status, _ = call(base, "POST", "/partner/usage", {"reports": []}, auth)
    check("a user token cannot report usage", status in (401, 422), status)
    status, _ = call(base, "POST", "/sharing/consent", {"policy_version": "1.0", "daily_cap_gb": 100}, auth)
    check("grant consent", status == 200, status)
    now = datetime.now(timezone.utc)
    report = {"report_id": f"smoke-{uuid.uuid4()}", "user_ref": me["id"], "bytes": 60 * 10**9,
              "period_start": (now - timedelta(hours=1)).isoformat(), "period_end": now.isoformat()}
    status, result = call(base, "POST", "/partner/usage", {"reports": [report]}, {"X-Partner-Key": args.partner_key})
    check("partner credits 60 GB ($6.00)", status == 200 and result["results"][0]["credited_micros"] == 6_000_000, result)
    _, summary = call(base, "GET", "/earnings/summary", headers=auth)
    check("balance is $6.00", summary.get("balance_micros") == 6_000_000, summary)
    payout = {"method": "PayPal", "destination": email, "gross_cents": 500}
    key = {**auth, "Idempotency-Key": f"smoke-{uuid.uuid4()}"}
    status, created = call(base, "POST", "/payouts", payout, key)
    check("payout requested with 20% fee", status == 201 and (created.get("fee_cents"), created.get("net_cents")) == (100, 400), created)
    status, again = call(base, "POST", "/payouts", payout, key)
    check("same idempotency key replays the same payout", status == 200 and again.get("id") == created.get("id"), again)
    status, _ = call(base, "POST", "/payouts", payout, {**auth, "Idempotency-Key": f"smoke-{uuid.uuid4()}"})
    check("the same earnings cannot be withdrawn twice", status == 400, status)
    print("\nDone." if not failures else f"\n{failures} step(s) failed.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
