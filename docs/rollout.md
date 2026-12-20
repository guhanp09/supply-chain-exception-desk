# Supply operations rollout decision

## Decision for the program sponsor

**Hold rollout.** The first audit found four of five critical orders. Supply Operations must reconcile PO-216 and rerun all five checks before asking the sponsor for approval. [Audit evidence](https://guhanp09.github.io/supply-chain-exception-desk/pilot-readout.html) · [Compare two recovery scenarios](https://guhanp09.github.io/supply-chain-exception-desk/handoff.html)

If the checks pass and the sponsor approves, start a read-only shadow pilot with one site and one purchase-order feed. Keep orders and supplier commitments in the system of record. A planner or buyer reviews the exception queue daily and records the decision in the existing workflow.

In the gasket case, Quality can approve recovery of 12 kits while Planning revises the build sequence for the 22-kit residual. Procurement verifies late commitments. The executive brief should continue to show the residual shortage after approval because receipt is unconfirmed.

## Dependency order and owners

| Gate | Accountable owner | Prerequisites | Decision and evidence |
| --- | --- | --- | --- |
| Source readiness | Data engineering | Snapshot schema, case identifiers, due dates, reservations and feed freshness | Reconcile stock and due dates against source. Flag stale commitments for supplier verification. |
| Policy correctness | Planning lead and Quality | Inventory availability, qualification, authority limits and SLAs | Validate shortage arithmetic and hard blocks. Reconcile shared inventory before adding sites. |
| Agent evaluation | AI and platform lead | Gold cases, tool contract, deadlines and policy validator | Compare evidence relevance and review time with the rules-only view. Route validation failures to manual review. |
| Operator readiness | Operations lead | Site owners, role access, training and queue escalation | Sample shadow cases with two raters. Review disagreements and owner handoffs. |
| Release readiness | Sponsor with Security | Identity, audit retention, service health, recovery drill and rollback | Approve continued read-only use. Require a separate launch decision for any order writeback. |

## Pilot measures

Queue coverage is exceptions surfaced divided by eligible exceptions in a source reconciliation. Measure due-date and shortfall agreement separately. Record median and 90th percentile time from queue entry to human decision. Report overdue decisions and unresolved commitments by owning function. Report agreement between both raters on the lead evidence field.

Proposed thresholds for the pilot are 100% agreement on critical shortfall arithmetic, zero invalid approvals, at least 95% case coverage, and at least 90% relevant-evidence agreement over 100 recent cases. Look for at least 20% improvement in median review time while holding critical misses flat. These are pilot criteria. Establish the baseline and obtain access approval before measurement.

## Operating cadence and failure handling

Planning starts each day with case reconciliation. Procurement owns missing confirmations. Quality owns qualified-material decisions. Escalate an open Critical case on the same planning day. The weekly sponsor brief names the overdue cases, owners, residual units and decisions required.

If a feed fails, pin the last reconciled snapshot, mark its age and route affected commitments for manual verification. If inference fails, keep deterministic stock math available. If approval identity or retry behaviour fails, disable writes and inspect the journal. On a model or rule update, compare the new decisions with the last accepted run before broadening the pilot.

## Technical trade-offs

The agent only selects evidence. The planner and reviewer retain calculation and decision authority. AngularJS 1.8.3 is isolated in one small interface. To migrate, preserve the versioned API contract, port the queue and details separately to supported Angular, then run the same stale-review, approval and accessibility checks. Production also needs identity, durable audit storage, data retention and reconciliation across the upstream ordering system.

[Planning policy](../supplyops/planning.py) · [Decision journal](../supplyops/decisions.py) · [Operating demo](https://guhanp09.github.io/supply-chain-exception-desk/#PO-104)
