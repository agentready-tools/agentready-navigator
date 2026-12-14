# Distribution checklist

- [ ] Verify the chosen PyPI distribution name at release time; it is a draft
  name, not reserved. The existing PyPI project named `agentready` is unrelated
  and installs its own `agentready` command, so our console script is
  `agentready-tools` (since 0.1.0a8). Confirm the wheel installs no
  `agentready` script.
- [ ] Confirm the source repository, owner, distribution license, and
  publishing environment before any upload. Do not reuse a third party's
  package name or global publishing credential.
- [ ] In CI build and validate a wheel plus sdist, install the wheel on
  supported Python versions, and run the direct and LangChain examples using
  the actual published compatibility range. Run an isolated real integration
  with the AgentReady catalog after approval; keep test traffic separate.
- [ ] For PyPI, prefer a scoped GitHub Actions Trusted Publisher and a manual
  release gate. Start with TestPyPI only after authorization. See the
  [Python Packaging User Guide](https://packaging.python.org/en/latest/tutorials/packaging-projects/).
- [ ] After an installable release and a passing LangChain example, request
  a LangChain company-tool listing following its current contribution
  [contribution guide](https://docs.langchain.com/oss/python/contributing/publish-langchain)
  and [integration submission template](https://github.com/langchain-ai/docs/issues/new?template=06-integration-submission.yml). No PR to their core repository. Keep LangChain optional. OpenAI is already covered by the
  [AgentReady remote MCP guide](https://agentready-tools.com/guides/openai).
- [ ] In an approved isolated Preview with the same auth contract, issue a
  key through a signed-in owner's session, verify the key can search, check the
  token appears only for that owner, revoke it, and verify it stops working.
  No session secrets or issued keys should appear in CI artifacts.
- [ ] For standalone CLI onboarding, add first-party browser consent before
  claiming that `pip install` users can issue keys without an existing
  authenticated host application. Keep the hosted account path available.
- [ ] A failure while issuing a key may leave it created once. Before retrying,
  reconcile the account's token list; don't automatically retry a write.
- [ ] For an approved Exa smoke test, send one non-sensitive query with a
  dedicated, budgeted test key. Check usage in Exa, then dispose of the key.
  No provider keys may be placed in shared CI or commit history.
