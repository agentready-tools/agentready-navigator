"""Local fixture and CLI helpers. Neither a catalog snapshot nor a live result."""

import argparse
import os

import httpx

from agentready_tools import AgentReady

_ORIGIN = "https://agentready-tools.com"


def demo_transport():
    def respond(request):
        assert str(request.url).startswith(_ORIGIN + "/")
        assert request.method == "GET"
        path = request.url.path
        if path == "/api/search":
            return httpx.Response(200, json={"tools": [
                {"slug": "demo-weather", "name": "Demo Weather", "url": "https://weather.example"},
                {"slug": "demo-forecast", "name": "Demo Forecast", "url": "https://forecast.example"},
            ]})
        if path == "/tools/demo-weather.json":
            return httpx.Response(200, json={
                "slug": "demo-weather",
                "verified_access": {
                    "access": "keyless",
                    "verified_at": "2026-12-09",
                    "source_url": "https://weather.example/docs",
                    "example_request": "https://weather.example/forecast?city=example",
                    "evidence": {"status": 200, "observed": ["forecast.temperature"]},
                },
            })
        if path == "/tools/demo-forecast.json":
            return httpx.Response(200, json={"slug": "demo-forecast"})
        raise AssertionError(f"Unexpected fixture route: {path}")

    return httpx.MockTransport(respond)


def args_for(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("query", nargs="?", default="weather forecast API")
    parser.add_argument("--live", action="store_true",
                        help="Send query to AgentReady; use generic public terms only")
    parser.add_argument("--account", action="store_true",
                        help="With --live, send the account token in AGENTREADY_TOKEN")
    parser.add_argument("--anon", action="store_true",
                        help="With --live, explicitly use no account token")
    args = parser.parse_args()
    if args.live and args.account == args.anon:
        parser.error("--live requires exactly one of --account or --anon")
    if not args.live and (args.account or args.anon):
        parser.error("--account and --anon require --live")
    if args.account and not os.environ.get("AGENTREADY_TOKEN"):
        parser.error("set AGENTREADY_TOKEN in the environment before using --account")
    return args


def make_client(args):
    if not args.live:
        return AgentReady(transport=demo_transport())
    token = os.environ["AGENTREADY_TOKEN"] if args.account else None
    return AgentReady(token=token)


def candidate_row(candidate):
    row = {
        "slug": candidate.slug,
        "name": candidate.name,
        "catalog": candidate.listing_url,
    }
    if candidate.access is not None:
        row["evidence"] = {
            "checked_on": candidate.access.verified_at.isoformat(),
            "evidence_source": candidate.access.source_url,
        }
    return row
