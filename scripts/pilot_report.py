"""Generate a shareable HTML decision brief and its machine-readable scorecard."""
from html import escape
import json
from pathlib import Path

from supplyops.pilot import pilot_readout
from supplyops.planning import PROJECT, load_snapshot, reviewed


def render_report(out: Path):
    audit = json.loads((PROJECT / "data" / "pilot-audit.json").read_text(encoding="utf-8"))
    report = pilot_readout(audit, reviewed(load_snapshot()))
    (out / "pilot-readout.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    gates = "\n".join(
        '<tr><th scope="row">{name}</th><td>{value}</td><td>{acceptance}</td><td class="{state}">{label}</td></tr>'.format(
            name=escape(row["name"]), value=escape(row["value"]), acceptance=escape(row["acceptance"]),
            state="pass" if row["passed"] else "fail", label="Pass" if row["passed"] else "Hold",
        ) for row in report["gates"]
    )
    escalation = "\n".join(
        f'<li><strong>{escape(row["id"])}</strong> · {row["shortage"]} uncovered units · '
        f'{escape(row["owner"])} · {"Critical" if row["critical"] else "Review"}</li>'
        for row in report["missing"]
    )
    checks = "\n".join(
        f'<li>{escape(check["name"])} <strong>{"Passed" if check["passed"] else "Failed"}</strong></li>'
        for check in report["checks"]
    )
    if any(row["critical"] for row in report["missing"]):
        summary = "The audit register identifies a critical shortage absent from the queue. Resolve that source mismatch before moving beyond shadow use."
    elif report["decision"] == "Hold rollout":
        summary = "One or more gates need review. Resolve the failed gates before moving beyond shadow use."
    else:
        summary = "All gates passed on this synthetic scenario. The decision owner can review promotion to a read-only pilot."
    escalation = escalation or "<li>Every audited case is in the queue.</li>"
    decision = escape(report["decision"])
    scope = escape(report["scope"])
    date = escape(report["snapshot"])
    next_review = escape(report["next_review_by"])
    owner = escape(report["decision_owner"])
    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Pilot decision brief</title><link rel="stylesheet" href="pilot.css">
</head>
<body>
<nav><a href="index.html">← Exception queue</a><a href="pilot-readout.json">Scorecard data</a></nav>
<main>
  <header><p>{scope} · {date}</p><h1>Pilot decision brief</h1></header>
  <section class="decision" aria-labelledby="decision">
    <h2 id="decision">{decision}</h2>
    <p>{escape(summary)}</p>
    <dl><div><dt>Decision owner</dt><dd>{owner}</dd></div><div><dt>Review by</dt><dd>{next_review}</dd></div></dl>
  </section>
  <section aria-labelledby="gates">
    <h2 id="gates">Release gates</h2>
    <div class="table"><table>
    <thead><tr><th scope="col">Gate</th><th scope="col">Result</th><th scope="col">Acceptance</th><th scope="col">Status</th></tr></thead>
    <tbody>{gates}</tbody>
    </table></div>
  </section>
  <section aria-labelledby="escalation"><h2 id="escalation">Escalate missing cases</h2><ul>{escalation}</ul>
  <p>Reconcile the source IDs and shortage quantities, re-run the checks, then record the release decision with the owner.</p></section>
  <section aria-labelledby="checks"><h2 id="checks">Controls exercised</h2><ul>{checks}</ul></section>
  <footer>Independent simulation. The audit register is an authored test fixture. Approval checks use an isolated local ledger.</footer>
</main>
</body>
</html>"""
    (out / "pilot-readout.html").write_text(html, encoding="utf-8")
