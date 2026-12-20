// Example tenant isolation check for a SaaS API.
// Every data access must be scoped to the authenticated tenant.
// The same helper is used by the MCP server (mcp-server/tenant-guard.ts).

export class ForbiddenError extends Error {
  status = 403;
  constructor(message = "Forbidden") {
    super(message);
    this.name = "ForbiddenError";
  }
}

export function assertSameTenant(authTenantId: string, resourceTenantId: string): void {
  if (!authTenantId || authTenantId !== resourceTenantId) {
    throw new ForbiddenError();
  }
}

// Example usage inside a route handler:
//
//   const authTenantId = session.tenantId;            // from the verified session, never from the request body
//   const order = await db.orders.findById(orderId);
//   if (!order) return notFound();
//   assertSameTenant(authTenantId, order.tenantId);   // throws 403 on cross-tenant access
