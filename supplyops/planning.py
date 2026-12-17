"""Deterministic case arithmetic, option screening, and reporting."""
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
ACTION_LABEL = {
    "monitor": "Monitor the confirmed receipt",
    "verify_feed": "Confirm the supplier commitment",
    "escalate": "Escalate the unmet commitment",
}


def load_snapshot(path=PROJECT / "data" / "snapshot.json"):
    with path.open(encoding="utf-8") as source:
        snapshot = json.load(source)
    ids = [case["id"] for case in snapshot["cases"]]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate purchase-order ID")
    return snapshot


def review(case, as_of, source_revision):
    need_by = date.fromisoformat(case["need_by"])
    days_left = (need_by - date.fromisoformat(as_of)).days
    available = max(0, case["stock"] - case["reserved"] - case["held"])
    eta_counts = case["feed"] == "confirmed" and case["eta"] and as_of <= case["eta"] <= case["need_by"]
    counted = case["inbound"] if eta_counts else 0
    gap = max(0, case["requested"] - available - counted)
    severity = "Critical" if gap and days_left <= 2 else "Watch" if gap else "Covered"
    checked = []
    for option in case["options"]:
        reasons = [
            message for condition, message in (
                (not option["qualified"], "Qualification failed"),
                (option["arrival"] > case["need_by"], "Arrives after the need date"),
                (option["arrival"] < as_of, "Arrival date has already passed"),
                (option["units"] <= 0, "Recovers zero units"),
                (option["cost"] > case["budget"], "Exceeds approval limit"),
            ) if condition
        ]
        checked.append({**option, "eligible": not reasons, "reasons": reasons})
    candidates = sorted(
        (option for option in checked if option["eligible"]),
        key=lambda option: (-min(gap, option["units"]), option["cost"], option["arrival"], option["id"]),
    )
    alternative = candidates[0] if gap and case["feed"] == "confirmed" and candidates else None
    default = "monitor" if not gap else "verify_feed" if case["feed"] != "confirmed" else "escalate"
    action = alternative["id"] if alternative else default
    label = alternative["label"] if alternative else ACTION_LABEL[action]
    owner = alternative["owner"] if alternative else "Procurement" if default == "verify_feed" else "Planning"
    recoverable = min(gap, alternative["units"]) if alternative else 0
    sla_due = date.fromisoformat(as_of) + timedelta(days=0 if severity == "Critical" else 1)
    facts = {
        "demand": f'{case["requested"]} units needed by {case["need_by"]}.',
        "available": f'{available} usable units after {case["reserved"]} reserved and {case["held"]} held units.',
        "arrival": f'{counted} inbound units counted before need date. Feed {case["feed"]}, ETA {case["eta"] or "unconfirmed"}.',
        "gap": f"{gap} units uncovered after available stock and counted receipts.",
        "policy": f'Approval limit INR {case["budget"]:,}. Proposed action owner {owner}.',
        "mitigation": f"{label}. {recoverable} recoverable units and {gap - recoverable} still uncovered.",
        "qualification": " ".join([f'{option["label"]} — {", ".join(option["reasons"]) or "allowed"}.' for option in checked]) or "No qualified alternative in the snapshot.",
    }
    revision_source = json.dumps([source_revision, as_of, case], sort_keys=True).encode()
    return {
        **case, "as_of": as_of, "revision": sha256(revision_source).hexdigest()[:16],
        "days_left": days_left, "available": available, "counted": counted, "gap": gap,
        "severity": severity, "options": checked, "action": action, "label": label, "owner": owner,
        "recoverable": recoverable, "remaining": gap - recoverable, "cost": alternative["cost"] if alternative else 0,
        "sla_due": sla_due.isoformat(), "facts": facts, "can_approve": bool(alternative),
    }


def reviewed(snapshot):
    cases = [review(case, snapshot["as_of"], snapshot["revision"]) for case in snapshot["cases"]]
    return sorted(cases, key=lambda case: (case["gap"] == 0, case["days_left"], -case["gap"], case["id"]))


def digest(cases, decisions=None):
    decisions = decisions or {}
    critical = [case for case in cases if case["severity"] == "Critical"]
    approved = [
        case for case in cases
        if decisions.get(case["id"], {}).get("state") == "approved"
        and decisions[case["id"]]["revision"] == case["revision"]
    ]
    return {
        "critical": len(critical), "uncovered": sum(case["gap"] for case in cases),
        "pending_recovery": sum(case["recoverable"] for case in cases if case not in approved),
        "approved_recovery": sum(case["recoverable"] for case in approved),
        "approved_cost": sum(case["cost"] for case in approved),
        "attention": [
            {"id": case["id"], "title": case["title"], "owner": case["owner"],
             "decision": case["label"], "due": case["sla_due"]}
            for case in critical
        ],
    }
