# LangGraph + MCP Agent Blueprint

A small blueprint for building stateful AI agents with **LangGraph** and tools exposed through the **Model Context Protocol (MCP)**, designed to sit behind a multi-tenant SaaS (Software as a Service) backend.

The agent is rule-based on purpose: it runs without any LLM (Large Language Model) API key, so you can study the graph, checkpointing, approval flow and tenant isolation first, then plug in your own model in the `plan`/`respond` steps.

## What it shows

- A LangGraph state graph: `plan → call_tool → review → respond`
- Checkpointed state so a run can pause and resume
- A **human approval** step (LangGraph `interrupt()`) before sensitive actions
- An MCP server that exposes only read-only tools the agent is allowed to use (least privilege)
- A tenant guard so agent tools only access the current tenant's data

## What's inside

| Path | Purpose |
|---|---|
| [`agent/graph.py`](agent/graph.py) | LangGraph state graph, local and MCP tool backends, CLI |
| [`agent/sample_data.py`](agent/sample_data.py) | Fictional tenant-scoped sample orders |
| [`agent/requirements.txt`](agent/requirements.txt) | Python dependencies |
| [`mcp-server/server.ts`](mcp-server/server.ts) | MCP server (stdio) exposing `get_order_status` and `list_orders` |
| [`mcp-server/tenant-guard.ts`](mcp-server/tenant-guard.ts) | Tenant isolation helpers used by the MCP server |
| [`api/tenant-guard.ts`](api/tenant-guard.ts) | Example tenant isolation check for a SaaS API |
| [`docs/architecture.md`](docs/architecture.md) | Architecture, state fields, approval and isolation details |
| [`tests/test_agent.py`](tests/test_agent.py) | Unit tests for the agent and tenant isolation |

## Quick start

```bash
git clone https://github.com/dev-mohiuddin/langgraph-mcp-agent-blueprint
cd langgraph-mcp-agent-blueprint

# Python 3.10+
python -m venv .venv && source .venv/bin/activate
pip install -r agent/requirements.txt

# Run with the built-in local tools
python agent/graph.py --task "Find the status of order 123" --tenant tenant-a
# → Order 123 is shipped (2 item(s)).

python agent/graph.py --task "list my orders" --tenant tenant-b
# → Orders for this tenant: #900: cancelled, #901: processing

# Sensitive action: the graph pauses for approval
python agent/graph.py --task "Cancel order 124" --tenant tenant-a
# → Paused for approval: Approve cancelling order 124 for tenant tenant-a?
python agent/graph.py --task "Cancel order 124" --tenant tenant-a --approve
python agent/graph.py --task "Cancel order 124" --tenant tenant-a --reject

# Tenant isolation: tenant-a cannot read tenant-b's order 900
python agent/graph.py --task "Find the status of order 900" --tenant tenant-a
# → Order not found for this tenant
```

### Use the MCP server

```bash
cd mcp-server && npm install && npm run build && cd ..
python agent/graph.py --task "Find the status of order 123" --tenant tenant-a --mcp
```

Add `--trace` to print the executed steps.

### Run the tests

```bash
python -m unittest discover -s tests -v
```

## Safety principles

1. Tools are explicit and minimal — no unrestricted database or shell access.
2. Every tool call carries the tenant context and is checked server-side.
3. Write actions require approval.
4. Agent steps are logged for tracing and debugging.

## Notes

- Requires Node.js 18+ for the MCP server.
- The checkpointer is in-memory (`MemorySaver`); use a persistent checkpointer in production.
- Cancellation is simulated: no data is modified.

## License

[MIT](LICENSE)

---

Need a production SaaS backend or AI agent system? You can order through my Fiverr gig:
[SaaS backend architecture and AI agents](https://www.fiverr.com/mern_mohiuddin/do-dynamic-web-app-using-react-next-js-node-js-mongodb-pwa) · [Fiverr profile](https://www.fiverr.com/mern_mohiuddin)
