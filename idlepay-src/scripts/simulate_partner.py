"""Sandbox partner: sends usage reports to a LOCAL API so you can watch balances move in a demo.

  python simulate_partner.py --key ipk_... --user <user uuid> --gb 2

Create the key first with: docker compose exec api python -m app.cli create-partner Sandbox
It refuses any address that is not your own machine or the compose service name, so it cannot credit a live system.
The user must already have turned on sharing (consent) or the report is rejected.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "api"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-url", default="http://localhost:8000")
    parser.add_argument("--key", required=True)
    parser.add_argument("--user", required=True, help="the user's id from GET /auth/me")
    parser.add_argument("--gb", type=float, default=1.0)
    parser.add_argument("--reports", type=int, default=1)
    args = parser.parse_args()
    if urlsplit(args.api_url).hostname not in LOCAL_HOSTS:
        print("Refusing: this simulator only talks to a local API (localhost, 127.0.0.1 or 'api').", file=sys.stderr)
        return 1
    now = datetime.now(timezone.utc)
    reports = [{"report_id": f"sim-{uuid.uuid4()}", "user_ref": args.user, "bytes": int(args.gb * 1e9),
                "period_start": (now - timedelta(hours=1)).isoformat(), "period_end": now.isoformat()}
               for _ in range(args.reports)]
    request = urllib.request.Request(args.api_url.rstrip("/") + "/partner/usage", method="POST",
                                     data=json.dumps({"reports": reports}).encode(),
                                     headers={"Content-Type": "application/json", "X-Partner-Key": args.key})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            print(json.dumps(json.loads(response.read()), indent=2))
    except urllib.error.HTTPError as error:
        print(f"HTTP {error.code}: {error.read().decode()}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
