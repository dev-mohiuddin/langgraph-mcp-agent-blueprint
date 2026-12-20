// Read-only MCP (Model Context Protocol) server exposing tenant-scoped sample order tools.
// Transport: stdio. Only the tools registered here are available to clients (least privilege).
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";
import { scopeToTenant } from "./tenant-guard.js";

type Order = { tenantId: string; orderId: string; status: string; items: number; total: number };

// Fictional sample data. In production this would be a database query that filters by tenant_id.
const ORDERS: Order[] = [
  { tenantId: "tenant-a", orderId: "123", status: "shipped", items: 2, total: 49.9 },
  { tenantId: "tenant-a", orderId: "124", status: "processing", items: 1, total: 19.0 },
  { tenantId: "tenant-a", orderId: "125", status: "delivered", items: 5, total: 120.5 },
  { tenantId: "tenant-b", orderId: "900", status: "cancelled", items: 1, total: 9.99 },
  { tenantId: "tenant-b", orderId: "901", status: "processing", items: 3, total: 75.0 },
];

const KNOWN_TENANTS = new Set(ORDERS.map((o) => o.tenantId));

function reply(data: Record<string, unknown>) {
  return {
    content: [{ type: "text" as const, text: JSON.stringify(data) }],
    structuredContent: data,
  };
}

const server = new McpServer({ name: "orders-readonly", version: "1.0.0" });

server.registerTool(
  "get_order_status",
  {
    title: "Get order status",
    description: "Return the status of one order that belongs to the given tenant.",
    inputSchema: {
      tenant_id: z.string().min(1).describe("Tenant id of the caller"),
      order_id: z.string().min(1).describe("Order id to look up"),
    },
    annotations: { readOnlyHint: true },
  },
  async ({ tenant_id, order_id }) => {
    if (!KNOWN_TENANTS.has(tenant_id)) return reply({ ok: false, error: "Unknown tenant" });
    const order = scopeToTenant(tenant_id, ORDERS).find((o) => o.orderId === order_id);
    if (!order) {
      // Same message whether the order does not exist or belongs to another tenant.
      return reply({ ok: false, error: "Order not found for this tenant" });
    }
    return reply({ ok: true, order_id: order.orderId, status: order.status, items: order.items, total: order.total });
  },
);

server.registerTool(
  "list_orders",
  {
    title: "List orders",
    description: "List all orders that belong to the given tenant.",
    inputSchema: {
      tenant_id: z.string().min(1).describe("Tenant id of the caller"),
    },
    annotations: { readOnlyHint: true },
  },
  async ({ tenant_id }) => {
    if (!KNOWN_TENANTS.has(tenant_id)) return reply({ ok: false, error: "Unknown tenant" });
    const orders = scopeToTenant(tenant_id, ORDERS).map((o) => ({
      order_id: o.orderId,
      status: o.status,
      items: o.items,
      total: o.total,
    }));
    return reply({ ok: true, orders });
  },
);

async function main() {
  const transport = new StdioServerTransport();
  await server.connect(transport);
  console.error("orders-readonly MCP server running on stdio");
}

main().catch((err) => {
  console.error("MCP server failed to start", err);
  process.exit(1);
});
