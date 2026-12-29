# Free model backend and framework decision

## Decision

Use **OpenRouter Free Models Router** as the primary hosted inference backend.
It exposes one OpenAI-compatible chat-completions endpoint and the model ID
`openrouter/free`. OpenRouter selects an available free model dynamically and
filters candidates for request capabilities such as tool calling and image
understanding. CS-NEXT-GEN does not have to maintain a fragile list of changing
free model IDs.

Use **Google Gemini Developer API** as an optional direct fallback. The current
free-tier model allowlist is `gemini-3.8-flash`, `gemini-3.6-flash`, and
`gemini-3.5-flash-lite`. Gemini is not enabled just because a key exists:
the operator must set `CS_GEMINI_FREE_TIER_CONFIRMED=true` after verifying
that the key belongs to a Google AI Studio Free-tier project. A billed Google
Cloud project can incur charges, so the confirmation is an explicit cost
boundary, not an automatic inference.

## Why not use LiteLLM as the runtime dependency?

LiteLLM is a useful open-source framework/gateway with one OpenAI-format
interface for 100+ providers, retries and routing. It is not itself a source of
free inference: every backend still has its own account, model eligibility,
quotas and billing rules. The proxy also introduces a separately managed
service and a larger dependency surface. For the current embedded Debian /
Android target, the direct OpenAI-compatible adapter in
`engine/free_model_router.py` is smaller and easier to bundle. The adapter
contract remains provider-neutral, so LiteLLM can be introduced later if the
number of backends justifies it.

## Configuration

Primary:

- `OPENROUTER_API_KEY` — API key from OpenRouter.
- Optional `CS_OPENROUTER_MODEL` — defaults to `openrouter/free`; overrides
  must be `openrouter/free` or a model ID ending in `:free`.

Optional Gemini fallback:

- `GEMINI_API_KEY` — Google AI Studio API key.
- `CS_GEMINI_FREE_TIER_CONFIRMED=true` — required explicit confirmation that
  the key uses an eligible Free-tier project.
- Optional `CS_GEMINI_MODEL` — allowlisted free model only.

No Groq route is enabled in this free-only configuration. The currently
published Groq GPT-OSS 120B model page lists token prices, so it is not treated
as guaranteed zero-cost merely because a rate-limit table exists.

## Cost and privacy safeguards

- OpenRouter `openrouter/free` routes to free endpoints only. Never change it
  to `openrouter/auto`, a paid model ID, or a paid fallback.
- OpenRouter free variants are rate-limited; current public limits are low
  volume (50 requests/day for free variants, with a 20 requests/minute cap).
  These limits can change and are not a production-scale SLA.
- Gemini is disabled unless the free-tier confirmation flag is enabled.
- Only transient network, timeout, 408, 429 and 5xx failures move to the next
  configured free route. Authentication, billing, policy and malformed-request
  errors stop immediately.
- There is no silent paid fallback and no local model download or inference.
- Provider keys are read from environment variables and are never persisted in
  agent run JSON.
- Google states that Free-tier prompts and responses may be used to improve
  Google products. Do not send confidential workspace material unless the
  operator accepts the provider's data terms.

## Application wiring

```python
from engine.runtime import create_agent

agent = create_agent(data_dir="./data", tools=approved_workspace_tools)
```

The application must provide the actual Workspace/Project domain tool
handlers and a secure settings-to-environment credential bridge. This module
does not invent or expose arbitrary tools.
