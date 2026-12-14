# Use AgentReady from Python
<!-- Draft. Publish only after the install command works on production PyPI. -->

Use the Python client when your code should explicitly search the AgentReady
catalog. If your agent already connects over MCP and decides when to search,
you do not need to install this client.

## Install and run a first search

```sh
python -m pip install --pre agentready-tools-client
```

The client is an alpha release, so `--pre` is required until a stable version
is published.

```python
from agentready_tools import AgentReady

async with AgentReady() as catalog:
    for item in await catalog.search("weather forecast API", limit=3):
        print(item.name, item.listing_url)
```

This is a catalog search, not a weather call. An account key is optional.
If you already have one, supply it to `AgentReady(token=...)` through your
secret manager. Do not paste keys or private context into search queries.

## Add a tool to an existing LangChain agent

```sh
python -m pip install --pre 'agentready-tools-client[langchain]'
```

```python
from agentready_tools import AgentReady

async with AgentReady() as catalog:
    search_tool = catalog.as_langchain_tool()
    preview = await search_tool.ainvoke({"query": "weather forecast API"})
    # Register search_tool with the agent you already use.
```

The tool separates recorded keyless examples from unknown access. A provider
with a free plan is not necessarily keyless. The tool does not create keys,
call vendors, or decide which provider your agent must use.

## Use a provider key without a provider SDK

```python
from agentready_tools import AgentReady

async with AgentReady.exa(api_key=exa_key) as exa:
    links = await exa.search("Python packaging documentation", limit=3)
```

Pass an Exa key from your local secret manager. That operation sends the query
and key directly to Exa, not to AgentReady, and may incur charges on Exa.
It does not automatically run a recommended service.
