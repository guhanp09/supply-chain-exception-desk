"""Versioned, idempotent review records for a trusted local operator."""
from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3

ROLES = {"Planning", "Procurement", "Quality", "Finance"}


class DecisionError(ValueError):
    pass


class Ledger:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS decisions (
                    command_id TEXT PRIMARY KEY, case_id TEXT NOT NULL, version INTEGER NOT NULL,
                    payload TEXT NOT NULL, result TEXT NOT NULL, UNIQUE(case_id, version)
                )"""
            )

    def current(self):
        with closing(sqlite3.connect(self.path)) as conn:
            rows = conn.execute("SELECT result FROM decisions ORDER BY case_id, version").fetchall()
        records = [json.loads(row[0]) for row in rows]
        return {record["case_id"]: record for record in records}

    def decide(self, case, command):
        with closing(sqlite3.connect(self.path, isolation_level=None)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            fingerprint = json.dumps({"case": case["id"], **command}, sort_keys=True)
            duplicate = conn.execute(
                "SELECT payload, result FROM decisions WHERE command_id = ?", (command["command_id"],)
            ).fetchone()
            if duplicate:
                if duplicate[0] != fingerprint:
                    raise DecisionError("Command ID already used for another request")
                return json.loads(duplicate[1])
            row = conn.execute(
                "SELECT version FROM decisions WHERE case_id = ? ORDER BY version DESC LIMIT 1",
                (case["id"],),
            ).fetchone()
            version = row[0] if row else 0
            if command["revision"] != case["revision"] or command["version"] != version:
                raise DecisionError("Planning snapshot or review changed. Refresh before deciding.")
            if command["state"] not in {"approved", "held"} or command["actor"] not in ROLES:
                raise DecisionError("Invalid review state or role")
            if command["actor"] != case["owner"]:
                raise DecisionError("Review requires the listed case owner")
            if command["state"] == "approved" and not case["can_approve"]:
                raise DecisionError("Only a qualified, in-budget mitigation can be approved")
            if not command["reason"].strip():
                raise DecisionError("Record a reason for the decision")
            result = {
                **command, "case_id": case["id"], "version": version + 1,
                "action": case["action"], "recorded_at": datetime.now(timezone.utc).isoformat(),
                "recoverable": case["recoverable"] if command["state"] == "approved" else 0,
            }
            conn.execute(
                "INSERT INTO decisions VALUES (?, ?, ?, ?, ?)",
                (command["command_id"], case["id"], version + 1, fingerprint, json.dumps(result)),
            )
            return result
