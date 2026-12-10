# AgentReady Tools Node client (draft)

A small, read-only Node.js 22+ ESM client for the AgentReady catalog. It is
independent of the Navigator skill, Python package, and MCP server. No runtime
dependencies, account key, or model key is needed. This alpha has **not been
published**. The package name `@agentready-tools/client` is proposed and its
scope availability and ownership have not been confirmed. The manifest is
marked private to prevent an accidental publication.

## Install a verified local archive

```sh
npm install --ignore-scripts ./agentready-tools-client-0.1.0-alpha.1.tgz
```

```ts
import { searchCatalog } from '@agentready-tools/client';

const result = await searchCatalog({query: 'PDF table extraction API', limit: 3});
console.log(result.tools.map(({name, source}) => ({name, source})));
```

Queries go to the public AgentReady search API. Keep credentials and other
sensitive information out of queries. Result links point to AgentReady
catalog entries, not verified supplier endpoints; the client does not run
any suggested tool. A successful no-match response has `count: 0`.
Input errors are `TypeError`; request and response errors have an
`AgentReadySearchError.code`. The client does not retry.

Use the [TypeScript quickstart](https://github.com/agentready-tools/agentready-navigator/issues/41)
for one framework-specific example. The SDK itself does not require or
register an AI SDK tool.

## Build and test

```sh
npm ci --ignore-scripts
npm run check
npm test
npm pack --ignore-scripts
```

Tests inject a fake fetch and do not contact AgentReady, a model provider,
or a supplier. Package release requires independent review, an approved
scope and registry account, and explicit publication approval. Remove the
private guard only in the approved release change.
