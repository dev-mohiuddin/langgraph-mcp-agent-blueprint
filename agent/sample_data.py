"""In-memory sample orders used by the local (no-MCP) tool backend.

All data here is fictional sample data. Every record belongs to exactly one tenant.
"""

ORDERS: dict[str, dict[str, dict]] = {
    "tenant-a": {
        "123": {"status": "shipped", "items": 2, "total": 49.90},
        "124": {"status": "processing", "items": 1, "total": 19.00},
        "125": {"status": "delivered", "items": 5, "total": 120.50},
    },
    "tenant-b": {
        "900": {"status": "cancelled", "items": 1, "total": 9.99},
        "901": {"status": "processing", "items": 3, "total": 75.00},
    },
}

SENSITIVE_STATUSES = {"cancelled"}
