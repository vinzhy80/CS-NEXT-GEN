# Agent Runtime

CS-NEXT-GEN uses an application-owned, provider-agnostic Agent Orchestrator. It replaces the Cybara framework and gateway dependency.

## Runtime boundary

- The orchestrator owns durable run lifecycle, Workspace/Project scope, bounded tool calls, approvals, cancellation and recovery.
- Model inference is injected through the existing CS provider/model routing layer. The orchestrator does not bundle a model, API key, CLI agent, or paid service.
- Provider routing must expose only models explicitly verified as free when the user has not approved paid usage. No silent paid fallback is permitted.
- Domain tools are registered by the application through an allowlist. No arbitrary shell, dynamic imports, or unrestricted filesystem tools are exposed to model calls.
- Publishing, destructive edits, and other consequential operations require explicit user approval.
- Run state is stored atomically as JSON without provider credentials.

## Model adapter contract

The injected model callable receives the conversation messages and the registered tool descriptions. It returns either a final text response or one allowlisted tool call with JSON arguments. Provider-specific request/response translation belongs in the adapter, not in orchestration.

## Lifecycle

`queued/running -> awaiting_approval -> running -> completed|failed|denied|cancelled`

Runs are scoped by Workspace and optionally Project. The maximum tool-call loop is bounded. Tool output is truncated before being persisted in conversation context.

## Migration rule

Do not port Cybara binaries, gateway services, Cybara clients, Cybara provider registration scripts, or Cybara-specific configuration. Port useful domain operations as CS-NEXT-GEN tool handlers.
