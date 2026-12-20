# Order reconciliation and escalation

[Compare three decision briefs](https://guhanp09.github.io/supply-chain-exception-desk/handoff.html) · [Requests and responses](https://guhanp09.github.io/supply-chain-exception-desk/handoff.json) · [Five release checks](../supplyops/pilot.py)

A restored row can make a dashboard look complete while hiding a shortage. The pilot sponsor needs to know which order is wrong, what the discrepancy means, who should fix it and when the next decision is due.

| Feed for the same planning day | Result | Decision |
| --- | --- | --- |
| Initial ten records | PO-216 is absent. The audit register lists six units short. Only four of five critical orders appear. | Keep the existing process. Supply Operations must reconcile the order today. |
| Row restored with the wrong quantity | All eleven rows appear. The queue shows four units short and the register shows six. | Keep the hold. Confirm quantity and severity with the owner. |
| Quantity and severity reconciled | All five release checks pass, including simulated approval and retry controls. | Request sponsor approval for read-only use at the next checkpoint. |

The first feed comes from the original synthetic purchasing data. Two alternative inputs test recovery. The public page replays the exact response bodies returned by a Google Cloud Run function tested through the Python Functions Framework. The function runs locally and in CI. No active cloud service, order system or messaging service is connected. This independent, AI-assisted demonstration uses synthetic data.

## How to reproduce the decision

From the repository root, use a fresh Python 3.12 environment.

~~~bash
python -m pip install -r cloud_review/requirements.txt
python -m unittest cloud_review.test_review -v
python -m cloud_review.replay
python -m cloud_review.package /tmp/exception-function
python -c 'import json; print(json.dumps(json.load(open("_site/handoff.json"))["missing"]["request"]))' > /tmp/exception-input.json
cd /tmp/exception-function
functions-framework --target review_orders --host 127.0.0.1 --port 8087
~~~

The package command requires an unused directory. It includes the entry point, the framework dependency, four Python modules and the two synthetic input files. Submit a feed from a second shell.

~~~bash
curl --fail --header 'Content-Type: application/json' --data-binary @/tmp/exception-input.json http://127.0.0.1:8087/
~~~

The first request returns HTTP 200 with a hold recommendation. A valid business exception is a successful check. An invalid request returns a 4xx response without a recommendation. If a control cannot run, keep the existing process and escalate to Engineering. [Google Cloud function entry points](https://docs.cloud.google.com/run/docs/write-functions) · [Python Functions Framework](https://github.com/GoogleCloudPlatform/functions-framework-python)

## Operational boundaries

The function compares a complete submitted queue to a fixed reference register. Each row contains an order ID, shortfall and severity. Ownership, policy and checks come from the package. The handler rejects duplicate IDs, mismatched dates, oversized payloads, invalid quantities and unrecognised fields. It reruns the five approval checks against an isolated synthetic ledger and delegates the release decision to the same reconciliation code as the original pilot brief. Every critical discrepancy has a same-day action. A corrected feed still requires a human decision. Identical inputs produce the same response without writing orders or issuing notifications.

The design deliberately separates the agent’s choice of evidence from the checks that can stop a rollout. The agent cannot clear a discrepancy. CI compares an isolated source package with the walkthrough, including the hold after a seemingly successful row recovery. Before a real pilot, establish authoritative versioned feeds, service identity, case ownership, receipt tracking, audit retention and an approved process for missed handoffs. Track review time and unresolved critical orders against the current process before expansion.
