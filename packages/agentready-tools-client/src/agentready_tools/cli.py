"""Shell interface for the standalone AgentReady Python package."""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import re
import sys
from dataclasses import asdict
from datetime import date
from typing import Sequence

from . import AccountTokenError, AgentReady, AgentReadyError, __version__
from ._exa import ExaSearchError

_CREDENTIAL_NAMES = ("AGENTREADY_TOKEN", "EXA_API_KEY", "AGENTREADY_CLERK_SESSION")
_CREDENTIAL_SHAPE = re.compile(
    r"(?<![A-Za-z0-9_])(?:(?:art_|ar_)[A-Za-z0-9_-]{16,}|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)"
)


class _UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        # argparse's default includes raw argv (possibly an accidental credential).
        raise _UsageError("Invalid command or options. See --help.")


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="agentready-tools", description="Search the AgentReady catalog from your shell.",
        allow_abbrev=False,
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("search", "Search the AgentReady catalog"),
        ("candidates", "Search and classify recorded candidate access evidence"),
        ("exa-search", "Search Exa directly using EXA_API_KEY; can consume paid usage"),
    ):
        command = commands.add_parser(name, help=help_text, allow_abbrev=False)
        command.add_argument("query", metavar="QUERY", help="Public search terms; do not include credentials")
        command.add_argument("--limit", type=int, choices=range(1, 11), default=3, metavar="N")
        if name == "candidates":
            filters = command.add_mutually_exclusive_group()
            filters.add_argument("--no-api-key", dest="keyless", action="store_true",
                                 help="Keep only recorded keyless matches (default)")
            filters.add_argument("--allow-api-key", dest="keyless", action="store_false",
                                 help="Include all checked results in matches")
            command.set_defaults(keyless=True)
            command.add_argument("--timeout", type=float, default=20.0, metavar="SECONDS",
                                 help="Overall evidence lookup budget, up to 60 seconds")
    issue = commands.add_parser("issue-key", allow_abbrev=False,
                                help="Create one key from an existing authenticated owner session")
    issue.add_argument("--name", required=True, help="Plain-text label, not a credential")
    issue.add_argument("--show-secret", action="store_true",
                       help="Explicitly authorize issuance and one-time secret output to stdout")
    return parser


def _require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise _UsageError(f"Set {name} in a trusted local environment first.")
    return value


def _contains_secret(value: str, secrets: tuple[str, ...]) -> bool:
    return bool(_CREDENTIAL_SHAPE.search(value)) or any(s in value for s in secrets)


def _clean(value: object, secrets: tuple[str, ...]) -> object:
    if isinstance(value, str):
        for secret in secrets:
            value = value.replace(secret, "[redacted]")
        return _CREDENTIAL_SHAPE.sub("[redacted]", value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _clean(v, secrets) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [_clean(v, secrets) for v in value]
    return value


async def _run(args: argparse.Namespace, secrets: tuple[str, ...]) -> dict[str, object]:
    if args.command == "issue-key":
        if not args.show_secret:
            raise _UsageError("Use --show-secret only in a private terminal to explicitly authorize a new key.")
        if _contains_secret(args.name, secrets):
            raise _UsageError("Provide a plain-text key name without credentials.")
        session = _require("AGENTREADY_CLERK_SESSION")
        created = await AgentReady.issue_account_token(name=args.name, clerk_session=session)
        # Do not serialize the credential-bearing object generally or route it via logs.
        return {"token_id": created.token_id, "name": created.name, "secret": created.secret}

    if _contains_secret(args.query, secrets):
        raise _UsageError("Provide a public search query without credentials.")
    if args.command == "exa-search":
        async with AgentReady.exa(api_key=_require("EXA_API_KEY")) as client:
            results = await client.search(args.query, limit=args.limit)
        return {"count": len(results), "results": [asdict(result) for result in results]}

    async with AgentReady(token=os.environ.get("AGENTREADY_TOKEN") or None) as client:
        if args.command == "search":
            tools = await client.search(args.query, limit=args.limit)
            return {"count": len(tools), "tools": [asdict(tool) for tool in tools]}
        report = await client.find_candidates(
            args.query, no_api_key=args.keyless, limit=args.limit, timeout=args.timeout,
        )
        return asdict(report)


def _notice(message: str) -> None:
    print(f"agentready-tools: {message}", file=sys.stderr)


def main(argv: Sequence[str] | None = None) -> int:
    """Run one shell operation; JSON success output is independent of locale."""
    try:
        args = _parser().parse_args(argv)
    except _UsageError as exc:
        _notice(str(exc))
        return 2

    secrets = tuple(value for name in _CREDENTIAL_NAMES if (value := os.environ.get(name)))
    # The CLI never emits network library logs (which could contain search URLs).
    previous_disable = logging.root.manager.disable
    logging.disable(max(logging.CRITICAL, previous_disable))
    try:
        data = asyncio.run(_run(args, secrets))
        if args.command == "issue-key":
            # Only the freshly issued key is shown voluntarily, not the authorizing session.
            data = {"token_id": _clean(data["token_id"], secrets),
                    "name": _clean(data["name"], secrets), "secret": data["secret"]}
        else:
            data = _clean(data, secrets)
        print(json.dumps(data, ensure_ascii=True, allow_nan=False), flush=True)
        return 0
    except _UsageError as exc:
        _notice(str(exc))
        return 2
    except ValueError:
        _notice("Invalid input or credential format. See the command's --help.")
        return 2
    except AccountTokenError as exc:
        _notice("Key issuance could not be confirmed. Check your account key list before trying again."
                if exc.outcome_unknown else "AgentReady did not accept the key request. Check your account and session.")
        return 1
    except ExaSearchError:
        _notice("Exa search failed. Check your key, account and usage limits. No retry was sent.")
        return 1
    except AgentReadyError:
        _notice("AgentReady request failed. Check your connection and any account token.")
        return 1
    except KeyboardInterrupt:
        _notice("Interrupted. Check your account key list before trying again."
                if args.command == "issue-key" else "Interrupted.")
        return 130
    except Exception:
        _notice("Could not confirm or show the new key. Check your account key list before trying again."
                if args.command == "issue-key" else "Could not complete the command.")
        return 1
    finally:
        logging.disable(previous_disable)
