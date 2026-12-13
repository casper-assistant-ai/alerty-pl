---
# Shared settings for the alerty-pl agents that run on NVIDIA NIM's free endpoints.
# The engine itself is set in each workflow (gh-aw takes the engine id from the importer):
#   engine:
#     id: pi
#     model: openai/moonshotai/kimi-k3.1-pro
#     model-provider: openai
#     fallback-models: [openai/z-ai/glm-5.3-flash, openai/nvidia/nemotron-3-ultra-550b-a55b]
#     env:
#       OPENAI_BASE_URL: https://integrate.api.nvidia.com/v1
#       OPENAI_API_KEY: the repository secret NVIDIA_API_KEY
# The AWF api-proxy keeps the key outside the agent's sandbox and sends model calls only to NIM.
# NIM's free tier limits requests per minute and model; it has no daily token quota.
network:
  allowed: ["integrate.api.nvidia.com"]
---
