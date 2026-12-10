# AgentReady Navigator

**An open-source Agent Skill that helps coding agents choose the right external service for a task: an API, an MCP server or a keyless endpoint, with the official source to check before using it.**

[![MIT License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Read the Skill](https://img.shields.io/badge/Agent_Skill-SKILL.md-blue)](skills/agentready-navigator/SKILL.md)
[![Status: early, testers wanted](https://img.shields.io/badge/status-early%2C_testers_wanted-orange)](https://github.com/agentready-tools/agentready-navigator/issues/2)

Created and maintained by [Moshe Uziel](https://mosheuziel.com) as part of the independent [AgentReady Lab](https://agentready-tools.com/lab).

## Popular AgentReady tasks

| What your agent needs to do | Task guide |
| --- | --- |
| Create an animated video | [Create an animated video on AgentReady](https://agentready-tools.com/task/create-animated-video) |
| Deploy a website | [Deploy a website on AgentReady](https://agentready-tools.com/task/deploy-website) |
| Track a parcel | [Track a parcel on AgentReady](https://agentready-tools.com/task/track-parcel) |
| Find current news sources | [Find current news sources on AgentReady](https://agentready-tools.com/task/find-news) |
| Find parking tools and data | [Find parking tools and data on AgentReady](https://agentready-tools.com/task/find-parking) |
| Find a research paper | [Find a research paper on AgentReady](https://agentready-tools.com/task/find-research-paper) |
| Look up official legal information | [Look up official legal information on AgentReady](https://agentready-tools.com/task/look-up-legal-information) |

## Install

```sh
npx skills add agentready-tools/agentready-navigator --skill agentready-navigator
```

To install for one agent only, add `-a`:

```sh
npx skills add agentready-tools/agentready-navigator --skill agentready-navigator -a claude-code
npx skills add agentready-tools/agentready-navigator --skill agentready-navigator -a antigravity
```

To remove it: `npx skills remove agentready-navigator -y`

Works with Claude Code, Codex, Cursor, Gemini CLI and Antigravity. Overview and install options: **https://agentready-tools.com/navigator**

## Why it exists

Coding agents are good at writing an integration. They are less reliable at deciding which service to integrate with. Ask for transactional email, a hosted Postgres or LLM tracing and the agent usually picks a vendor from memory, then reads scattered docs to work out the endpoint, auth and free tier.

Navigator starts from the task instead of the vendor. It looks the task up in the [AgentReady Tools](https://agentready-tools.com) catalog, compares candidates across providers against your constraints (keyless, local, protocol, cost), and returns a short answer with the official source. If the chosen vendor publishes its own official skill, Navigator hands off to it and stops. If a tool you already have can do the job, it gets out of the way.

It recommends. It does not sign you up, call a provider, install anything or send telemetry.

## Usage

Ask your agent a question where it has to pick a provider, without naming one:

> Which API should I use to add transactional email to a Node app? Give endpoint, auth and free tier.

This is a real run from our tests (Claude Code, Navigator 0.4.5, empty folder, no sources named in the prompt). The agent loaded Navigator on its own, ran `get-route.mjs --find "transactional email"` and `search.mjs`, read the Resend card from the AgentReady catalog and answered with Resend.

## Where it stands

It is early, and we are genuinely excited about what we are seeing. Here is what we have learned so far, including what does not work yet.

- **Getting agents to reach for it.** With the original skill description, Claude Code loaded Navigator in 0 of 6 test sessions. After we rewrote the description to say "load this before you pick an external API", it loaded in 6 of 6. A small pilot (18 sessions), but a clear signal about how much the description matters.
- **Real coding work.** In our own development, Claude Code and Antigravity used Navigator (we asked them to start with it) to choose providers for a Postgres database, transactional email and LLM tracing.
- **Shaped by the agents themselves.** After each run we ask the agent what was missing, wrong or confusing. That feedback drove six releases on 30 November 2026 (0.4.0 to 0.4.5) and the --find aliases in 0.4.6.
- **A lab simulation.** In a controlled simulation (a deterministic path model over 28 tasks, not real agent runs), following Navigator's route took about 57% fewer requests and 53% fewer estimated tokens than starting from `/llms.txt`. Validating that with real agent runs is the next step. Method in [docs/benchmark.md](docs/benchmark.md).
- **What still needs work.** `--find` sometimes misses a task that does exist, and everything above comes from our own tests. We have no independent users yet. That is where you come in.

## Help us test it

- Try it on a real task and tell us how it went in the [early testers thread](https://github.com/agentready-tools/agentready-navigator/issues/2).
- Your agent found no tool for something? [Report a missing task](https://github.com/agentready-tools/agentready-navigator/issues/new?template=missing-task.md).
- Navigator pointed to the wrong place? [Report a wrong route](https://github.com/agentready-tools/agentready-navigator/issues/new?template=wrong-route.md).
- Want to add a task, an alias or a fix? Read [CONTRIBUTING.md](CONTRIBUTING.md).

## Install notes

When a route fails, Navigator tags the likely cause with an [AgentReady spec](https://agentready.org) requirement ID (for example `AR-FIND-01` for a blocked page) so failures are comparable across tasks.

Another example prompt:

> Find a remote browser API that works with existing Playwright code and needs no local browser binaries. Use AgentReady Navigator. Compare native Playwright protocol and CDP, authentication and limitations.

Expected result: a short, evidence-backed comparison, not a provisioned browser or a vendor call. Public discovery endpoints need no AgentReady API key; model, runtime and downstream provider costs are separate. Pricing and limits are not verified here. Check current official documentation before obtaining credentials or executing a task.

Runtime-specific installation and activation still need independent validation. If your agent supports manual skill installation, copy the whole `skills/agentready-navigator` directory according to that agent's documentation. To uninstall with the installer, run `npx skills remove agentready-navigator -y`; otherwise use your runtime's documented removal procedure. To update, follow that same procedure and reinstall; Navigator does not auto-update itself.

## Migration from AgentReady Gateway

This project was renamed from AgentReady Gateway. After the GitHub repository rename, the old repository URL should redirect; do not recreate the old repository name. The canonical Skill id is `agentready-navigator`. The previous `--skill agentready-gateway` command is not claimed to work after the Skill folder rename, even if the old repository URL redirects. Uninstall the old Skill, then install with the command above.

The optional Python module remains `agentready_gateway`. `python3 -m agentready_navigator` is a thin alias for the same implementation. Since 0.3.0 every network path (both Node helpers and the Python CLI) sends one User-Agent, `AgentReadyNavigator/<version>`, currently `AgentReadyNavigator/0.5.0`. Releases 0.3.0 through 0.4.5 sent `AgentReadyNavigator/0.3`. Earlier releases sent `AgentReadyGateway/0.1` or `/0.2`, so analytics before and after 2026-11-29 need both names.

## Optional Python client

The [AgentReady Tools client](packages/agentready-tools-client/README.md) is a
separate, opt-in Python package in this repository. It gives Python applications
direct access to the AgentReady catalog and an optional LangChain adapter.
The Navigator skill and its existing dependency-free Python CLI do not install
or call this package. Provider requests, when explicitly enabled in a Python
application, are separate from catalog discovery.

## How the Skill is built

The layout follows the patterns shared by the most installed public skills ([anthropics/skills](https://github.com/anthropics/skills), [vercel-labs/agent-skills](https://github.com/vercel-labs/agent-skills), the [Agent Skills spec](https://agentskills.io/specification)):

- A trigger-first `description` that names concrete user phrasings and near misses, because the description is the only part an agent sees before deciding to load the skill.
- A short `SKILL.md` body (about 50 lines): requirements, a four-rung ladder that stops at the first answer, one output shape, and safety rules.
- Detail moved to `references/` (surfaces and sizes, validation rules, worked examples) and loaded only when needed.
- Deterministic helpers in `scripts/` that shrink what the agent reads: `get-route.mjs` trims task pages and `search.mjs` returns about 250 bytes per tool instead of about 5 KB.
- A trigger eval set in `evals/trigger-evals.json` and a $0 path benchmark in `benchmark/` ([spec](docs/benchmark.md)).

## Page size per task (bytes)

This table measures page size in bytes only. It is not a measure of model tokens, cost or end-to-end agent efficiency. Most of the reduction comes from task pages that have a ready path, meaning a "Start here" or "Run it" section the agent can read on its own. Pages without one barely shrink yet.

| Task page | Full page (bytes) | Focused read (bytes) | Fewer bytes |
|---|---|---|---|
| track-parcel | 6,057 | 1,487 | 75% |
| check-weather | 3,709 | 1,211 | 67% |
| find-flight | 6,365 | 2,536 | 60% |
| look-up-health-information | 8,154 | 935 | 89% |
| plan-trip | 6,488 | 2,144 | 67% |
| find-news (no ready path) | 5,664 | 5,407 | 5% |
| call-llm (no ready path) | 5,072 | 4,815 | 5% |
| find-job (no ready path) | 3,052 | 2,795 | 8% |
| **Sample of 20 pages, focused read** | 96,774 | 66,743 | 31% |
| **Sample of 20 pages, task subgraph** | 96,774 | 56,023 | 42% |

Across 28 tasks based on real AgentReady demand, the modeled path using the Skill required 45 requests and about 97k estimated tokens. The modeled path starting from `/llms.txt` required 104 requests and about 208k estimated tokens. This was not a live agent run. Details are in [docs/benchmark.md](docs/benchmark.md).

Method: we measured page bytes on live agentready-tools.com on 2026-11-29 and estimated tokens as bytes divided by 4. This was not a live agent run. We are adding ready paths to more task pages so the typical page improves.

## Quick comparison

| Without a discovery workflow | With Navigator |
|---|---|
| Search from scratch and inspect scattered vendor docs | Start with task-specific candidates and official evidence |
| Guess whether an API supports the required output | Compare documented capabilities and explicit unknowns |
| Get stuck when the task index is unavailable | Use the bundled, dated decision cards and task inventory |

The table describes the intended workflow, not a measured performance claim.

Or try a bundled decision card directly, without an agent runtime or a network request after cloning:

```sh
git clone https://github.com/agentready-tools/agentready-navigator.git
cd agentready-navigator
python3 -m agentready_gateway discover "hosted browser with native Playwright"
```

**Example decision card** (abridged documentation-backed data, not a provider execution):

| Candidate | Access | Fit |
|---|---|---|
| [Browserless](https://docs.browserless.io/overview/getting-started/connect-playwright) | API token | Hosted CDP and documented native Playwright endpoint |
| [Browserbase](https://www.browserbase.com/templates/playwright) | API key | Hosted Chromium via CDP; verify feature compatibility |

## How it works

```mermaid
flowchart LR
  A[Agent receives a task] --> B{Suitable authorized tool exists?}
  B -->|Yes| C[Use existing tool]
  B -->|No| D[Navigator finds task route]
  D --> E[Compare access, cost and evidence]
  E --> F[Choose feasible official route]
  F --> G[Verify actual result]
```

If a local or already authorized tool can do the job, skip Navigator. If external access is prohibited, stay local.

When current evidence would help, choose one focused first-party read, not both by default:

- Execution guidance: `https://agentready-tools.com/task/<task-id>.md`
- Relationship or candidate discovery: `https://agentready-tools.com/api/graph?task=<task-id>&depth=1&limit=10` (existing graph API; `solves` means catalog assignment, not verified success)

| Task | Start here |
|---|---|
| Extract document text | [PDF and document workflow](https://agentready-tools.com/task/extract-pdf-text.md) |
| Find current news | [News workflow](https://agentready-tools.com/task/find-news.md) |
| Currency reference rate | [Currency workflow](https://agentready-tools.com/task/convert-currency.md) |
| All tasks | [Live task index](https://agentready-tools.com/task.md) |

These links are examples, not claims that an agent has successfully executed the tasks. Verify access and evidence for each use.

## Decision cards: from a task to a shortlist

Three documentation-backed examples are bundled, so agents can start even when the live task index cannot be retrieved.

| Need | Offline command | What it compares |
|---|---|---|
| Structured PDF tables | `recommend pdf-tables` | LlamaParse and Reducto; formats, access and limitations |
| Remote Playwright | `recommend remote-playwright` | Browserless and Browserbase; protocol and access |
| Delegated research | `recommend delegate-research` | Parallel and Exa; structured outputs and access |

These are curated leads, not rankings, benchmarks or successful vendor invocations. Pricing and limits are explicitly unknown where not checked. Each card includes official evidence, a review date, direct AgentReady links and a next step. [Read the cards](skills/agentready-navigator/references/playbooks.json). [Dated task inventory](skills/agentready-navigator/references/tasks.json).

## Your next task

When a different task needs an external capability, reuse the installed Skill rather than reinstalling it. Open the relevant [AgentReady task page](https://agentready-tools.com/task.md) or tool card to check current evidence, when access permits. The offline `discover` command returns a candidate shortlist or dated route with first-party next-discovery links and official evidence. No automatic site visit, telemetry, provider call, or forced discovery hop. If a native tool suffices, bypass Navigator; if the site is inaccessible, use official sources directly.

## Optional local CLI

Requires Python 3.10+; no third-party Python dependencies. From a clone:

```sh
python3 -m agentready_gateway discover "extract tables from PDF"
python3 -m agentready_gateway discover --existing-tool
python3 -m agentready_gateway recommend pdf-tables
python3 -m agentready_gateway snapshot-route "read PDF"
python3 -m agentready_gateway route "read PDF"
python3 -m agentready_gateway tasks
python3 -m agentready_gateway search-link "web scraping API"
python3 -m agentready_gateway route --existing-tool
```

`python3 -m agentready_navigator` accepts the same commands. The route command fetches the public task index, matches locally and returns JSON with Markdown and HTML destinations. The discover, recommend and snapshot-route commands read bundled data without network calls. The discover command uses conservative English keyword rules for three curated cards, then falls back to the dated task index. It is not a semantic classifier or a guarantee of fit. Known limitations include negation, local-only or no-cloud constraints, and keyless-only requirements; the Skill must apply hard-constraint checks itself. Snapshot routing is labeled as not live verified. It abstains on ambiguity or missing routes. `search-link` constructs a URL locally; it does not send the search. Do not put secrets or personal data in query URLs or shell arguments. For offline use, supply `--index path/to/task.md` before the command. The English phrase matcher is deliberately conservative; an agent can choose an exact task ID for other languages.

## MCP and data

The existing AgentReady MCP endpoint is `https://agentready-tools.com/mcp`. See [MCP documentation](https://agentready-tools.com/docs/mcp). Discovery methods are read-only; the server also exposes separate action/community capabilities. Connect only with approval and use only capabilities you intend to authorize. Navigator does not execute vendor tools, install integrations automatically or perform transactions.

Use the [live catalog](https://agentready-tools.com/tools.json) and [open catalog exports and data license](https://github.com/agentready-tools/skills/tree/main/catalog). Data has its own licensing terms; the MIT code license here does not relicense third-party data. Listings are leads, not endorsements. Some site links may be affiliate links; see the [directory disclosure](https://agentready-tools.com/directory) and [privacy policy](https://agentready-tools.com/privacy).

## Contribute

Report a wrong route, missing capability, unclear access requirement or reproducible failure. See [CONTRIBUTING.md](CONTRIBUTING.md) and [security guidance](SECURITY.md). If Navigator helps your agent find useful tools, consider starring the repository.

Created and maintained by [Moshe Uziel](https://mosheuziel.com) ([@mosheuzi](https://github.com/mosheuzi)), AgentReady Lab. MIT license. Not affiliated with Context7, GSD, agentgateway, or the AgentReady.org standard.
