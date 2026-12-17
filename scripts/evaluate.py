"""Replay actual planning scenarios and capture structured model outputs."""
import argparse
from collections import Counter
import json
from pathlib import Path
import statistics
from time import perf_counter

from supplyops.agent import analyse, provider
from supplyops.planning import digest, load_snapshot, reviewed

EXPECTED = {
    "PO-104": (34, "qualified_spares"),
    "PO-119": (8, "approved_expedite"),
    "PO-133": (0, "monitor"),
    "PO-141": (7, "verify_feed"),
    "PO-162": (9, "qualified_replacement"),
    "PO-170": (8, "escalate"),
    "PO-176": (1, "reserved_transfer"),
    "PO-188": (14, "escalate"),
    "PO-191": (10, "ground_transfer"),
    "PO-205": (4, "verify_feed"),
}

EXPECTED_TOOLS = {
    "PO-104": {"inspect_receipts", "inspect_constraints"},
    "PO-119": {"inspect_constraints"},
    "PO-133": {"inspect_receipts", "inspect_commitment"},
    "PO-141": {"inspect_receipts"},
    "PO-162": {"inspect_receipts"},
    "PO-170": {"inspect_constraints"},
    "PO-176": {"inspect_receipts"},
    "PO-188": {"inspect_commitment"},
    "PO-191": {"inspect_constraints"},
    "PO-205": {"inspect_receipts"},
}


def relevant_tools(records):
    return sum(
        bool(record["trace"]) and record["trace"][0].get("tool") in EXPECTED_TOOLS[case_id]
        for case_id, record in records.items()
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("output/replay.json"))
    args = parser.parse_args()
    cases = reviewed(load_snapshot())
    records = {}
    for case in cases:
        assert (case["gap"], case["action"]) == EXPECTED[case["id"]], case
        if args.live:
            start = perf_counter()
            record = analyse(case, provider())
            record["elapsed_ms"] = round((perf_counter() - start) * 1000)
            print(case["id"], record["status"], record.get("reason", ""), record["elapsed_ms"], flush=True)
            records[case["id"]] = record
    results = {
        "cases": cases, "digest": digest(cases), "traces": records, "mode": "replay",
        "evaluation": {
            "planning_gold_matches": len(cases), "planning_gold_total": len(EXPECTED),
            "model_status": dict(Counter(record["status"] for record in records.values())),
            "relevant_tool_routes": relevant_tools(records),
            "tool_route_total": len(records),
            "median_ms": round(statistics.median(record["elapsed_ms"] for record in records.values())) if records else None,
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(results["evaluation"]))


if __name__ == "__main__":
    main()
