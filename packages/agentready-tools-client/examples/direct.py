"""Direct Python search and candidate assessment; offline by default."""

import asyncio
import json

from _shared import args_for, candidate_row, make_client


async def run(args):
    async with make_client(args) as client:
        rows = await client.search(args.query, limit=3)
        report = await client.find_candidates(args.query, no_api_key=True, limit=3)
    return {
        "mode": "live catalog" if args.live else "synthetic offline fixture",
        "search": [candidate_row(row) for row in rows],
        "keyless_for_tested_request": [candidate_row(row) for row in report.verified],
        "access_unknown": [candidate_row(row) for row in report.unknown],
        "requires_key": [candidate_row(row) for row in report.excluded],
    }


if __name__ == "__main__":
    args = args_for(__doc__)
    print(json.dumps(asyncio.run(run(args)), indent=2))
