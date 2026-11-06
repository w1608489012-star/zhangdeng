# OPENCLAW-POC01: isolated plan-suggestion experiment

## Status

This is an in-memory contract simulation. It is not an OpenClaw Gateway client,
does not open a socket, does not launch a process, and does not call a model.
Passing its tests proves only the adapter's local method sequencing, denial
behavior, and `ac_plan.v2` conversion against the existing parser.

## Boundary

- `OpenClawPlanAdapter` is disabled unless explicitly constructed with
  `enabled=True`; the repository app does not import or wire it.
- The transport interface exposes only `start_agent`, `wait_agent`, and
  `abort_run`; it offers no arbitrary RPC or tool-invocation method.
- A request carries only the explicit goal string and a request id. It does not
  read the local database, personal context, device facts, files, clipboard,
  settings, skills, or account data.
- Terminal text is passed through the existing `parse_plan_v2` function with
  `workflow_selection=None`. No model text is treated as an operation result.
- Returned data is an `OpenClawPlanSuggestion`. There is no approval object,
  permission token, tool result, `approve`, or `execute` method in this adapter.
- Any reported tool event, timeout, cancellation, transport failure, or invalid
  plan fails closed. Requests are not retried. Wait timeout triggers an exact
  run abort because a Gateway wait timeout alone does not stop a run.

## Future protocol mapping to verify

Official Gateway docs describe a WebSocket control plane that starts with the
`connect` handshake and protocol negotiation. The documented run sequence is
`agent` acknowledgement followed by `agent.wait`; cancellation is available
through session/chat abort methods. This POC does not claim those wire frames,
authentication, device pairing, response schemas, or real cancellation have
been tested. A future transport must be version-pinned and separately tested
against a disposable Gateway before it is connected to the product.

Candidate RPC allowlist for a later transport:

1. `agent` with a fixed agent/session, `deliver=false`, an idempotency key, and
   a strict run deadline.
2. `agent.wait` for only the accepted `runId`.
3. `sessions.abort` for only that accepted `runId` when the user cancels or the
   bounded wait expires.

The transport must collect and reject any tool activity for the run. It must
not expose arbitrary RPCs, gateway administration, terminal, tools/invoke,
node, file, browser, messaging, plugin, or automation endpoints to the model.

## Tool lockdown prerequisite

A dedicated OpenClaw profile, agent, Gateway state directory, workspace, and OS
identity would be required. Before any live request, deploy with
`tools.gatewayPolicy.allow: []`, explicit global and per-agent denials, no
channels, plugins, MCP servers, skills, browser profiles, node pairing, or
automations, and verify the effective catalog is empty. `tools.profile:
"minimal"` alone is insufficient: the official docs list Gateway maintenance
actions in that profile. Gateway policy also does not restrict direct operator
RPCs, so the eventual adapter must hard-code its RPC allowlist and keep its
credential outside the model/tool process.

## Fail-closed and rollback

The app default remains the existing AI Core/G5 path because this module is not
wired into startup or UI. Missing OpenClaw, a disabled flag, an offline Gateway,
or any protocol/plan error returns no suggestion and cannot authorize or run a
skill. Rollback consists of leaving the adapter unused or reverting this
candidate branch; there is no installed service, migrated data, model cache,
or user configuration change to clean up.

## Resource observations

No OpenClaw process, model, Windows service, WSL2 instance, Node installation,
or background task was started. Therefore process count, idle/peak RAM, VRAM,
latency, and shutdown release time were not measured. They must be measured on
the target Windows 11 / 16 GB / GTX 1650 Ti machine before any deployment claim.

