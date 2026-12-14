# Changelog

## agentready-tools-client 0.1.0 (2026-12-14)

- First stable release of the Python client on PyPI. The version moves from the `0.1.0a8` pre-release to `0.1.0`, so `python -m pip install agentready-tools-client` installs it without `--pre`. Install instructions in the README, the Python guide draft and the CLI quickstart no longer use `--pre`. The development status classifier changes from Alpha to Beta. No API or CLI changes since 0.1.0a8.

## 0.5.1 (2026-12-14)

- Route index refresh. `references/route-index.json` was rebuilt on 2026-12-14 with `scripts/build-route-index.mjs` from live `tools.json`, `graph.json` and the task pages. Tools: 394 (built 2026-12-01) to 435, with 41 added and none removed. Edges: 565 to 608 (start_here 162 to 181, catalog_list 403 to 427). Card corrections since 0.5.0 are picked up as published, for example 13 tools now marked `mcp: true` and ShipEngine renamed to "ShipStation API (formerly ShipEngine)". `scripts/route-index-inputs.json` is unchanged. Of the new tools, only Remotion MCP is linked from a Start here section, and the page links it directly. No new tool needed a curated lead edge, and no free-tier or auth label was added without a checked source.
- The builder now drops edges to tasks that `tasks.json` does not list. The live graph has three such tasks (`find-library-docs`, `manage-store-catalog`, `manage-website-content`) and `get-route.mjs` rejects unknown IDs, so those edges would have put an unroutable ID on a `--find` card. The tools stay searchable by BM25. A test checks that the committed index only names listed tasks.
- Confidence flag drift fix. As the catalog grows, idf rises, and at 435 tools the word "at" crossed the `FLOOR_MIN_IDF` cutoff (2.44 to 2.54). That turned "book a table at a karaoke bar" into an unflagged card and pushed the dev negatives over their floor (15% unflagged against 10%). A fixed list of English function words (`FLOOR_FUNCTION_WORDS`) no longer counts as evidence for the flag. BM25 ranking, top-1 and recall@3 are unchanged by this. The fix was checked on the dev set only.
- Gate scores after the refresh (before: 0.5.0 index). Held-out independent set, 47 queries: top-1 85.1% (87.2%), recall@3 72.3% (74.5%), no-match 0%, mean 439 bytes. That is one query lower, just above the 85% / 72% floors. Losses: "Browserbase alternative that can also be self-hosted" now picks `deploy-website`, because new catalog tools (Propr, HOL Guard) carry graph edges to that task. "Firecrawl alternative for crawling a site into RAG text" now picks `extract-pdf-text`, with `crawl-website` third. One gain: "hotel rates and availability API for a booking app" now picks `find-hotel`. Original 22-query set: top-1 81.8%, recall@3 66.7% (unchanged), and 1 of 18 correct top-1 cards now carries the flag (0 before). Negatives, share left as an unflagged card: dev 10% (10%), held-out 15% (20%). `evals/route_heldout.mjs` (task matcher, index not used) is unchanged: plain 27/78 first and 65/78 in the first 3, indirect 6/78 and 35/78. No alias was added or tuned.
- Known gap: `tasks.json` is still the 2026-12-01 snapshot. It has 78 tasks: 77 with live pages plus the bundled-only `get-stock-quote`. The live `/task.md` now lists 81 tasks, and four of them are not in the skill: `check-agent-readiness`, `find-library-docs`, `manage-store-catalog` and `manage-website-content`. They are left for a later release that adds them with labels and held-out cases.
- Optional Python client (#39). The `agentready-tools-client` package in `packages/agentready-tools-client` (import `agentready_tools`) gives typed catalog search and tool lookup, with optional Exa and LangChain examples. It is versioned on its own (now `0.1.0a8`, #51) and is separate from the Navigator skill and from `agentready_gateway`.
- AgentReady CLI (#44). The same package installs an `agentready-tools` command (renamed from `agentready` in #51, because an unrelated PyPI package also installs `agentready`; `python -m agentready_tools` also works), with PowerShell and Bash quickstarts in `packages/agentready-tools-client/CLI.md` and a Windows and Linux smoke workflow (`python-cli-smoke.yml`).
- Opt-in Trusted Publishing to PyPI (#48). `publish-pypi.yml` is a manual workflow: it verifies the build, and it publishes only when someone sets `publish_to_pypi` and the exact `expected_version`, from `main`. This release does not publish anything.
- User-Agent is now `AgentReadyNavigator/0.5.1`.

## 0.5.0 (2026-12-02)

Released from PR #36, which includes the `--find` v2 work from PR #31. Version 0.4.14 was never released and is skipped.

- Task list first. `SKILL.md` step 0 now shows the agent the full list of tasks (`id` and label), generated from `tasks.json` by `scripts/build_task_index.py`, and the agent picks the task by meaning, then runs `get-route.mjs <task-id>`. `--find` is the fallback and returns candidates to choose from. "Do not invent an ID" stays. A test fails if the list is stale. Some easily confused tasks carry an optional `hint`. A held-out set (`evals/route-heldout.json`, `evals/route_heldout.mjs`) measures routing without alias tuning. This adds about 1,070 tokens to `SKILL.md` per activation; no token or cost saving is claimed.
- Python helper fixes (#34). `agentready_gateway` now reads the aliases in `tasks.json` as well as its built-in map, and no longer crashes on bundled-only tasks such as `get-stock-quote` (it falls back to `bundled_path`).
- Wider description (960 of 1,024 characters). The skill now also covers everyday requests that need live external data, and "When not to use" excludes requests the model can answer from its own knowledge or from text the user gave. Trigger test as measured in #36, 59 requests from the skill list alone: everyday requests fired 14/16 (Opus) and 15/16 (Haiku), against 0/16 with the old description; developer requests fired 11/15 for both, against 9/15; fired when it should not: 0/24 (Opus) and 5/24 (Haiku), against 0/24 and 4/24. Haiku's false fires are token and OAuth near misses plus one GitHub connector request. Four developer requests are missed under both descriptions. These are small samples we wrote ourselves.
- "No key, no signup" rule. When the agent is getting something done for the user now rather than writing code, `SKILL.md` takes the first Start here option marked No key or Browser, or says there is none and uses the agent's own web search or connected tools. In a Haiku test on 8 requests, everyday hotel, flight and restaurant requests moved from options that need keys or accounts to browser options; developer requests were unchanged. `evals/trigger-evals.json` relabels "ETH crypto token price" as a positive.
- `--find` v2, a productionization of arm D from the graph-query experiment (PR #29). BM25 over tool names, slugs and descriptions is fused with the existing task matcher by reciprocal rank fusion (k=60). Property words ("free", "keyless") are small score boosts; "mcp" is never a hard filter, so "semantic scholar mcp" still returns Semantic Scholar. When no task matches, the task comes from the edges of the top tools. Ties between the two rankers go to the task matcher, so an alias hit is not overruled by the alphabet.
- Output is a card of about 500 bytes: `task`, two `alternates`, five `tools`. It no longer fetches the task page in the same call; run `get-route.mjs <task.id>` for the Start here block.
- `--find-debug` prints the same card plus matcher scores, the BM25 top tools, the fused task order and the property hints. `--find-legacy` runs the 0.4.13 ranker unchanged (page fetch, `match: "find"|"near"`, notes, `--include-leads`).
- `references/route-index.json` is generated by `scripts/build-route-index.mjs` from live `tools.json`, `graph.json` and the task pages, plus the curated `scripts/route-index-inputs.json` (lead-tool edges and checked free-tier and auth labels that the public files do not carry). CI (`.github/workflows/route-index.yml`) rebuilds it from the live site and runs the held-out gates against it. If the file is missing or invalid, `--find` falls back to the 0.4.13 ranker and says so in `find_note`.
- Regression tests: both fixture sets, copied verbatim, with floors under the measured scores. Original 22-query set (PR #29): v2 top-1 81.8%, recall@3 66.7%, no-match 0%, mean 441 bytes, against 81.8%, 50.0%, 18.2% and 3,814 bytes for 0.4.13. Independent 47-query set (PR #30): v2 top-1 87.2%, recall@3 74.5%, no-match 0%, mean 436 bytes, against 38.3%, 38.3%, 61.7% and 2,782 bytes. These are convenience-sample scores, not estimates of real query frequency. Known misses stay in the fixtures, for example "scan a website" now picks `summarize-webpage` (alternate `crawl-website`) where 0.4.13 returned a near match for `crawl-website`.
- Low-confidence flag (issue #32). A hard floor that returned no card on weak evidence cost 6.3 points of held-out top-1, so it was dropped. `--find` always returns the best card, exactly as before, top-1 and recall@3 unchanged. When the evidence is weak the card adds `low_confidence: true` and a one-line `hint` ("weak match: check alternates or run search.mjs"), and stays at about 500 bytes. Exit code stays 0; there is no `no_confident_match` status. Evidence is strong when the task matcher scored an alias, phrase or brand hit (400+), when the query names a catalogued tool, or when one of the top five BM25 tools matches at least two informative query words (idf 2.5+). `--find-debug` shows the signals under `debug.confidence`. `--find-legacy` is unchanged.
- Flag behaviour, tuned on dev only (expected set plus `negatives-dev.json`), not re-tuned on held-out. Cost, share of correct top-1 results that carry the flag: original 22 queries 0%, independent 47 queries 7.3% (3 of 41). Benefit, share of out-of-catalog negatives flagged: dev 65%, held-out 65%; another 25% (dev) and 15% (held-out) get no card at all (`unavailable`), and 10% (dev) and 20% (held-out) still look confident. Positives: original 22 top-1 81.8%, recall@3 66.7%; independent 47 top-1 87.2%, recall@3 74.5%, no-match 0%. The negative labels are our own judgment ("find a plumber near me" is arguably a local business query). Convenience samples, not frequency estimates.
- New aliases: `deploy-website` ("host a static site", "static site hosting", "deploy a static site", "host a website") and `automate-a-workflow` ("run a scheduled job", "cron job"). The first 0.5.0 draft listed both as gaps. Search infrastructure is still not covered and needs catalog evidence, not an alias.
- User-Agent is now `AgentReadyNavigator/0.5.0`.

## 0.4.13 (2026-12-01)

- `--find` aliases from Cursor's v0.4.12 run, each with a regression test on the exact phrase: "semantic scholar mcp", "semanticscholar python", "search arxiv preprints", "arxiv papers" and "research papers" go to `find-research-paper` as alias hits (`match: "find"`). "paper trading" goes to `check-brokerage-account`. "figma components" goes to `find-design-assets`. "connect a bank account" and "plaid bank accounts" go to `read-bank-data`, whose live page already lists Plaid, Teller and Stripe Financial Connections for connecting to bank accounts, so no new bank task was added.
- "scan a website" returns `match: "near"` for `crawl-website` with a hint that "scan" may also mean a readiness check. It is not routed to `extract-pdf-text`; "scan a PDF" still is.
- Brands: tasks.json tasks may carry a `brands` list. A brand matches a task (score below any alias hit) only when exactly one task lists it, so a brand shared by two tasks, such as GoCardless, decides nothing. The lists are curated, not generated from the hub graph, because graph edges are noisy (for example the find-research-paper node links SerpApi, Ahrefs Scraper and Similarweb Scraper).
- Dated notes: tasks.json tasks may carry `notes`. When a `--find` query names the vendor, the result gets a `notes` array. The first one: the Semantic Scholar Academic Graph API is a REST API. Source https://www.semanticscholar.org/product/api (it calls it "the Semantic Scholar REST API" and does not mention an MCP server), checked 2026-12-01.
- User-Agent is now `AgentReadyNavigator/0.4.13`.

## 0.4.12 (2026-12-01)

- New task `get-stock-quote` ("Get a stock quote or market data"). `--find "look up a stock price"`, "stock quote", "share price", "ticker price" and "stock market data" now land on it. The 0.4.11 no-task entry for stock quotes is removed. "stock trading api" still goes to `check-brokerage-account`.
- The task has no live AgentReady page yet, so it ships a bundled Start here at `references/local-tasks/get-stock-quote.md` (tasks.json marks it `bundled_only`). `get-route.mjs` and `search.mjs --free-tier` use the live `/task/get-stock-quote.md` when it exists and fall back to the bundled page on 404, 5xx or a network error. Claims on it (Alpha Vantage free key, 25 requests per day; Marketstack free plan, 100 requests per month) are quoted from the vendor pages read on 2026-12-01 and no call was run. The Python CLI returns `bundled_path` instead of a live URL for this task.
- Matching: light stemming (assets/asset, prices/price), more aliases ("analyze website usage", "website usage", "crypto prices and onchain data", "crypto market data"), and a near-match fallback. When no alias hits, a unique task whose single field shares at least two whole words (with a few synonyms such as usage/traffic) is returned with `match: "near"` and a hint to confirm it. Regression tests cover the four Cursor phrases and keep the 0.4.11 negatives ("payment gateway", "stock trading api" and others).
- Hub PR #813 (Start here for create-image, check-brokerage-account, find-design-assets) needs no skill change: the skill computes `operational_guidance` or `discovery_leads_only` from the page it fetches, and nothing hardcodes those tasks.
- User-Agent is now `AgentReadyNavigator/0.4.12`.

## 0.4.11 (2026-12-01)

- `--find` aliases from Cursor's runs: "crypto prices" and "onchain data" (`find-crypto-data`), "venture investment" (`research-startups`), "product usage" and "product analytics" (`analyze-website-traffic`), "design asset" (`find-design-assets`). Regression tests check that "payment gateway", "stock trading api" and similar queries are not taken over.
- `--find "look up a stock price"` (and stock or share quote wording) now returns `no_task_match` with a hint that no stock-quote task exists and `check-brokerage-account` is the closest, instead of unrelated "look up" suggestions.
- `search.mjs` now also leads with the matched task's Start here sources when `--free-tier` is not set (not with `--mcp`). A "product analytics" search now lists PostHog and Mixpanel first. If the task page cannot be read, the catalog rows are returned unchanged.
- `search.mjs --free-tier` with no result and no free Start here source now says why: the note names the matched task, states that nothing qualifies as free, and `task_candidates` lists that task's catalog tools without any free-tier claim. This covers "image generation api" and "venture capital research".
- User-Agent is now `AgentReadyNavigator/0.4.11`.

## 0.4.10 (2026-12-01)

- `search.mjs --free-tier` uses the same Start here fallback for a "bank accounting api" query, which maps to `read-bank-data`. A regression test covers the path. The live task page still has no Start here block: the catalog has no verified access facts for a bank-connection tool and an accounting tool, so none was added.
- `--find` aliases for "bank accounting api" and "bank accounting" (`read-bank-data`).
- User-Agent is now `AgentReadyNavigator/0.4.10`.



## 0.4.9 (2026-12-01)

- `search.mjs --free-tier` still filters the catalog to tools with a noted free plan. When the query maps to a task, it also fetches that task page and lists official free, no-key or self-hosted Start here sources first, including off-catalog official links. This covers a health query that ranked a paid literature assistant first, and an "llm gateway" query that returned no catalog hits.
- `--find` aliases for drug labels and clinical trials (`look-up-health-information`), and for LLM gateway or router wording (`call-llm`). Bare "gateway" and "router" map only as exact queries, so "payment gateway" and "wifi router" are not stolen.
- User-Agent is now `AgentReadyNavigator/0.4.9`.


## 0.4.8 (2026-12-01)

- `--find` aliases for scanned PDFs, OCR, image to text and PDF text (`extract-pdf-text`). A small exact-query synonym table maps the whole query "scan" to that task without letting "scan a website" hitch a ride on the includes() alias path.
- `search.mjs --mcp` still filters to MCP tools, and now notes that a local or no-MCP option may still be the first path. For browser automation it points at `get-route.mjs --find "browser automation"`, which leads with a local browser.
- `no_task_match` always returns nearest task suggestions. When typo distance is too far, it fills in token-overlap neighbors so a miss is not a silent empty list.
- `--find` aliases for traffic funnel and conversion funnel (`analyze-website-traffic`), the existing PostHog, Mixpanel and Amplitude route. No new providers.
- User-Agent is now `AgentReadyNavigator/0.4.8`.


## 0.4.7 (2026-12-01)

- `--find` aliases for Playwright and hosted or remote browser (`browse-website`), PDF tables (`extract-pdf-text`), currency codes and USD to ILS (`convert-currency`), OAuth, login and auth (`manage-identity-access`), and a `crawl-website` row copied from the live task page.
- `suggestTaskIds` only counts an edit distance that is small relative to the input length, so short inputs such as "OAuth" no longer suggest `delegate-to-agent` or `generate-speech`.
- User-Agent is now `AgentReadyNavigator/0.4.7` (it was `AgentReadyNavigator/0.3` through 0.4.5, and `/0.4.6` on main between 0.4.6 and this release).
- README: `-a claude-code` and `-a antigravity` install flags, the uninstall command, and Antigravity in the supported agents.
- Bundled `tasks.json` refreshed from production `/task.md` (snapshot 2026-12-01, 77 tasks), including `crawl-website`, `create-animated-video`, `create-presentation`, `find-learning-resources`, `find-parking`, `generate-video`, `trace-llm-app`, `improve-agent-harness` and `deploy-website`. The `--find` aliases from the previous change are kept even where the live "Also asked as" line lacks them.
- `improve-agent-harness` carries 14 aliases for coding-agent setup wording. No matcher change. Tests cover 14 alias hits and 14 negatives (OAuth or API token, dog or horse harness, test harness, git hooks, webhook) that must not fetch the harness page.
- The `trace-llm-app` `--find` test is enabled.
- Trigger evals: 5 new should-trigger and 12 new should-not-trigger queries.
- README: the savings sentence now says the paths are modeled, not a live agent run. Numbers unchanged.

## 0.4.6 (2026-11-30)

- `get-route.mjs --find` aliases from the 0.4.5 dogfood runs: `query-database` matches hosted Postgres and serverless-database wording; `store-agent-memory` matches "vector store" and "store embeddings".
- Bundled `tasks.json` now includes the live `send-email-api` page, with aliases for "transactional email", "send email api", "password reset email" and "welcome email".
- `accept-payment` aliases now match "take payments", "accept payments", "merchant of record" and "customer payment".
- `trace-llm-app` is not in this inventory yet: that task page is not live on production (it rides the 10:00 Israel window on 1 December). The official-skill evidence table requested in issue #16 is still deferred.


## 0.4.5 (2026-11-30)

- SKILL.md: if an official vendor skill covers the provider just chosen, return that handoff (publisher, source URL, license only if a LICENSE file exists, and the checked date) and stop. Do not auto-install the skill, and do not copy the vendor's how-to.

## 0.4.4 (2026-11-30)

- SKILL.md description and triggers rewritten for coding-agent service choice: an LLM provider or gateway, auth/OAuth, payments, transactional email, database or vector store, file storage, hosted browser, scraping or search API, observability, deploy or hosting, or an MCP server. The skill returns the checked official endpoint, auth method, free tier and rate limits from the catalog in 1 to 3 calls.
- New "When not to use" section: local libraries, SDKs or CLIs you install and run yourself (Remotion, ffmpeg, Manim), edits inside the current repo, or an already-connected tool that already does the job.
- The find-learning-resources `--find` route is deferred to 0.4.5 until that task page is live.

## 0.4.3 (2026-11-30)

- Failure tagging: `references/validation.md` maps observed failures and route gaps to AgentReady spec v2.0.1 requirement IDs (`AR-FIND-01` blocked or challenged, `AR-READ-01` JavaScript-only content, `AR-READ-02` soft 404, `AR-READ-11` pricing not readable, `AR-ACT-01` agent-unusable auth, `AR-ACT-02` no API description, `AR-ACT-10` no MCP server or CLI). SKILL.md asks for the tag next to the route state. A 429 with `Retry-After` is not tagged.
- `get-route.mjs` adds `ar_id: "AR-FIND-01"` to its result on a 401 or 403.
- README opening rewritten: what it is, who it is for, the install one-liner and https://agentready-tools.com/navigator on the first screen.

## 0.4.2 (2026-11-30)

- SKILL.md now inlines the validation labels (Fits, Uncertain, Excluded, and after acting: documented route, attempted, verified, partial, or failed) so a first lookup does not need a second read of `references/validation.md`.
- One-line note that keyless `/do/<name>.json`, `/do/<name>.md` and `/do/<name>` are the same action. The weather row in `surfaces.md` now matches the live endpoint and the task page: a 4-day min/max table, not a 3-day forecast. Rate limits for those actions are still not documented, so they are not claimed.


## 0.4.1 (2026-11-30)

- `get-route.mjs --find "<generic intent>"` matches a free-text phrase offline against `tasks.json` IDs, labels and aliases, fetches the top match's Start here block in one call, and lists up to three alternate task IDs. The Skill's first step is this one call, not a grep plus a second get-route.
- `--find` stays local (no new dependencies). `search.mjs` is unchanged and remains the live catalog fallback when no task matches.


## 0.4.0 (2026-11-30)

- `get-route.mjs` resolves aliases from the bundled `tasks.json` (including hyphen/underscore variants) and, on a miss, suggests the nearest task IDs. The Skill now says to grep or search `tasks.json` rather than guess an ID.
- Refreshed the bundled `tasks.json` from production (`https://agentready-tools.com/task.md`, 2026-11-30), including `track-issues`, `generate-speech` and `synthesize-research`, plus official synonyms as aliases. The three keyless actions are unchanged.
- Internal dogfood and harness runs may set `AGENTREADY_NAVIGATOR_INTERNAL=1` to send `AgentReadyNavigator/0.3 (internal)`. Real user installs keep `AgentReadyNavigator/0.3`.

## 0.3.0 (2026-11-29)

- Rewrote `SKILL.md` around a trigger-first description and a four-rung ladder (connected tool, keyless action, task page, filtered search, one verify hop) with a three-request budget and a fixed output shape. Body went from 6.9 KB to 4.8 KB; detail moved to `references/surfaces.md`, `references/validation.md` and `references/examples.md`.
- Added `keyless_action` URLs for parcel, weather and currency to `tasks.json`, and `deployment` to every decision-card candidate.
- Added explicit negation and hard-constraint parsing (local only, no key, free, MCP) to the optional CLI. Card candidates are now judged fits, uncertain or excluded. The first-use probe goes from 7/10 to 10/10 without changing its cases.
- Added `scripts/search.mjs`, a compact catalog search helper that refuses private-looking input.
- One User-Agent everywhere: `AgentReadyNavigator/0.3`.
- Added a 28-task benchmark from real AgentReady demand with a $0 harness, and a 20-query trigger eval set.

## 0.2.x rename

- Renamed the public product and canonical Skill from AgentReady Gateway to AgentReady Navigator (`skills/agentready-navigator`, Skill id `agentready-navigator`).
- Kept the optional Python module name `agentready_gateway`, and added `python3 -m agentready_navigator` as a thin alias.
- Left HTTP User-Agent strings unchanged (`AgentReadyGateway/0.2` in the Node helper; `AgentReadyGateway/0.1` in the Python live route command).
- Added Node mock-fetch tests for the optional retrieval helper, and brought the first-use offline probe forward from the stale draft in PR #3.
- This is a rename in the existing 0.2.0 tree, not a verified install or efficacy release.
