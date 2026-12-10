# Distribution handoff (not submitted)

## Stage before public release

The staged source is an optional package in the AgentReady Navigator repository.
The staging workflow builds only this subdirectory and does not enable production PyPI. Before
enabling its publish option, create a protected `testpypi` GitHub environment
with a required reviewer and a branch rule restricted to the default branch.
Configure a [pending Trusted Publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)
in the owner's TestPyPI account with project name `agentready-tools-client`,
the actual GitHub owner and repository, workflow `stage-testpypi.yml`, and
environment `testpypi`. Never forward an API key or put a password in CI.

Run the workflow from the default branch with uploading disabled first. After
an independently approved upload, install the exact wheel from TestPyPI with
`--no-deps` in a clean environment that already has the dependencies from
official PyPI. Do not use TestPyPI alongside PyPI as competing indexes for the
same dependency resolver. Verify the installed wheel's import and repeat the
offline demos. Keep Preview key issuance and any billable vendor trial out of
the publish job. Verify source license, project ownership, and the project name
again before any production release. A pending publisher does not reserve a name.

## LangChain listing draft (send only after production PyPI and docs are live)

- Title: Add AgentReady Tools as a Python tool integration
- Integration name: AgentReady Tools
- Language: Python
- Component type: Tools
- PyPI package: agentready-tools-client
- Documentation: Add a verified public Python SDK guide URL before submission.
- Description: Search the AgentReady catalog for APIs and MCP servers. Return source-linked candidates and distinguish verified keyless access from unknown access.
- Example: `from agentready_tools import AgentReady`, then use
  `client.as_langchain_tool()` with an open client. The catalog tool does not
  execute vendors or create keys.

[LangChain integration instructions](https://docs.langchain.com/oss/python/contributing/publish-langchain) ·
[Listing request form](https://github.com/langchain-ai/docs/issues/new?template=06-integration-submission.yml)

Do not submit this draft against TestPyPI, the MCP guide, or an unverified
package name. The published library feature and the page describing it should
match. The existing OpenAI MCP integration is a separate distribution path.
