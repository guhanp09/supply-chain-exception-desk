import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.pilot_report import render_report
from supplyops.pilot import pilot_readout, reconcile_pilot
from supplyops.planning import PROJECT, load_snapshot, reviewed


class PilotTest(unittest.TestCase):
    def setUp(self):
        self.audit = json.loads((PROJECT / "data" / "pilot-audit.json").read_text())
        self.queue = reviewed(load_snapshot())

    def test_missing_critical_case_holds_pilot_with_an_owner(self):
        result = pilot_readout(self.audit, self.queue)
        self.assertEqual(result["decision"], "Hold rollout")
        self.assertEqual(result["missing"][0]["id"], "PO-216")
        self.assertEqual(result["missing"][0]["owner"], "Supply Operations")
        self.assertEqual(result["gates"][0]["value"], "10/11 cases")
        self.assertEqual(result["gates"][1]["value"], "4/5 cases")
        self.assertEqual(result["gates"][3]["value"], "5/5 tests")
        self.assertFalse(result["disagreement"])

    def test_source_reconciliation_and_controls_must_all_pass(self):
        audit = {**self.audit, "expected_cases": self.audit["expected_cases"][:-1]}
        example = reconcile_pilot(audit, self.queue, [{"name": "Review policy", "passed": True}])
        self.assertEqual(example["decision"], "Promote read-only pilot")
        unsafe = reconcile_pilot(audit, self.queue, [{"name": "Unsafe role", "passed": False}])
        self.assertEqual(unsafe["decision"], "Hold rollout")
        changed = [{**self.queue[0], "gap": self.queue[0]["gap"] + 1}, *self.queue[1:]]
        self.assertEqual(reconcile_pilot(audit, changed, [{"name": "Policy", "passed": True}])["disagreement"], [changed[0]["id"]])

    def test_duplicate_ids_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "unique case IDs"):
            reconcile_pilot(self.audit, [*self.queue, self.queue[0]], [])

    def test_rendered_brief_matches_published_readout(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            render_report(path)
            visible = (path / "pilot-readout.html").read_text()
            scorecard = json.loads((path / "pilot-readout.json").read_text())
            self.assertIn(scorecard["decision"], visible)
            self.assertIn(scorecard["missing"][0]["id"], visible)
