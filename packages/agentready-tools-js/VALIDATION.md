# Local pack verification

Node 24.22.3, npm 11.21.3, TypeScript 5.9.3. The package runtime has zero dependencies. No CLI/browser/package credentials or AgentReady API requests were used. Only the TypeScript development dependency was downloaded before network isolation.

```sh
npm ci --ignore-scripts --no-audit --no-fund
npm run check
unshare -rn npm test
unshare -rn npm pack --ignore-scripts --offline --json
```

Executed 6/6 fixture cases: fixed GET origin, result normalization and canonical links, legitimate zero, input validation, distinct request/HTTP/response errors, malformed/inconsistent/oversized/unsafe response cases, and pre-abort.

Then, in a new temporary package directory with `"type":"module"` and `"private":true`, ran `unshare -rn npm install --ignore-scripts --offline --no-audit --no-fund <absolute-archive-path>`. A strict NodeNext TypeScript consumer imported all public types and exports from the actual installation. A separate network-isolated ESM program imported from the actual installation and asserted mocked positive results, valid zero and typed HTTP 503.

Local archive SHA-256: `468fc39c65c7a70259a9ab177c2487aa6b2a16ed55c69071f311b7fe79421dfc`. Exact tarball entry whitelist: `package/LICENSE`, `package/README.md`, `package/package.json`, `package/dist/index.d.ts`, `package/dist/index.js`. No source tests, lock, local files or credentials are shipped. This is not a claim that a fresh pack's byte digest necessarily matches the recorded archive.

The proposed distribution name/namespace is unverified and the manifest is private. This was not published, merged or uploaded. Approval, known account/namespace ownership, a release configuration review, and an independently reviewed new pack + clean installed smoke all precede release. Do not describe the Python/CLI work or the separate TypeScript framework example as included in the npm archive.

Copy `test/fixtures/packed/{smoke.mjs,types.mts}` into the new consumer directory before using `node smoke.mjs` and the source checkout compiler: `node <source>/node_modules/typescript/bin/tsc --noEmit --module NodeNext --target ES2023 --strict types.mts`.
