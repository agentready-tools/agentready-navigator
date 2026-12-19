# README demo

`navigator-demo.gif` (about 14 seconds) shows two real Navigator 0.5.1 commands and their real output for the request "add transactional email to a Node app":

1. `get-route.mjs --find "transactional email"` picks the task `send-email-api` and lists candidate tools.
2. `get-route.mjs send-email-api` returns the Start here block. The `grep` on screen pulls five lines from it: the first option (Resend), its free plan, endpoint, auth header and official source.

The GIF is drawn by `render.py`, which runs both commands, captures their output and draws the terminal frames. No line of output is typed by hand.

## How it was recorded

The recording environment could not reach agentready-tools.com, so the catalog was served from a local checkout of the site repository (`agentready-tools-hub`, master on 2026-12-19). `local-catalog.mjs` is loaded with `NODE_OPTIONS=--import` and answers Navigator's requests to `https://agentready-tools.com/<path>` from those files. Navigator's own code is unchanged. The `source` URL Navigator prints is the production URL it asked for; the bytes came from the checkout of the same catalog files.

To re-record against the live site, run `python3 docs/demo/render.py out.gif` without `AR_LOCAL_ROOT`. To record offline, set `AR_LOCAL_ROOT` to a checkout of the site repository. Needs Node 18+, jq and Pillow.
