---
description: |
  Investigates failed runs of CI, Update data and Agent PR gate, on main and on pull requests,
  files one issue per distinct cause with the evidence and the fix it suggests, and dispatches
  the issue-worker, which brings it to a fix PR or closes it with the reason.
on:
  # started by other workflows (CI, Site check, Update data, the CI doctor) with GITHUB_TOKEN
  bots: ["github-actions[bot]"]
  workflow_run:
    workflows: ["CI", "Update data", "Agent PR gate"]
    types: [completed]
    branches: [main]
  # CI on a pull request of this repository starts this run itself when it fails (ci.yml);
  # fork PRs cannot, so outsiders cannot spend the agent budget
  workflow_dispatch:
    inputs:
      run_id:
        description: "Id of the failed run"
        required: true
# a good run needs no doctor: until 2026-12-16 each run of the three that ended well cost a session of ten minutes too
if: github.event_name == 'workflow_dispatch' || github.event.workflow_run.conclusion == 'failure' || github.event.workflow_run.conclusion == 'timed_out'
permissions:
  actions: read
  contents: read
  issues: read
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
network: defaults
tools:
  bash: false
  cli-proxy: false
  github:
    toolsets: [default, actions]
    # job logs of pull request runs are low-integrity content; the doctor only reads them
    lockdown: false
    min-integrity: none
safe-outputs:
  create-issue:
    title-prefix: "[ci-doctor] "
    labels: [agent, ci]
    max: 1
    deduplicate-by-title: true
    expires: 7d
  add-comment:
    max: 2
    target: "*"
  dispatch-workflow:
    workflows: [issue-worker]
    max: 1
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

# CI doctor

Read the Process block in `AGENTS.md` first: it says what the team needs from you this week.

Run: ${{ github.event.workflow_run.html_url }} (run id ${{ github.event.workflow_run.id }}${{ github.event.inputs.run_id }},
head ${{ github.event.workflow_run.head_sha }}). Read the run (GitHub tools) for its event and
head branch: a `pull_request` run belongs to the PR with that head branch.

0. A run with no jobs (it waited for an approval that expired, or the pull request was merged
   or closed first) is not a failure of the code: call `noop`.
1. Read the failed jobs' logs and find the first real error. For a pull request run, find the PR
   by its head branch and add one comment there with the cause and the fix.
2. Classify it: parser broke on new gov.pl HTML, gov.pl unreachable (transient), test failure,
   workflow or permission problem, or Pages deployment problem.
3. Search open issues titled "[ci-doctor]". If one has the same cause, add one comment with this
   run's link and stop.
4. A single transient network error with the next run green: call `noop`.
5. Otherwise create one issue: the error line, the cause with a confidence level, the fix, and
   the PR number for a pull request run. When the parser broke, say that the parser doctor was
   dispatched and should fix it. Then dispatch the `issue-worker`: it brings the issue to a fix PR
   (an agent PR that fails is replaced by a fixed one) or closes it with the reason.
