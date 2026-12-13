---
description: |
  Weekly: adds tests for parser cases that are not covered yet, using real RCB pages
  saved as fixtures. Opens one PR for the Agent PR gate.
on:
  schedule:
    - cron: "22 10 * * 0"
  workflow_dispatch:
permissions:
  contents: read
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
network:
  allowed: [defaults, python, "www.gov.pl"]
tools:
  bash: ["python3:*", "curl:*", "cat:*", "ls:*", "grep:*", "head:*", "tail:*", "wc:*"]
  edit:
safe-outputs:
  create-pull-request:
    title-prefix: "[test-improver] "
    labels: [agent, tests]
    draft: false
    allowed-files: ["tests/**"]
    protected-files: blocked
    expires: 7d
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

# Test improver

Read `AGENTS.md` and `tests/test_rcb.py`. Pick up to three alert kinds from
`docs/data/alerts.json` that no test covers yet (for example a nationwide alert, a drill
with a time window, a weather or fire alert, an alert with several updates). Save each
gov.pl page into `tests/fixtures/` and add a test that checks category, regions, updates and
status. Do not change `scripts/`; if a test shows a parser bug, keep the test, mark it
`@unittest.expectedFailure` and describe the bug in the PR body for the parser doctor.
Run the tests, then open one PR, or call `noop` when coverage is already good.

The step ends at the `timeout-minutes` of this file, and a session that sent nothing is lost
(run 47642352381: killed at 20 minutes with no PR). Write the clock file at the first turn, as
the Reliability rules of `AGENTS.md` say (your bash has no `date`: `python3` gives the time).
Read nothing under `process/`. By 80% of the limit open the PR with the alert kinds that are
done, one is a good run; the rest wait for the next week.
