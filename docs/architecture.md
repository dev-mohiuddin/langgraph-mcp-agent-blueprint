# Architecture

## Overview

```
Client / SaaS API
      │  authenticated session → tenant_id (never taken from user input)
      ▼
LangGraph agent (agent/graph.py)
  plan ──► call_tool ──► review ──► respond
              │            │
              │            └── interrupt(): pause for human approval before write actions
              ▼
      Tool backend
        ├── LocalBackend  (in-process sample tools)
        └── McpBackend    (MCP over stdio)
              ▼
      MCP server (mcp-server/server.ts)
        └── read-only tools: get_order_status, list_orders
              └── tenant guard: results filtered to the caller's tenant
```

## State

The graph state (`AgentState`) carries:

| Field | Meaning |
|---|---|
| `task` | The user's request |
| `tenant_id` | Tenant resolved from the authenticated session |
| `action` | `status`, `list`, `cancel` or `unknown`, decided in `plan` |
| `order_id` | Order referenced in the task, if any |
| `tool_result` | Structured result returned by the tool backend |
| `needs_approval` | `true` for write actions such as cancellation |
| `approved` | Human decision, filled in `review` |
| `answer` | Final response |
| `trace` | Steps executed, useful for logging and debugging |

State is checkpointed with `MemorySaver`. When `review` calls `interrupt()`, the run is saved and can be resumed later with `Command(resume=<decision>)` on the same `thread_id`. In production, replace `MemorySaver` with a persistent checkpointer (for example Postgres or SQLite) so paused runs survive restarts.

## Steps

1. **plan** — classifies the task and marks write actions as needing approval.
2. **call_tool** — calls a read-only tool with the tenant id.
3. **review** — if the action is sensitive and the lookup succeeded, pauses for a human decision.
4. **respond** — builds the final answer, or explains why the action was refused.

## Tenant isolation

- The tenant id comes from the authenticated session in the SaaS backend.
- Every tool receives `tenant_id` and filters data with it (`scopeToTenant`).
- A request for another tenant's order returns the same "not found" message as a missing order, so the existence of other tenants' data is not revealed.
- `api/tenant-guard.ts` shows the same check for ordinary API routes.

## Least privilege

The MCP server registers only two read-only tools. There is no generic database query tool, no shell tool, and no write tool. The cancellation in this blueprint is simulated and never changes data.
