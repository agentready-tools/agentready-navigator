# AgentReady Tools for Python

Search the AgentReady catalog from Python and get source-linked candidates for
APIs and MCP servers. Your application decides when to search, and your agent
decides which tool to use. This optional package does not replace the Navigator
skill, its CLI, or the AgentReady MCP server.

## Install

The distribution name is `agentready-tools-client`; the Python import is
`agentready_tools`. It requires Python 3.10 or later.

After the alpha is published to PyPI, install it with:

```sh
python -m pip install --pre agentready-tools-client
```

For a TestPyPI release, use the exact version from the release announcement
with `--index-url https://test.pypi.org/simple/ --no-deps` in an environment
that already has the dependencies installed from official PyPI. If no package
has been published, use the source checkout instructions below.

## From the terminal

The same distribution also installs the `agentready-tools` command, with
`python -m agentready_tools` as a fallback. See the [CLI quickstart for
Windows PowerShell and Linux Bash](https://github.com/agentready-tools/agentready-navigator/blob/main/packages/agentready-tools-client/CLI.md)
before installing the CLI alpha.

The command is `agentready-tools`, not `agentready`. An unrelated PyPI
package named `agentready` installs its own `agentready` command; this package
does not install or replace it, so both can live in the same environment.
Versions up to 0.1.0a7 used `agentready` as the command name.

## Search the catalog

```python
import asyncio

from agentready_tools import AgentReady


async def main():
    async with AgentReady() as client:
        matches = await client.search("weather forecast API", limit=3)
        for match in matches:
            print(match.slug, match.listing_url)

        report = await client.find_candidates(
            "weather forecast API", no_api_key=True, limit=3,
        )
        print("Verified examples:", [candidate.slug for candidate in report.verified])
        print("Unknown access:", [candidate.slug for candidate in report.unknown])


if __name__ == "__main__":
    asyncio.run(main())
```

No key is required for the public catalog. Pass an AgentReady account key
from your secret manager as `AgentReady(token=...)` for authenticated search.
Do not put keys in queries, prompts, URLs, or source control.

`find_candidates()` checks access evidence for a bounded set of results. A
free plan does not mean keyless access. Verified keyless evidence applies to
the recorded example request, not every endpoint or the user's task. Missing
evidence stays unknown. Neither catalog method calls a listed vendor.

## Add catalog search to LangChain

Once the alpha is on PyPI, install the optional extra with
`python -m pip install --pre 'agentready-tools-client[langchain]'`. LangChain is
not required for the base client.

```python
import asyncio

from agentready_tools import AgentReady


async def main():
    async with AgentReady() as client:
        tool = client.as_langchain_tool()
        result = await tool.ainvoke({"query": "weather forecast API"})
        print(result)


if __name__ == "__main__":
    asyncio.run(main())
```

The tool accepts a public search query. It cannot issue keys or call vendors.
If you register it with an agent, keep the client open while the tool is in use.
No model key is needed to run this example.

## Issue an account key from a trusted application

If your application already has a fresh Clerk session from the signed-in
account owner, it can call `AgentReady.issue_account_token()` after the owner
explicitly requests a key:

```python
from agentready_tools import AgentReady


async def issue_key(owner_session, save_secret):
    key = await AgentReady.issue_account_token(
        name="Research agent", clerk_session=owner_session,
    )
    await save_secret(key.secret)
```

This is a function for an existing authenticated application:
`owner_session` comes from its sign-in flow, and `save_secret` is its
async secret-store callback. The client does not sign users in, read browser
cookies, handle passwords, or retry issuance automatically. If the response
is ambiguous, check the account before trying again. Standalone users can
create a key in [their AgentReady account](https://agentready-tools.com/account).

## Search Exa directly with your own key

This optional operation sends the search query and Exa key directly to
[Exa's Search API](https://exa.ai/docs/reference/search), not AgentReady.
It can incur charges on your Exa account. The client does not follow result
links or retry potentially billable requests, and this operation is not
exposed by the LangChain catalog tool.

```python
import asyncio
import os

from agentready_tools import AgentReady


async def main():
    async with AgentReady.exa(api_key=os.environ["EXA_API_KEY"]) as exa:
        results = await exa.search("public Python packaging docs", limit=3)
        for result in results:
            print(result.title, result.url)


if __name__ == "__main__":
    asyncio.run(main())
```

Supply `EXA_API_KEY` from your local secret manager. Use only non-sensitive
queries and never paste a key into a query.

## Source checkout: build and test offline

These commands use files from the
[package source directory](https://github.com/agentready-tools/agentready-navigator/tree/main/packages/agentready-tools-client),
not files installed by the wheel. Run them from that directory:

```sh
python -m pip install '.[langchain]'
python -m unittest discover -s tests -v
python examples/direct.py
python examples/langchain_tool.py
python examples/exa_direct.py
```

The examples use synthetic offline fixtures by default. Do not pass
`--live` when checking the package offline.

Candidate lookup defaults to a 20-second total budget. If access checks time out, unchecked results stay unknown. The caller can set `timeout=` up to 60 seconds.

## Maintainer release flow

1. Stage the chosen version using **Stage Python package on TestPyPI** and
   verify that exact wheel in a clean environment; do not use TestPyPI to
   resolve dependencies. TestPyPI and public PyPI are independent.
2. After review and merge to `main`, **Publish Python package to PyPI** can
   be dispatched with `publish_to_pypi=false` for verification only. It
   builds and tests fresh artifacts from that commit without publishing.
3. Public release requires separate approval. Dispatch on `main` with
   `publish_to_pypi=true` and `expected_version` set to the reviewed version.
   For the intended alpha, also set `allow_prerelease=true`. Confirm the
   commit and artifacts before approving the protected `pypi` environment.
   The workflow refuses an existing version or an inconclusive registry
   lookup. Do not add a PyPI API token or republish a version.
4. Once an approved publish succeeds, confirm the exact version and artifact
   hashes on public PyPI, then install that version in a fresh environment.

See [PyPI Trusted Publishing](https://docs.pypi.org/trusted-publishers/).
