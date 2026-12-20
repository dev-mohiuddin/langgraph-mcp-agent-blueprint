"""Stateful LangGraph agent: plan -> call tool -> review -> respond, with a human approval step.

The agent talks to tools through a small backend interface:
  * LocalBackend (default) - in-process sample tools, no Node.js needed
  * McpBackend (--mcp)     - the read-only MCP server in ../mcp-server, over stdio

Every tool call carries the tenant id, and the tool backend checks tenant ownership
server-side, so one tenant can never read another tenant's orders.

Usage:
    python agent/graph.py --task "Find the status of order 123" --tenant tenant-a
    python agent/graph.py --task "Cancel order 124" --tenant tenant-a            # pauses for approval
    python agent/graph.py --task "Cancel order 124" --tenant tenant-a --approve
    python agent/graph.py --task "Find the status of order 123" --tenant tenant-a --mcp
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import uuid
from pathlib import Path
from typing import Any, Optional, Protocol, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph
from langgraph.types import Command, interrupt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sample_data import ORDERS, SENSITIVE_STATUSES  # noqa: E402

MCP_SERVER = Path(__file__).resolve().parents[1] / "mcp-server" / "dist" / "server.js"


class AgentState(TypedDict, total=False):
    task: str
    tenant_id: str
    action: str                 # "status" | "list" | "cancel" | "unknown"
    order_id: Optional[str]
    tool_result: Optional[dict]
    needs_approval: bool
    approved: Optional[bool]
    answer: Optional[str]
    trace: list[str]


# --------------------------------------------------------------------------- tools
class ToolBackend(Protocol):
    def call(self, tool: str, tenant_id: str, args: dict) -> dict: ...


class LocalBackend:
    """Same behaviour as the MCP server, implemented in Python for quick local runs."""

    def call(self, tool: str, tenant_id: str, args: dict) -> dict:
        tenant_orders = ORDERS.get(tenant_id)
        if tenant_orders is None:
            return {"ok": False, "error": "Unknown tenant"}
        if tool == "list_orders":
            return {"ok": True, "orders": [{"order_id": k, **v} for k, v in tenant_orders.items()]}
        if tool == "get_order_status":
            order = tenant_orders.get(str(args.get("order_id")))
            if order is None:
                # Do not reveal whether the order exists for another tenant.
                return {"ok": False, "error": "Order not found for this tenant"}
            return {"ok": True, "order_id": args.get("order_id"), **order}
        return {"ok": False, "error": "Tool '" + tool + "' is not available"}


class McpBackend:
    """Calls the MCP server over stdio. Only the tools the server exposes can be used."""

    def __init__(self, server_js: Path = MCP_SERVER):
        if not server_js.exists():
            raise FileNotFoundError(
                "MCP server not built: " + str(server_js) + ". Run: cd mcp-server && npm install && npm run build"
            )
        self.server_js = server_js

    async def _call(self, tool: str, arguments: dict) -> dict:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        params = StdioServerParameters(command="node", args=[str(self.server_js)])
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(tool, arguments)
                if getattr(result, "isError", False):
                    text = result.content[0].text if result.content else "MCP tool error"
                    return {"ok": False, "error": text}
                structured = getattr(result, "structuredContent", None)
                if structured:
                    return structured
                return json.loads(result.content[0].text)

    def call(self, tool: str, tenant_id: str, args: dict) -> dict:
        return asyncio.run(self._call(tool, {"tenant_id": tenant_id, **args}))


# --------------------------------------------------------------------------- nodes
WRITE_WORDS = re.compile(r"\b(cancel|delete|refund|update|change)\b", re.I)


def plan(state: AgentState) -> dict:
    task = state["task"]
    trace = state.get("trace", []) + ["plan"]
    m = re.search(r"\border\s+#?(\d+)\b", task, re.I)
    order_id = m.group(1) if m else None
    if WRITE_WORDS.search(task):
        action = "cancel"
    elif order_id:
        action = "status"
    elif re.search(r"\b(list|all|my)\b.*\borders\b", task, re.I):
        action = "list"
    else:
        action = "unknown"
    return {"action": action, "order_id": order_id, "needs_approval": action == "cancel", "trace": trace}


def call_tool(state: AgentState, backend: ToolBackend) -> dict:
    trace = state.get("trace", []) + ["call_tool"]
    tenant = state["tenant_id"]
    action = state["action"]
    if action == "list":
        result = backend.call("list_orders", tenant, {})
    elif action in ("status", "cancel"):
        if not state.get("order_id"):
            result = {"ok": False, "error": "No order id found in the task"}
        else:
            result = backend.call("get_order_status", tenant, {"order_id": state["order_id"]})
    else:
        result = {"ok": False, "error": "I can look up an order status, list orders, or request a cancellation."}
    return {"tool_result": result, "trace": trace}


def review(state: AgentState) -> dict:
    """Pause for human approval before a sensitive (write) action."""
    trace = state.get("trace", []) + ["review"]
    result = state.get("tool_result") or {}
    if not state.get("needs_approval") or not result.get("ok"):
        return {"approved": None, "trace": trace}
    if result.get("status") in SENSITIVE_STATUSES:
        return {"approved": False, "trace": trace + ["already_cancelled"]}
    decision = interrupt(
        {
            "question": "Approve cancelling order " + str(state.get("order_id")) + " for tenant " + state["tenant_id"] + "?",
            "order": result,
        }
    )
    return {"approved": bool(decision), "trace": trace + ["approval=" + str(bool(decision))]}


def respond(state: AgentState) -> dict:
    trace = state.get("trace", []) + ["respond"]
    result = state.get("tool_result") or {}
    if not result.get("ok"):
        return {"answer": result.get("error", "Something went wrong."), "trace": trace}
    if state["action"] == "list":
        lines = ["#" + str(o["order_id"]) + ": " + str(o["status"]) for o in result["orders"]]
        return {"answer": "Orders for this tenant: " + ", ".join(lines), "trace": trace}
    if state["action"] == "cancel":
        if state.get("approved"):
            return {"answer": "Cancellation of order " + str(state["order_id"]) + " approved (simulated; no data changed).", "trace": trace}
        if "already_cancelled" in trace:
            return {"answer": "Order " + str(state["order_id"]) + " is already cancelled.", "trace": trace}
        return {"answer": "Cancellation of order " + str(state["order_id"]) + " was not approved.", "trace": trace}
    return {
        "answer": "Order " + str(result["order_id"]) + " is " + str(result["status"]) + " (" + str(result["items"]) + " item(s)).",
        "trace": trace,
    }


def build_graph(backend: ToolBackend):
    g = StateGraph(AgentState)
    g.add_node("plan", plan)
    g.add_node("call_tool", lambda s: call_tool(s, backend))
    g.add_node("review", review)
    g.add_node("respond", respond)
    g.set_entry_point("plan")
    g.add_edge("plan", "call_tool")
    g.add_edge("call_tool", "review")
    g.add_edge("review", "respond")
    g.add_edge("respond", END)
    return g.compile(checkpointer=MemorySaver())


def run_task(app, task: str, tenant_id: str, approve: Optional[bool] = None, thread_id: Optional[str] = None) -> dict:
    """Run one task. If the graph pauses for approval, resume it with the given approval
    decision (None = leave it paused and return the interrupt payload)."""
    config = {"configurable": {"thread_id": thread_id or str(uuid.uuid4())}}
    out: dict[str, Any] = app.invoke({"task": task, "tenant_id": tenant_id, "trace": []}, config=config)
    if "__interrupt__" in out:
        if approve is None:
            return out
        out = app.invoke(Command(resume=approve), config=config)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--task", default="Find the status of order 123")
    ap.add_argument("--tenant", default="tenant-a")
    ap.add_argument("--mcp", action="store_true", help="use the MCP server in mcp-server/ instead of local tools")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--approve", action="store_true", help="approve a pending sensitive action")
    group.add_argument("--reject", action="store_true", help="reject a pending sensitive action")
    ap.add_argument("--interactive", action="store_true", help="ask on the terminal when approval is needed")
    ap.add_argument("--trace", action="store_true", help="print the executed steps")
    args = ap.parse_args(argv)

    try:
        backend: ToolBackend = McpBackend() if args.mcp else LocalBackend()
    except FileNotFoundError as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2

    app = build_graph(backend)
    thread_id = str(uuid.uuid4())
    out = run_task(app, args.task, args.tenant, thread_id=thread_id)

    if "__interrupt__" in out:
        payload = out["__interrupt__"][0].value
        if args.approve or args.reject:
            decision = args.approve
        elif args.interactive:
            decision = input(str(payload["question"]) + " [y/N] ").strip().lower() == "y"
        else:
            print("Paused for approval: " + str(payload["question"]))
            print("Re-run with --approve or --reject (or use --interactive).")
            return 0
        config = {"configurable": {"thread_id": thread_id}}
        out = app.invoke(Command(resume=decision), config=config)

    print(out.get("answer"))
    if args.trace:
        print("trace: " + " -> ".join(out.get("trace", [])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
