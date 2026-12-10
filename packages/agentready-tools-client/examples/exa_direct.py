"""Search Exa directly with your own key; offline by default and no vendor SDK."""

import argparse
import asyncio
import json
import os

from agentready_tools import AgentReady

_FIXTURE_KEY = "synthetic-exa-key-not-a-secret"
_DEFAULT_QUERY = "public weather forecast documentation"


def _demo_transport():
    # Mocking is only for this offline example, not part of the live use path.
    import httpx

    def respond(request):
        if request.method != "POST" or request.url != httpx.URL("https://api.exa.ai/search"):
            raise AssertionError("Unexpected provider request in offline fixture")
        if request.headers.get("x-api-key") != _FIXTURE_KEY:
            raise AssertionError("Expected only the synthetic fixture key")
        payload = json.loads(request.content)
        if payload.get("numResults") != 3:
            raise AssertionError("Expected a bounded search in offline fixture")
        return httpx.Response(200, json={"results": [
            {
                "title": "Synthetic forecast documentation",
                "url": "https://weather.example/docs",
            },
            {
                "title": "Synthetic forecast examples",
                "url": "https://forecast.example/examples",
            },
        ]})

    return httpx.MockTransport(respond)


async def run(query, *, live=False):
    if live:
        key = os.environ.get("EXA_API_KEY")
        if not key or not key.strip():
            raise SystemExit("Set EXA_API_KEY in your environment before using --live.")
        client = AgentReady.exa(api_key=key)
    else:
        key = _FIXTURE_KEY
        client = AgentReady.exa(api_key=key, transport=_demo_transport())

    async with client as exa:
        results = await exa.search(query, limit=3)
    return {
        "mode": "live Exa API" if live else "synthetic offline fixture",
        "results": [
            {
                # Do not display the credential even if a response echoes it.
                "title": result.title.replace(key, "[redacted]"),
                "url": result.url.replace(key, "[redacted]"),
            }
            for result in results
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", nargs="?", default=_DEFAULT_QUERY)
    parser.add_argument(
        "--live",
        action="store_true",
        help="Send the query directly to Exa with EXA_API_KEY. Exa may charge your account.",
    )
    args = parser.parse_args(argv)
    print(json.dumps(asyncio.run(run(args.query, live=args.live)), indent=2))


if __name__ == "__main__":
    main()
