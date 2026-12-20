// Every data access must be scoped to the authenticated tenant.

export class ForbiddenError extends Error {
  status = 403;
  constructor(message = "Forbidden") {
    super(message);
    this.name = "ForbiddenError";
  }
}

/** Throws if a resource belongs to a different tenant than the caller. */
export function assertSameTenant(authTenantId: string, resourceTenantId: string): void {
  if (!authTenantId || authTenantId !== resourceTenantId) {
    throw new ForbiddenError();
  }
}

/** Returns only the records that belong to the caller's tenant. */
export function scopeToTenant<T extends { tenantId: string }>(authTenantId: string, records: T[]): T[] {
  return records.filter((r) => r.tenantId === authTenantId);
}
