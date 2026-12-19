# Contributing

Thanks for helping. Navigator is early, and the most useful thing you can do right now is use it on a real task and tell us what happened. It is created and maintained by [Moshe Uziel](https://mosheuziel.com) ([@mosheuzi](https://github.com/mosheuzi)).

Never include customer data, secrets, private logs or raw user prompts in an issue or pull request.

## Report "my agent found no tool for X"

Open a [missing task](https://github.com/agentready-tools/agentready-navigator/issues/new?template=missing-task.md) issue with:

- what the agent was trying to do, in generic words (for example "send a password reset email from a Node app")
- the phrase it searched with, if you can see it (`get-route.mjs --find "..."` or `search.mjs "..."`)
- what came back (`no_task_match`, an empty list, or a route for something else)
- the service you ended up using, if any, with its official docs link

If Navigator returned a route but it was wrong or stale, use the [wrong route](https://github.com/agentready-tools/agentready-navigator/issues/new?template=wrong-route.md) template. For crashes and broken scripts, use the [bug](https://github.com/agentready-tools/agentready-navigator/issues/new?template=bug.md) template. General impressions are welcome in the [early testers thread](https://github.com/agentready-tools/agentready-navigator/issues/2).

## Add a task alias or route

The task inventory lives in [`skills/agentready-navigator/references/tasks.json`](skills/agentready-navigator/references/tasks.json). Each task has an `id`, a `label` and a list of `aliases`:

```json
{
  "id": "book-restaurant",
  "label": "Find or book a restaurant",
  "aliases": ["restaurant reservation", "dinner booking"]
}
```

1. If your agent's wording missed an existing task, add the phrase it used to that task's `aliases`. Keep aliases short and generic.
2. Add an offline regression test for the phrase in `tests/test_get_route.mjs`, next to the existing alias cases.
3. Only point an alias at a task whose page is already live at `https://agentready-tools.com/task/<id>.md`. A brand new task needs its page on AgentReady Tools first, so open a missing task issue instead and we will add it there.
4. Prefer a conservative fallback over an incorrect deep link.

Curated decision cards live in `references/playbooks.json`. Every candidate needs an official source link and a checked date. Do not add pricing or limits you have not checked.

## Run the tests

```sh
python3 -m unittest discover -s tests -v
node --test tests/test_get_route.mjs tests/test_search.mjs
python3 scripts/check_first_use.py --repo .
```

CI makes no live network requests, so tests must stay offline. The first-use probe documents known keyword-CLI limitations; do not weaken those cases just to make the probe green, and do not treat the CLI as a semantic classifier.

## Refresh the route index

CI validates the checked-in index offline; it does not enumerate the public catalog. Maintainers can rebuild with complete, matching local snapshots from an authorized source:

```sh
node scripts/build-route-index.mjs --tools /path/to/catalog-snapshot.json --graph /path/to/graph-snapshot.json --task-dir /path/to/task-pages
node --test tests/test_find_v2.mjs
```

The tools snapshot is an unpaginated JSON object containing a `tools` array. The graph snapshot contains `edges`. Do not use individual public catalog pages as snapshots. Keep the checked-in index until complete inputs and passing tests are available.

## Ground rules

- The canonical Skill id and folder are `agentready-navigator`. The Python module name `agentready_gateway` is a compatibility path; do not add a second implementation.
- Keep the task index as the source of truth.
- No invented capabilities, automated external actions or hidden tracking.
- No paid ranking, and no artificial stars or install activity.
- Pull requests are reviewed by the maintainer before merging or publishing.
