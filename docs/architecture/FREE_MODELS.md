# Free model integration

The agent runtime now has a concrete hosted-model adapter at `engine/free_model_router.py`.
It does not download weights or run inference on the Android device.

## Supported no-cost routes

| Provider | Default model | Credential | Routing rule |
|---|---|---|---|
| Groq | `openai/gpt-oss-120b` | `GROQ_API_KEY` | Explicit allowlist of free-plan model IDs |
| Google Gemini API | `gemini-3.8-flash` | `GEMINI_API_KEY` | Explicit allowlist of models listed on the free tier |
| OpenRouter | No hard-coded model | `OPENROUTER_API_KEY` | Must set `CS_OPENROUTER_MODEL` to an ID ending in `:free` |

Optional model overrides: `CS_GROQ_MODEL`, `CS_GEMINI_MODEL`, and
`CS_OPENROUTER_MODEL`. Overrides outside the free allowlist are rejected.
Credentials are read from environment variables only and are not saved in
agent run JSON.

## Routing and cost guardrails

- Route order is Groq, Gemini, then OpenRouter.
- Only transient HTTP errors (408, 429, 5xx) and network failures move to the
  next configured free route. Authentication, policy, and request errors are
  returned immediately.
- OpenRouter is never called unless the configured model ends in `:free`.
- There is no paid model catalogue, paid fallback, local model, or silent
  billing upgrade.
- If no key is configured, the adapter returns a clear setup error. A free
  provider still requires its own account/key; "free" does not mean anonymous.
- Free-tier quotas and model IDs can change. Re-check provider dashboards and
  official limits before changing the allowlists. A 429 is treated as quota
  exhaustion for that route.

## Orchestrator connection

```python
from engine.agent_orchestrator import AgentOrchestrator, JsonRunStore
from engine.free_model_router import FreeModelRouter

agent = AgentOrchestrator(
    store=JsonRunStore("./data/agent-runs"),
    model=FreeModelRouter(),
    tools=[],
)
```

The application must inject its approved domain tools. The generic adapter
supports OpenAI-compatible chat-completions and function-call responses.
