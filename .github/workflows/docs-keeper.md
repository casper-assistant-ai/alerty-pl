---
description: |
  Weekly: keeps README.md and AGENTS.md true to the code and the agent roster in
  .github/workflows. Opens one PR for the Agent PR gate.
on:
  schedule: weekly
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
network: defaults
tools:
  bash: ["cat:*", "ls:*", "grep:*", "head:*", "find:*"]
  edit:
safe-outputs:
  create-pull-request:
    title-prefix: "[docs-keeper] "
    labels: [agent, docs]
    draft: false
    allowed-files: ["README.md", "AGENTS.md"]
    protected-files: allowed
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
# its one good run of the week took 9 of 10 minutes (#107, process-doctor)
timeout-minutes: 20
---

# Docs keeper

Compare `README.md` and `AGENTS.md` with the repository: the workflows in `.github/workflows/`
(their triggers and what they may change), the data files, the commands that run the tests and
the scraper. Fix only what is wrong or missing, keep the style, keep it short. Open one PR, or
call `noop` when the docs are current.
