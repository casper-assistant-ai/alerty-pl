# Improvements backlog

The issue-worker takes the first open item when no issue or dev-task waits,
at most one improvement PR a day, and deletes the item in that PR: git keeps the history, and every
agent that reads this file pays for each line of it. The process-retro adds items here when the list
runs short, each under 700 characters. Every item is product work: tests, reliability or simpler
upkeep, never a report.

## Tests
- `docs/common.js` — `hourBins()` and the analytics hour chart bucket alerts in Europe/Warsaw whatever the visitor's clock (the caption says «Polish time»): a node test in `tests/common.test.mjs` that bins a fixed alert at a known instant into the Warsaw hour. Check: `node --test tests/common.test.mjs`.
- `docs/common.js` — `nearestPoints()` and `km()` (the shelters nearest search): a node test in `tests/shelters.test.mjs` with a stub cell index that asserts the nearest known point and its haversine distance. Check: `node --test tests/shelters.test.mjs`.

## Simpler upkeep
- The `scripts/rcb.py` split of the longest function into named steps is dropped (2026-11-29): with no change in output it is behaviour-free churn too, the cause of PR #23's rejection, and a split that changes anything reaches the live alerts within minutes.
### WORKFLOW_DEPLOY_KEY rotation policy (documented 2026-12-19)

The `WORKFLOW_DEPLOY_KEY` deploy key (a GitHub repository secret with write access) is used by the
`prepare`/`land` jobs of `workflow-maintainer.yml` and the `push`/`land` jobs of `toolchain.yml` to
push workflow changes. Lifecycle:

1. Cadence — rotate every 90 days, or immediately after any suspected exposure of the secret or of
   the temporary SSH file written during a run.
2. Generation — add a new deploy key with write access in repository settings, update the
   `WORKFLOW_DEPLOY_KEY` secret, then verify both workflows land a test change.
3. Revocation — delete the old deploy key from repository settings only after the new key has landed
   a change in both workflows.
4. Push check — a script (in `scripts/toolchain.py` or a new script) verifies the key works, e.g.
   `git ls-remote git@github.com:casper-assistant-ai/alerty-pl.git` with the key; run it as a dry-run
   in the `build` job of `toolchain.yml` (which runs without the key) or as a periodic workflow.
   Wiring the check into a workflow is a `workflow-change` issue: agents may not change
   `.github/workflows/`.

How to check: the policy text exists in this file, and a manual rotation following it succeeds.

## Reliability
- [ ] (2026-12-07, ledger `process/failure-patterns.md`, the row `safe-outputs (a fix that landed as a review PR beside the branch)`) `scripts/agent_failures.py`: the report lists the open issues labelled `workflow-change` too, with the Workflow maintainer's verdict on each. `fetch()` lists `issues?state=open&labels=agentic-workflows` only, so a workflow-change issue of the issue-worker (its `create-issue` allows `workflow-change` and `dev-task` alone) is never in the report: #374, the patch for `pr-fixer.md`, was refused by the maintainer at 20:55 UTC on 2026-12-06, and the doctor's run of 22:55 UTC (47713065219) wrote that it waits for the PR reviewer. List the issues labelled `workflow-change` as well (each once), and when one carries a comment with the maintainer's hidden marker (`<!-- workflow-maintainer: issue=N body=… result=failed -->`, `handled()` of `scripts/workflow_change.py`), say in its line «not applied by the maintainer», since the doctor's prompt makes it file that patch anew. Test in `tests/test_agent_failures.py`: an issue labelled `workflow-change` alone is in the list, and one with the marker reads `not applied`. Check with `python3 -I -m unittest discover -s tests -p test_agent_failures.py`, then a live `python3 -I scripts/agent_failures.py --days 7` whose list names #374 as not applied. Number to move: refused patches a doctor run reads without correcting, 1 (2026-12-06), to 0.
- [ ] (2026-12-07) `scripts/security_alerts.py`: `request()` asks a refused read again. It is the third script a first step runs (`security-fixer.md`, «List the open alerts», `collect`) and the only one with one try: an `HTTPError` ends in `ApiError`, a timeout or a lost connection in a traceback; `scripts/agent_failures.py` (PR #350) and `scripts/retro.py` (PR #378) ask again since. Ask a GET that fails with an HTTP 5xx, a timeout or a connection error again, three times, 5, 15 and 30 s apart (the `RETRIES` of the two), a POST not. Test in `tests/test_security_alerts.py`: a `urlopen` that raises `HTTPError` 502 twice and answers on the third call gives the answer, and one that raises it four times ends in an `ApiError` that names the status. Check with `python3 -I -m unittest discover -s tests -p test_security_alerts.py`. Number to move: security-fixer runs dead in «List the open alerts» on a refused call, 0 of 8 (7 days to 2026-12-08), stays 0.
- [ ] `scripts/agent_failures.py`: sign a run by its failed step before its log. (e) A run whose only failed step is `safe_outputs` is `safe-outputs` whatever its log quotes (issue-worker 45694892006 on 2026-11-25 read `provider-overload` with a green agent job, because `signal_lines` keeps the `API Error:` text the agent quoted from `AGENTS.md`, which matches the quota line since the item above). Test in `tests/test_agent_failures.py`: a `safe_outputs` step with a quoted 429 line reads `safe-outputs`. This item was in PR #199 and PR #228, both shut for other causes: write the PR body in your own words and search it for a closing keyword before the number of an `agent-health` or `workflow-change` issue before the PR goes out.

## Lessons from given-up issues
The process-retro writes one line here for each issue the issue-worker gave up on (label `agent-gave-up`)
that it did not split into smaller issues: what failed and what the next attempt does instead. The
issue-worker reads this before it works any issue. At most 10 lines, newest first.
- #73 FIRMS fires from GIBS WMTS: PRs #74 and #76 were closed by the gate's live parse of gov.pl (the runners had no route to it, 22:57 to 06:25 UTC on 2026-11-23/24) and never judged, and a second issue-worker run opened #76 while the first had decided to hold -> while the last Update data run fails on `fetch failed`, hold the next PR and say so on the issue. The retry (#94, 2026-11-24) then shipped a WMTS tile URL nobody had fetched: the agent sandbox has no route to GIBS, and live it served no fires until #106 took WMS back (the failure note stays) -> do not move the fires to WMTS again, and ship no external URL that was not first fetched from an ordinary connection; the Site check is the first visitor.
