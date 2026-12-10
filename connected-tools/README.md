# Connected Tools: organization runner pilot

Navigator can hand an approved connection alias to this CLI when a task calls for reading the latest run of an existing Apify Actor. The request goes to the organization's runner, which reads the current provider key from Bitwarden Secrets Manager and calls Apify directly. The developer machine has **no Apify or Bitwarden keys**. This operation reads status and timestamps, never starts a paid Actor or downloads its dataset. No changes to AgentReady production, account tokens, search or MCP.

## Organization setup

1. Deploy the two Python 3.12+ files on an organization-owned Linux runner, isolated from agents and their shells. Put the Apify API token in a dedicated Bitwarden Secrets Manager project. Scope a read-only machine account to that project, use a restricted Apify token and inject the machine credential as `BWS_ACCESS_TOKEN` into only the runner service. Install the official `bws` binary from a trusted, pinned distribution. References: [Bitwarden CLI](https://bitwarden.com/help/secrets-manager-cli/), [Apify endpoint](https://docs.apify.com/api/v2/act-runs-get).
2. Generate a unique, random 256-bit URL-safe runner credential per agent by your approved provisioning process. Give it to the **client launcher** via its environment or your identity infrastructure, not in instructions, terminal arguments or chat. Save only its lowercase SHA-256 hex digest in the runner config. The same credential can be granted multiple connection aliases. This pilot credential is not the existing AgentReady account token.
3. Create an operator-only JSON config with this shape (examples below are placeholders and grant no access). Update it atomically to change approval; the next request reads it. Do not expose it to the caller.

```json
{
  "connections": {
    "catalog-job": {
      "actor": "your-org~your-approved-actor",
      "bitwarden_secret_id": "01234567-89ab-4def-8123-456789abcdef"
    }
  },
  "grants": {
    "<SHA-256 hex digest of the runner credential>": ["catalog-job"]
  }
}
```

4. Start `python runner.py --bws /usr/local/bin/bws --config /etc/agentready/connections.json` under a restricted service account. It binds only to loopback. Put it behind an organization-managed HTTPS reverse proxy with authentication boundary/rate and concurrent-request limits, short absolute timeouts, no body/header logging, no shared caching and TLS verification. Do not deploy the Python HTTP listener directly on a public interface. Only the runner has access to Bitwarden and Apify; restrict egress accordingly. Do not use a real vault with a session that can access the runner shell.

## Agent usage

The administrator supplies `AGENTREADY_RUNNER_URL` (HTTPS) and `AGENTREADY_RUNNER_TOKEN` to the client launcher. Run:

```sh
python connected-tools/client.py catalog-job
```

A prompt for the agent: “Use Navigator to find the existing Apify tool for this task. For our approved alias catalog-job, use the Connected Tools client to check the latest run. If denied, say so; do not ask for or handle a provider key.”

The only operation returns `latest_run` with status and dates, or null if there are no runs. It is not a universal executor, a cloud-browser credential store, or evidence of protection against a compromised runner. Revoking an alias stops subsequent invocations; rotate/revoke at Apify and Bitwarden after a suspected compromise. No direct website or agent can see the provider key through this API.

## Test locally (no credentials or provider charges)

```sh
cd connected-tools
python -m unittest -v
```

The tests run a live loopback runner, simulate the vault's executable and intercept the provider HTTP boundary. Live organization staging with a real read-only Actor and secret is a separate step.
