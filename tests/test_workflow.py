from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from supplyops.agent import Vertex, analyse
from supplyops.decisions import DecisionError, Ledger
from supplyops.planning import PROJECT, digest, load_snapshot, review, reviewed
from scripts.evaluate import EXPECTED


class RecordedModel:
    name = "test_provider"
    model = "fixture"

    def __init__(self, *outputs):
        self.outputs = iter(outputs)

    def generate(self, prompt, schema):
        return next(self.outputs)


class PlanningTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = load_snapshot()
        self.cases = {record["id"]: record for record in reviewed(self.snapshot)}

    def test_every_golden_route_and_shortfall(self):
        self.assertEqual({k: (v["gap"], v["action"]) for k, v in self.cases.items()}, EXPECTED)

    def test_reservations_holds_and_confirmation(self):
        self.assertEqual(self.cases["PO-176"]["available"], 8)
        self.assertEqual(self.cases["PO-162"]["available"], 6)
        self.assertEqual(self.cases["PO-205"]["counted"], 0)

    def test_qualified_partial_recovery_and_cost_ceiling(self):
        self.assertEqual(self.cases["PO-104"]["remaining"], 22)
        self.assertEqual(self.cases["PO-104"]["cost"], 480)
        self.assertFalse(self.cases["PO-170"]["can_approve"])

    def test_rejects_incompatible_and_late_options(self):
        self.assertIn("Qualification failed", self.cases["PO-119"]["options"][0]["reasons"])
        self.assertIn("Arrives after the need date", self.cases["PO-188"]["options"][0]["reasons"])

    def test_available_even_without_supplier_confirmation(self):
        record = deepcopy(self.snapshot["cases"][3])
        record["stock"] = 40
        revised = review(record, self.snapshot["as_of"], self.snapshot["revision"])
        self.assertEqual(revised["action"], "monitor")
        self.assertNotEqual(revised["revision"], self.cases["PO-141"]["revision"])

    def test_bounded_agent_returns_only_cited_facts(self):
        model = RecordedModel({"tool": "inspect_constraints"}, {"decision": "qualified_spares", "emphasis": "policy"})
        result = analyse(self.cases["PO-104"], model)
        self.assertEqual(result["status"], "accepted")
        self.assertEqual(result["evidence"], ["policy", "demand", "gap", "mitigation"])
        self.assertEqual(result["trace"][0]["tool"], "inspect_constraints")

    def test_unknown_tool_fails_to_manual_review(self):
        result = analyse(self.cases["PO-104"], RecordedModel({"tool": "submit_order"}))
        self.assertEqual(result["status"], "manual_review")
        self.assertEqual(result["trace"], [])

    def test_different_decision_and_unretrieved_fact_rejected(self):
        for change in [
            {"decision": "expedite_existing", "emphasis": "policy"},
            {"decision": "qualified_spares", "emphasis": "arrival"},
        ]:
            with self.subTest(change=change):
                result = analyse(self.cases["PO-104"], RecordedModel({"tool": "inspect_constraints"}, change))
                self.assertEqual(result["status"], "manual_review")
                self.assertEqual(result["decision"], "qualified_spares")

    def test_unrelated_but_known_tool_defers_to_manual_review(self):
        result = analyse(self.cases["PO-119"], RecordedModel({"tool": "inspect_receipts"}))
        self.assertEqual(result["status"], "manual_review")
        self.assertEqual(result["trace"], [])

    def test_model_failure_leaves_deterministic_decision(self):
        model = RecordedModel()
        with patch.object(model, "generate", side_effect=TimeoutError):
            result = analyse(self.cases["PO-141"], model)
        self.assertEqual(result["status"], "manual_review")
        self.assertEqual(result["decision"], "verify_feed")

    def test_saved_replay_matches_current_data(self):
        result = json.loads((PROJECT / "output" / "replay.json").read_text())
        self.assertEqual(result["cases"], reviewed(self.snapshot))
        self.assertEqual(result["digest"], digest(result["cases"]))


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "test.sqlite3"
        self.ledger = Ledger(self.path)
        self.cases = {record["id"]: record for record in reviewed(load_snapshot())}
        self.case = self.cases["PO-104"]
        self.command = {
            "command_id": "fixture-001", "version": 0, "revision": self.case["revision"],
            "actor": "Quality", "state": "approved", "reason": "Spare stock passes compatibility checks.",
        }

    def test_approval_replay_survives_restart(self):
        first = self.ledger.decide(self.case, self.command)
        second = Ledger(self.path).decide(self.case, self.command)
        self.assertEqual(first, second)
        self.assertEqual(first["version"], 1)
        self.assertEqual(first["recoverable"], 12)
        self.assertEqual(digest(list(self.cases.values()), self.ledger.current())["approved_recovery"], 12)

    def test_conflicting_retry_is_rejected(self):
        self.ledger.decide(self.case, self.command)
        with self.assertRaises(DecisionError):
            self.ledger.decide(self.case, {**self.command, "reason": "Another request"})

    def test_stale_case_and_review_are_rejected(self):
        with self.assertRaises(DecisionError):
            self.ledger.decide(self.case, {**self.command, "revision": "old"})
        self.ledger.decide(self.case, self.command)
        with self.assertRaises(DecisionError):
            self.ledger.decide(self.case, {**self.command, "command_id": "next-stale"})

    def test_wrong_role_and_unsafe_alternative_are_rejected(self):
        with self.assertRaises(DecisionError):
            self.ledger.decide(self.case, {**self.command, "actor": "Procurement"})
        blocked = self.cases["PO-170"]
        with self.assertRaises(DecisionError):
            self.ledger.decide(blocked, {**self.command, "actor": blocked["owner"], "revision": blocked["revision"]})

    def test_hold_preserves_audit_and_does_not_count_as_recovery(self):
        self.ledger.decide(self.case, self.command)
        hold = {**self.command, "command_id": "second-001", "version": 1, "state": "held"}
        record = self.ledger.decide(self.case, hold)
        self.assertEqual(record["version"], 2)
        self.assertEqual(record["recoverable"], 0)
        self.assertEqual(digest(list(self.cases.values()), self.ledger.current())["approved_recovery"], 0)


try:
    from google import genai
except ImportError:
    genai = None


@unittest.skipIf(genai is None, "Install requirements-vertex.txt to check the Vertex adapter contract")
class VertexTests(unittest.TestCase):
    def test_package_builds_structured_vertex_request(self):
        from supplyops.agent import TOOL_SCHEMA

        with patch.object(genai, "Client") as client:
            models = client.return_value.__enter__.return_value.models
            models.generate_content.return_value.text = '{"tool": "inspect_receipts"}'
            self.assertEqual(Vertex("configured-model", "fixture-project", "global").generate("fixture", TOOL_SCHEMA),
                             {"tool": "inspect_receipts"})
            self.assertEqual(client.call_args.kwargs["project"], "fixture-project")
            self.assertTrue(client.call_args.kwargs["vertexai"])
            self.assertEqual(client.call_args.kwargs["location"], "global")
            self.assertEqual(client.call_args.kwargs["http_options"].timeout, 30000)
            config = models.generate_content.call_args.kwargs["config"]
            self.assertEqual(config.response_mime_type, "application/json")
            self.assertEqual(config.response_json_schema, TOOL_SCHEMA)
