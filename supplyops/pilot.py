"""Reconcile an independently labelled pilot register with the review queue."""
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from supplyops.decisions import DecisionError, Ledger


def _index(records):
    index = {record["id"]: record for record in records}
    if not index or len(index) != len(records):
        raise ValueError("A comparison requires unique case IDs")
    return index


def _approval_checks(cases):
    positive = next(case for case in cases if case["can_approve"])
    blocked = next(case for case in cases if not case["can_approve"] and case["gap"])
    command = {
        "command_id": "baseline-approval",
        "revision": positive["revision"],
        "version": 0,
        "state": "approved",
        "actor": positive["owner"],
        "reason": "Verified case from the synthetic pilot.",
    }
    alternate = next(role for role in ("Planning", "Procurement") if role != positive["owner"])
    rejection_cases = [
        ("Wrong approver", positive, {**command, "actor": alternate, "version": 1}),
        ("Stale snapshot", positive, {**command, "revision": "stale-revision", "version": 1}),
        ("Stale review", positive, command),
        ("Ineligible mitigation", blocked, {**command, "actor": blocked["owner"], "revision": blocked["revision"]}),
    ]
    with TemporaryDirectory() as work:
        ledger = Ledger(Path(work) / "pilot.sqlite3")
        first = ledger.decide(positive, command)
        results = [{"name": "Safe retry retains one decision", "passed": ledger.decide(positive, command) == first}]
        for number, (name, case, change) in enumerate(rejection_cases, 1):
            try:
                ledger.decide(case, {**change, "command_id": f"rejected-test-{number}"})
            except DecisionError:
                results.append({"name": name, "passed": True})
            else:
                results.append({"name": name, "passed": False})
    return results


def reconcile_pilot(audit, queue, checks):
    expected = _index(audit["expected_cases"])
    seen = _index(queue)
    missing = expected.keys() - seen.keys()
    unexpected = seen.keys() - expected.keys()
    included = expected.keys() & seen.keys()
    critical = {key for key, labels in expected.items() if labels["critical"]}
    disagreement = [
        key for key in sorted(included)
        if expected[key]["shortage"] != seen[key]["gap"]
        or expected[key]["critical"] != (seen[key]["severity"] == "Critical")
    ]
    coverage = len(included) / len(expected)
    critical_coverage = len(included & critical)
    failed = [check["name"] for check in checks if not check["passed"]]
    gates = [
        {"name": "Case coverage", "value": f"{len(included)}/{len(expected)} cases",
         "acceptance": f"At least {audit['minimum_coverage']:.0%}", "passed": coverage >= audit["minimum_coverage"]},
        {"name": "Critical case coverage", "value": f"{critical_coverage}/{len(critical)} cases",
         "acceptance": "Every critical case present", "passed": critical_coverage == len(critical)},
        {"name": "Shortage and severity agreement", "value": f"{len(included)-len(disagreement)}/{len(included)} matched",
         "acceptance": "All compared rows match", "passed": bool(included) and not disagreement},
        {"name": "Approval and retry controls", "value": f"{len(checks)-len(failed)}/{len(checks)} tests",
         "acceptance": "All controls pass", "passed": bool(checks) and not failed},
        {"name": "Source reconciliation", "value": f"{len(unexpected)} unexpected cases",
         "acceptance": "Zero unexpected IDs", "passed": not unexpected},
    ]
    due = date.fromisoformat(audit["snapshot"]) + timedelta(days=1)
    return {
        "scope": audit["scope"], "snapshot": audit["snapshot"], "gates": gates, "checks": checks,
        "decision": "Promote read-only pilot" if all(gate["passed"] for gate in gates) else "Hold rollout",
        "missing": [expected[key] for key in sorted(missing)],
        "unexpected": sorted(unexpected), "disagreement": disagreement,
        "next_review_by": due.isoformat(), "decision_owner": audit["source_owner"],
    }


def pilot_readout(audit, cases):
    return reconcile_pilot(audit, cases, _approval_checks(cases))
