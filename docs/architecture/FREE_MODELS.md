# Free-first hybrid model backend

## Decision

CS-NEXT-GEN uses a **free-first, paid-capable** routing policy. Free inference is
the default startup path to minimize operating cost. Paid inference is supported
for higher quality, throughput, context capacity, availability, or production
reliability as the product grows.

The router is provider-neutral and uses OpenAI-compatible chat completions.
The current adapter supports OpenRouter and Google's Gemini Developer API.
Other providers can be added without changing the orchestrator contract.

## Routing policy

1. Try configured free routes first.
2. OpenRouter defaults to `openrouter/free`; an optional pinned free model must
   end in `:free`.
3. Gemini free routes are only enabled after explicit Free-tier confirmation.
4. Paid routes are appended after all configured free routes, never before them.
5. A paid route requires all of: `CS_ALLOW_PAID_MODELS=true`, a positive
   `CS_PAID_SPEND_LIMIT_USD`, provider credentials, and an explicit paid model
   ID. No automatic paid model discovery or paid fallback is enabled.
6. Only transient network, timeout, HTTP 408, 429 and 5xx failures advance to
   the next route. Authentication, billing, policy and malformed-request
   errors stop immediately.
7. Responses report the selected provider, model and tier for usage accounting.

A configured application budget is an opt-in guard, not a substitute for
provider-side billing controls. Before enabling paid routes, set an equal or
lower spending cap on the provider API key/workspace. This adapter cannot
guarantee a monetary cap by itself because token prices and output usage vary.

## Environment configuration

### Free-first startup

- `OPENROUTER_API_KEY` — recommended primary key; defaults to
  `openrouter/free`.
- `CS_OPENROUTER_MODEL` — optional pinned free model; must be `openrouter/free`
  or end in `:free`.
- `GEMINI_API_KEY` — optional Google AI Studio key.
- `CS_GEMINI_FREE_TIER_CONFIRMED=true` — explicit confirmation that the
  Gemini key belongs to an eligible Free-tier project.
- `CS_GEMINI_MODEL` — optional free model from the code allowlist.

### Optional paid capacity

- `CS_ALLOW_PAID_MODELS=true` — explicit paid-inference opt-in.
- `CS_PAID_SPEND_LIMIT_USD=5` — positive intended spend ceiling; configure the
  provider-side API key/workspace cap to the same or a lower amount.
- `CS_OPENROUTER_PAID_MODEL=provider/model-id` — optional paid OpenRouter model.
- `CS_GEMINI_PAID_MODEL=model-id` — optional paid Gemini model.
- `CS_MAX_OUTPUT_TOKENS=2048` — per-request output ceiling (clamped to 8192).

Without both the opt-in and positive budget, paid routes are not created even
when paid model IDs are present. The application must expose these settings
clearly and never enable paid inference silently.

## Framework decision

LiteLLM remains a viable future gateway if CS-NEXT-GEN needs many providers,
centralized routing, spend tracking or an independently deployed proxy. It is
not an inference provider and does not make paid model calls free. The current
direct adapter is smaller for the embedded Debian/Android target and preserves
a provider-neutral orchestrator interface.

OpenRouter is useful for its unified catalog and provider routing. Its free
router only selects free endpoints; paid model IDs and paid fallbacks are
separately billable. OpenRouter's current public free plan is quota-limited.
For paid usage, provider-side API-key/workspace budgets should be configured.

## Data and security

- API keys are read from environment variables and are not written to run JSON.
- Do not expose provider keys in logs, UI state, crash reports or exported
  workspace data.
- Gemini Free-tier prompts and responses may be used by Google to improve
  products; do not send confidential workspace data unless that policy is
  acceptable.
- No local model is downloaded or run on the Android device.
- Never treat a failed free request as consent to spend money.
