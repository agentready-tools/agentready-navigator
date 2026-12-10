"""Check the latest run of an organization-approved Apify Actor."""
import argparse
import json
import os
import sys
from urllib.parse import urlsplit
import urllib.request
from runner import ALIAS, BEARER, DIRECT, STATUSES, timestamp


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("connection", help="alias supplied by your organization's administrator")
    args = parser.parse_args()
    endpoint = os.environ.get("AGENTREADY_RUNNER_URL", "")
    token = os.environ.get("AGENTREADY_RUNNER_TOKEN", "")
    try:
        base = urlsplit(endpoint)
        if (base.scheme != "https" or not base.hostname or base.username or base.password
                or base.path not in ("", "/") or base.query or base.fragment
                or not BEARER.fullmatch(token) or not ALIAS.fullmatch(args.connection)):
            raise ValueError
        request = urllib.request.Request(
            endpoint.rstrip("/") + "/v1/apify/latest-run",
            data=json.dumps({"connection": args.connection}).encode(),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
        try:
            with DIRECT.open(request, timeout=24) as response:
                row = json.loads(response.read(4096))["latest_run"]
                if row is not None:
                    if not isinstance(row, dict) or row.get("status") not in STATUSES:
                        raise ValueError
                    row = {"status": row["status"], "started_at": timestamp(row.get("started_at")),
                           "finished_at": timestamp(row.get("finished_at"))}
                print(json.dumps({"latest_run": row}))
        except urllib.error.HTTPError as exc:
            with exc:
                payload = json.loads(exc.read(4096))
            code = payload.get("error") if isinstance(payload, dict) else ""
            safe = {"not_authorized", "connection_not_allowed", "connection_unavailable",
                    "vault_unavailable", "provider_access_denied", "provider_rate_limited",
                    "provider_unavailable", "configuration_unavailable"}
            print(json.dumps({"error": code if code in safe else "runner_unavailable"}))
            return 1
    except (ValueError, OSError, KeyError, TypeError):
        print(json.dumps({"error": "runner_unavailable"}))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
