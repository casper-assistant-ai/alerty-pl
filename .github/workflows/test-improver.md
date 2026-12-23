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
  # NVIDIA NIM's free endpoints (the owner's choice of 2026-12-13). The Model keeper (agent-models.yml)
  # measures them every three hours and rewrites `model`, `fallback-models` and the detector's copy below
  # when another order is better. AWF moves to the next model on a 5xx or a model that is gone, never on
  # a 429: Pi waits and asks again (`retry`).
  model: openai/nvidia/nemotron-3.5-super-vl-120b-a12b
  model-provider: openai
  fallback-models: [openai/z-ai/glm-5.3-flash, openai/nvidia/nemotron-3-ultra-550b-a55b, openai/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning]
  env:
    OPENAI_BASE_URL: https://integrate.api.nvidia.com/v1
    OPENAI_API_KEY: ${{ secrets.NVIDIA_API_KEY }}
    CODEX_API_KEY: ${{ secrets.NVIDIA_API_KEY }}
  # NIM serves Chat Completions (Pi's openai route would use the Responses API). Pi has no catalog entry
  # for these models, so their limits stand here. gh-aw's own retry gives up after 2 tries in 3 seconds.
  config: |
    {"model": {"api": "openai-completions", "reasoning": false, "input": ["text"], "contextWindow": 128000, "maxTokens": 16384},
     "settings": {"retry": {"maxRetries": 8, "baseDelayMs": 5000, "maxAgentDelayMs": 60000, "provider": {"timeoutMs": 180000}}}}
imports:
  - shared/nim.md
network:
  allowed: [defaults, python, "www.gov.pl"]
tools:
  # all of it: the sandbox holds no secret, python3 or node run anything anyway, and a list made gh-aw refuse
  # every redirection, loop and `$(...)` (202 commands in the runs of 2026-12-13 to 16)
  bash: [":*"]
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
    # gh-aw's detector cannot run Pi: the Copilot CLI with its own provider settings, on NIM too.
    engine:
      id: copilot
      model: nvidia/nemotron-3.5-super-vl-120b-a12b
      fallback-models: [z-ai/glm-5.3-flash, nvidia/nemotron-3-ultra-550b-a55b, nvidia/nemotron-3-nano-omni-30b-a3b-reasoning]
      harness:
        max-retries: 2
        initial-delay-ms: 20000
      env:
        COPILOT_PROVIDER_BASE_URL: https://integrate.api.nvidia.com/v1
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
