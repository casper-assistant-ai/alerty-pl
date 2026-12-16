---
# Shared settings for the alerty-pl agents that run on NVIDIA NIM's free endpoints.
# The engine itself is set in each workflow (gh-aw takes the engine id from the importer):
#   engine:
#     id: pi
#     model: openai/<org>/<model>              (an id of NIM's catalog; the Model keeper chooses it)
#     model-provider: openai
#     fallback-models: [openai/<org>/<model>, ...]
#     env:
#       OPENAI_BASE_URL: https://integrate.api.nvidia.com/v1
#       OPENAI_API_KEY: the repository secret NVIDIA_API_KEY
# The AWF api-proxy keeps the key outside the agent's sandbox and sends model calls only to NIM.
# NIM's free tier limits requests per minute and model; it has no daily token quota.
network:
  allowed: ["integrate.api.nvidia.com"]
---
