"""Tests for the LangGraph agent (local backend) and tenant isolation.

Run:  python -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent"))

from graph import LocalBackend, build_graph, run_task  # noqa: E402


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.backend = LocalBackend()
        self.app = build_graph(self.backend)

    def test_status(self):
        out = run_task(self.app, "Find the status of order 123", "tenant-a")
        self.assertEqual(out["answer"], "Order 123 is shipped (2 item(s)).")
        self.assertEqual(out["trace"], ["plan", "call_tool", "review", "respond"])

    def test_list(self):
        out = run_task(self.app, "list my orders", "tenant-b")
        self.assertIn("#900: cancelled", out["answer"])
        self.assertNotIn("#123", out["answer"])

    def test_cross_tenant_is_blocked(self):
        out = run_task(self.app, "Find the status of order 900", "tenant-a")
        self.assertEqual(out["answer"], "Order not found for this tenant")

    def test_sensitive_action_pauses(self):
        out = run_task(self.app, "Cancel order 124", "tenant-a")
        self.assertIn("__interrupt__", out)
        self.assertNotIn("answer", out)

    def test_sensitive_action_approved(self):
        out = run_task(self.app, "Cancel order 124", "tenant-a", approve=True)
        self.assertTrue(out["answer"].startswith("Cancellation of order 124 approved"))

    def test_sensitive_action_rejected(self):
        out = run_task(self.app, "Cancel order 124", "tenant-a", approve=False)
        self.assertEqual(out["answer"], "Cancellation of order 124 was not approved.")

    def test_unknown_task(self):
        out = run_task(self.app, "hello", "tenant-a")
        self.assertIn("look up an order status", out["answer"])

    def test_backend_rejects_unknown_tool(self):
        self.assertFalse(self.backend.call("delete_everything", "tenant-a", {})["ok"])


if __name__ == "__main__":
    unittest.main()
