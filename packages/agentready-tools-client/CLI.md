# AgentReady CLI: Windows and Linux

Search the AgentReady catalog from the terminal, without writing Python. The
same `agentready-tools-client` package installs the `agentready-tools` command
and the Python SDK. This command is separate from the existing Navigator CLI.

The command is `agentready-tools`, not `agentready`. An unrelated PyPI package
named `agentready` installs its own `agentready` command; this package does not
install or replace it. Versions up to 0.1.0a7 used `agentready` as the command
name.

## Install a CLI-enabled wheel

Use [Python 3.10 or newer](https://www.python.org/downloads/) and an isolated
environment. Neither shell requires activation, a global install, or a change
to PowerShell's execution policy. Version **0.1.0a6** does not include this CLI.

### Windows · PowerShell

From the directory containing your reviewed CLI-enabled wheel:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install '.\agentready_tools_client-0.1.0a8-py3-none-any.whl'
.\.venv\Scripts\agentready-tools.exe --version
.\.venv\Scripts\agentready-tools.exe search 'extract tables from PDF & OCR' --limit 3
```

If `py` is unavailable, use `python -m venv .venv` after confirming that
`python` points to Python 3.

### Linux · Bash

```bash
python3 -m venv .venv
./.venv/bin/python -m pip install './agentready_tools_client-0.1.0a8-py3-none-any.whl'
./.venv/bin/agentready-tools --version
./.venv/bin/agentready-tools search 'extract tables from PDF & OCR' --limit 3
```

**After publication to PyPI only:** substitute
`-m pip install --pre 'agentready-tools-client==0.1.0a8'` for the local
installation. Use the exact version listed in the release notes. Do not confuse
the Python import name `agentready_tools` with the distribution name. You can
invoke the CLI with the environment's Python using `-m agentready_tools` if
needed.

## Commands

In the examples below, substitute your platform's launcher path above if
`agentready-tools` is not on PATH.

| Command | Result | Credentials |
| --- | --- | --- |
| `agentready-tools search "weather forecast API" --limit 3` | Catalog entries | None for public search; optional `AGENTREADY_TOKEN` |
| `agentready-tools candidates "weather forecast API" --no-api-key --limit 3` | Access-evidence groups: verified, unknown, and excluded | Optional `AGENTREADY_TOKEN` |
| `agentready-tools exa-search "public Python packaging documentation" --limit 3` | Direct Exa search results | Your `EXA_API_KEY`; may incur provider charges |
| `agentready-tools issue-key --name "Research agent" --show-secret` | Requests one new account key; stdout contains its secret | A fresh `AGENTREADY_CLERK_SESSION` from a trusted app signed in as the account owner |

A catalog entry is not proof that a vendor works for your task. Candidate
evidence applies to the recorded example, not every operation. A free tier
doesn't mean no key is needed; missing evidence stays unknown. Neither catalog
command executes a listed service.

The key command does not sign you in or read browser cookies. Run it only in a
private, non-recorded terminal. The new key is revealed only when requested
explicitly; store it in your secret manager, not a log. If a request may have
created a key but the response was lost, check your account before retrying.
For individual use, create a key in [your AgentReady account](https://agentready-tools.com/account).
Never put secrets in arguments, queries or shell history.

## Pipe output into a shell

Successful calls return JSON, including a search with no matches. Errors are
on stderr; use the exit code rather than treating an error as an empty list.

**PowerShell**

```powershell
$result = & .\.venv\Scripts\agentready-tools.exe search 'מזג אוויר' --limit 3
if ($LASTEXITCODE -ne 0) { throw 'AgentReady search failed' }
$result | ConvertFrom-Json
```

**Bash** (with optional `jq`)

```bash
set -o pipefail
./.venv/bin/agentready-tools search 'מזג אוויר' --limit 3 | jq .
```

See [PowerShell ConvertFrom-Json](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/convertfrom-json).
Use `agentready-tools --help` for the command reference and
`agentready-tools <command> --help` for options. Exit codes: 0 success, 2 bad
input or missing required credentials, 1 request failure, 130 interrupted.

For other ways to integrate, see the [Python SDK quickstart](https://github.com/agentready-tools/agentready-navigator/blob/main/packages/agentready-tools-client/README.md), the
[TypeScript quickstart](https://github.com/agentready-tools/agentready-navigator/issues/41),
and [MCP examples for Go, Java, and C#](https://github.com/agentready-tools/agentready-navigator/issues/42).
Registering an AgentReady tool with LangChain still uses the Python adapter.
