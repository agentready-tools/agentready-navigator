# AgentReady Tools for Python (alpha)

Use the AgentReady catalog from code without asking a model to choose whether
to search. Your agent still decides which service to use. The client does not
call any listed vendor or change any records.

```python
from agentready_tools import AgentReady

async with AgentReady() as client:
    matches = await client.search("weather forecast API", limit=3)
    report = await client.find_candidates(
        "weather forecast API", no_api_key=True, limit=3,
    )
```

The second method checks a bounded list of candidates against catalog access
evidence. A free plan, an HTTP 200, or a public documentation link does not
prove that an API is callable without a key. Confirmed keyless, unknown,
and excluded candidates remain separate. This is a catalog lookup, not a
live verification against the vendors, and not an exhaustive search.

This draft is **not on PyPI**. Install it from this source directory
(`python -m pip install .`) or from the supplied alpha wheel. The client
uses the public catalog by default. For authenticated use, pass a token
from a secret manager as `AgentReady(token=...)`; never put keys in
search queries, prompts, URLs, or source control.

Application code uses the same public import to expose lookup as a LangChain
tool. Install the optional `langchain` extra only where you use that adapter;
the base client does not import or require LangChain.

```python
from agentready_tools import AgentReady

async with AgentReady() as client:
    tool = client.as_langchain_tool()
    result = await tool.ainvoke({"query": "weather forecast API"})
```

Register that tool with your existing agent if needed. It exposes only the
public search query, not token issuance or credentials. Keep the client open
while the tool is in use.
These examples do not require MCP or an OpenAI key. If your agent is already connected
to the AgentReady MCP server, it does not need this package.

Run offline checks from this directory:
```sh
PYTHONPATH=src python -m unittest discover -s tests -v
```

## Run the demos

```sh
python examples/direct.py
python -m pip install '.[langchain]'
python examples/langchain_tool.py
```

Both demos default to a local synthetic fixture; the LangChain example invokes
the tool directly without a model. To query the public catalog intentionally,
pass `--live --anon` with generic, non-sensitive search terms. For a private
account token, set `AGENTREADY_TOKEN` and pass `--live --account`. A dated
keyless example is evidence for that request, not all of the vendor's API.

## Issue an account key from a trusted Python application

A trusted application that already has a fresh, authenticated **owner's Clerk
session** can issue an AgentReady account key without reimplementing the account
API. Call this only after the owner explicitly requests issuance:

```python
from agentready_tools import AgentReady

# supplied by the application's existing trusted sign-in, not a prompt or CLI arg
key = await AgentReady.issue_account_token(name="Research agent", clerk_session=owner_session)
# Save key.secret to your secret manager; do not print it.
async with AgentReady(token=key.secret) as client:
    results = await client.search("weather forecast API")
```

The server verifies the session, selects the account, and creates the key.
The client does not read browser cookies, handle Google credentials, issue
keys for anonymous users, or retry issuance after a failed or ambiguous request.
If the request may have succeeded, check the account page before trying again.
This method is for applications that **already have** a valid owner session.
A standalone browser approval flow for an unconnected CLI is not included.
For now, a standalone user can create a key in
[their AgentReady account](https://agentready-tools.com/account).

## Bring your own provider key: Exa search

Use the same AgentReady import to perform an explicitly chosen vendor search.
Here `exa_key` comes from your local secret manager, not the model or a prompt.

```python
from agentready_tools import AgentReady

async with AgentReady.exa(api_key=exa_key) as exa:
    results = await exa.search("public Python packaging docs", limit=3)
```

This operation sends your query and Exa credential directly to Exa's fixed
[Search API](https://exa.ai/docs/reference/search), not to AgentReady. It does
not use the catalog token, select or invoke vendors from search results, follow
redirects, or retry a potentially billable request. Exa provides the results
and may charge your Exa account. Use non-sensitive queries and never paste your
key into a query. The adapter returns links and titles, not full pages. The
read-only LangChain catalog tool does not expose this provider operation.

Run `python examples/exa_direct.py` for a synthetic, offline demonstration.
Only `--live` reads `EXA_API_KEY` and makes a potentially billable call.
