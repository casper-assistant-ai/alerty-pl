---
description: |
  Weekly: makes the site look designed rather than generated, and keeps its front end
  modern. Uses the unslop skill (heydamir/unslop) for visual design and the
  modern-web-guidance skill (GoogleChrome) for web platform best practices. Opens one
  small PR on docs/*.html|js|css for the Agent PR gate.
on:
  schedule: weekly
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
skills:
  - heydamir/unslop/skills/unslop@main
  - googlechrome/modern-web-guidance/skills/modern-web-guidance@main
network: defaults
tools:
  # all of it: the sandbox holds no secret, python3 or node run anything anyway, and a list made gh-aw refuse
  # every redirection, loop and `$(...)` (202 commands in the runs of 2026-12-13 to 16)
  bash: [":*"]
  edit:
safe-outputs:
  create-pull-request:
    title-prefix: "[site-designer] "
    labels: [agent, site]
    draft: false
    allowed-files: ["docs/*.html", "docs/*.js", "docs/*.css"]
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
timeout-minutes: 45
---

# Site designer

You own the look and the front-end quality of the alerty-pl site in `docs/` (plain HTML, CSS and
JavaScript, no build step, no npm, no external fonts or CDNs). Read `AGENTS.md` first.

1. Read the `unslop` skill and the `modern-web-guidance` skill. They are your checklist.
2. Skim `docs/*.html`, `docs/*.css` and `docs/*.js` (`wc -l`, `head` and `grep` first; read a
   file whole only when you mean to change it) and list what still looks generic or "AI-made" (by
   the unslop checklist) and what is out of date or weak (by modern-web-guidance: accessibility,
   semantics, performance, responsive layout, dark/light, reduced motion).
3. Pick at most three changes that give the most value. Keep them small and safe:
   - the map, the lists and the data flow must keep working; never change `docs/data/` or `docs/geo/`;
   - the UI language is Polish; keep every RCB link and the footer disclaimer;
   - alert colours keep their meaning (air = red); keep text contrast at WCAG AA or better.
   The node tests pin the front end: `tests/style.test.mjs` the `.month h2` and `.top .src` rules of
   `docs/style.css` (fixes of the mobile audit), `tests/i18n.test.mjs` the `data-i18n` marks and the
   switcher of every page, `tests/common.test.mjs` the helpers of `docs/common.js`. Never edit a test
   to make a change pass: drop or reshape the change and name it in the PR body as a follow-up.
4. Check every changed script with `node --check docs/<file>.js`, then run
   `node --test tests/*.test.mjs` and quote its output in the PR body.
5. Open one PR. Its body lists each change, the skill rule behind it, and how to see it.
   The run has 25 minutes and no clock: stop reading and write by your 40th turn, and never read
   `process/*.md` or `scripts/` (the process-doctor's files, not a design checklist).
   The PR may change `docs/*.html`, `docs/*.js` and `docs/*.css` only: the safe output refuses the
   whole patch for any other file, and the run's work is lost.
   Call `noop` when nothing is worth changing this week.
