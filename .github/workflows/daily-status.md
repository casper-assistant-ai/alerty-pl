---
description: |
  Daily health report of the alerty-pl service and its agent team: data freshness,
  alerts parsed, regions unmatched, agent PRs merged or stuck, failures. One issue,
  replacing yesterday's.
on:
  schedule:
    - cron: "5 10 * * *"
  workflow_dispatch:
permissions:
  contents: read
  actions: read
  issues: read
  pull-requests: read
strict: true
engine:
  id: pi
  # NVIDIA NIM's free endpoints (the owner's choice of 2026-12-13, after the z.ai coding plan ended):
  # Kimi K3.1 Pro first, then GLM-5.3-Flash and Nemotron 3 Ultra on the same endpoint. AWF moves to
  # the next model on a 5xx, a timeout or an unavailable model; a 429 (NIM's per-minute limit) does
  # not switch models.
  model: openai/moonshotai/kimi-k3.1-pro
  model-provider: openai
  fallback-models: [openai/z-ai/glm-5.3-flash, openai/nvidia/nemotron-3-ultra-550b-a55b]
  env:
    OPENAI_BASE_URL: https://integrate.api.nvidia.com/v1
    OPENAI_API_KEY: ${{ secrets.NVIDIA_API_KEY }}
    CODEX_API_KEY: ${{ secrets.NVIDIA_API_KEY }}
  # NIM serves Chat Completions; Pi's openai route would use the Responses API.
  config: |
    {"model": {"api": "openai-completions"}}
imports:
  - shared/nim.md
network: defaults
steps:
  - name: List the issues the agents gave up on
    env:
      GH_TOKEN: ${{ github.token }}
    run: |
      mkdir -p /tmp/gh-aw/agent
      python3 -I scripts/retro.py gave-up --days 1 --out /tmp/gh-aw/agent/gave-up.json --md /tmp/gh-aw/agent/gave-up.md
tools:
  bash: ["cat:*", "jq:*", "ls:*", "head:*", "tail:*", "grep:*", "wc:*", "date:*"]
  github:
    toolsets: [default, actions]
safe-outputs:
  create-issue:
    title-prefix: "[daily-status] "
    labels: [agent, report]
    max: 1
    close-older-issues: true
    expires: 3d
  noop:
    report-as-issue: false
  # One self-closing issue per workflow comes from agent-health.yml instead of an issue per failure.
  report-failure-as-issue: false
  # Detector failures stay in the run diagnostics; no ever-growing «[aw] Detection Runs» tracker.
  threat-detection:
    report-as-issue: false
    # The detector runs on NIM too; gh-aw v1.4.8 would pick Codex on api.openai.com for Pi.
    engine:
      id: pi
      model: openai/moonshotai/kimi-k3.1-pro
      model-provider: openai
      env:
        OPENAI_BASE_URL: https://integrate.api.nvidia.com/v1
        OPENAI_API_KEY: ${{ secrets.NVIDIA_API_KEY }}
        CODEX_API_KEY: ${{ secrets.NVIDIA_API_KEY }}
        COPILOT_PROVIDER_API_KEY: ${{ secrets.NVIDIA_API_KEY }}
timeout-minutes: 30
---

# Daily status

Read the Process block in `AGENTS.md` first: it says what the team needs from you this week.

Write a short status report for the last 24 hours (UTC) of this repository.

- **Service:** `docs/data/meta.json` (`checked_at`, `count`, `active`); count of failed and
  successful runs of "Update data"; whether the last run is older than 30 minutes.
- **Data:** alerts added in the last 24 h by category (from `docs/data/alerts.json`),
  and the items in `docs/data/unmatched.json`.
- **Agent team:** PRs opened, merged and still open by each agent (title prefixes
  `[parser-doctor]`, `[region-keeper]`, `[test-improver]`, `[docs-keeper]`), issues by
  `[ci-doctor]` and `[triage]`, and agent PRs the gate closed without merging (with the reason).
- **Needs a human look** (step 3 of the give-up ladder): the issues the issue-worker gave up on in the
  last 24 hours (label `agent-gave-up`), read from `/tmp/gh-aw/agent/gave-up.md`, each as `#N title`
  with a link and its «Needs:» line from the closing comment. These are the only items of this
  report that ask for a human; everything else here is information. Write «Nothing needs a human
  look» when the list is empty.
- **Next:** at most three things the agents should do next.

Plain Markdown, short bullet lists, no tables over 6 rows.
