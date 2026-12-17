# Exception review evaluation

The gold set contains ten authored purchasing exceptions representing missing confirmations, shared reservations, overdue components, late arrivals, qualification, cost authority, quality holds, partial mitigation, covered demand and a cost tie-break. All ten deterministic shortfalls and proposed decisions matched the independent expected values encoded in the evaluator.

| Replay configuration | Relevant evidence tool | Valid structured output |
| --- | ---: | ---: |
| First Qwen prompt with every read tool available | 5 / 10 | 10 / 10 |
| Revised Qwen prompt with clearer tool instructions | 6 / 10 | 10 / 10 |
| Revised prompt with case-scoped evidence routes and validation | 10 / 10 | 10 / 10 |

The final run used **Qwen3 4B locally through Ollama 0.15.4**, with two sequential model calls per accepted case and a **2.04 second** median across ten cases. The constrained configuration narrows the selection set based on policy and validates each tool name and returned field. The final figure measures evidence routing in this bounded workflow. Generalisation to unseen supply exceptions requires a fresh sample. The authored cases were used during development. A fresh shadow sample and independent rating are the proposed next validation.

The application verifies numeric facts in deterministic outputs. The agent confirms the supplied action code and chooses a relevant fact reference, with no access to review writes. If a provider is unavailable or a field fails validation, the workflow retains the policy calculation and returns manual review. Tests cover missing receipts, accounting for reservations, stale review rejection, retry protection, owner mismatch, manual fallback and a mock Vertex AI structured request.

Local Python 3.12 tests passed. Browser QA exercised the public replay layout, queue, decision evidence, read-only model trace and downloaded executive brief. It also ran local live inference, approved and held a qualified recovery, and checked the rollup and 390-pixel layout. The Cloud Run Dockerfile configures a read-only app. Cloud deployment and real Vertex inference remain outside this evaluation.

[Final raw replay](../output/replay.json) · [Evaluator](../scripts/evaluate.py) · [Automated checks](../tests/test_workflow.py)
