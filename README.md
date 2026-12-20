# Supply Chain Exception Desk

An AngularJS and Python application that reviews material shortages against build dates. It calculates usable stock, rejects ineligible or late options, assigns an escalation owner and asks a generative agent to cite relevant planning facts.

**[Open the live replay](https://guhanp09.github.io/supply-chain-exception-desk/#PO-104)** · **[Program rollout and decision memo](docs/rollout.md)** · **[Evaluation](docs/evaluation.md)**

![A gasket shortage in the exception desk](docs/preview.png)

## Review the rollout decision

**[Compare three release decisions](https://guhanp09.github.io/supply-chain-exception-desk/handoff.html)** · [Cloud Run function and tests](cloud_review/README.md)

A critical order disappears from the queue. Restoring it with the wrong quantity brings coverage back to 100% while leaving two units unaccounted for. Compare the resulting decisions and see who needs to act. The interactive briefing uses saved responses from the Python Functions Framework.

The [pilot decision brief](https://guhanp09.github.io/supply-chain-exception-desk/pilot-readout.html) reconciles the queue against an independently authored synthetic audit register. It captured all ten available rows and surfaced one missing critical case in the 11-case register. The release decision is **hold** because critical coverage is four of five. The brief names the upstream owner and recheck date, alongside five real policy checks executed on an isolated review ledger.

The same scorecard is available from the read-only container at **GET /api/pilot-readout**. [Pilot audit fixture](data/pilot-audit.json) · [Scope and acceptance gates](docs/rollout.md)

## Review the gasket shortage

Open **PO-104**. Four condenser variants need 36 kits. Two are usable and the inbound order misses the build date. A qualified spare lot recovers 12 kits for ₹480 and leaves 22 uncovered. Expediting an unaffected order recovers zero. Quality owns review of the spare lot. The executive brief keeps the residual risk visible.

Open **PO-119** to see the system reject a cheaper substitute with the wrong voltage. **PO-141** asks for a supplier commitment when the feed lacks one. Each case exposes the planning facts, qualified options and recorded agent trace. Public replay is read-only. The local app supports role-labelled approvals and holds in SQLite.

This is an independent, AI-assisted build with synthetic purchasing data. The gasket and voltage scenarios derive from two documented findings in [PartsGraph](https://github.com/guhanp09/partsgraph/blob/d948ab515620ce45136fbdca2663c68c61b17d5a/reports/analysis.md). The application has no supplier, ERP or factory connection.

## Run locally

Requires Python 3.12 and Node 22. Run from the repository root.

~~~bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
npm ci --ignore-scripts
python -m scripts.build_site
python -m uvicorn supplyops.server:from_environment --factory --host 127.0.0.1 --port 8717
~~~

Open http://127.0.0.1:8717/#PO-104. Pick Quality as the simulated reviewer, enter a reason and approve or hold. Each write checks the planning revision and expected review version. A command ID protects against duplicate processing. Production identity would require single sign-on and verified roles.

For live local inference, start Ollama, pull **qwen3:4b** and choose **Run agent**. The public replay uses recorded responses and requires no model credential. When inference fails, the planning facts remain available for manual review.

~~~bash
ollama pull qwen3:4b
python -m scripts.evaluate --live --output /tmp/live-replay.json
~~~

### Optional Gemini on Vertex AI

Install **requirements-vertex.txt**. With authorised Application Default Credentials and scoped Vertex AI permissions, start the local application with:

~~~bash
SUPPLYOPS_PROVIDER=vertex \
SUPPLYOPS_PROJECT=your-project \
SUPPLYOPS_LOCATION=global \
SUPPLYOPS_MODEL=your-enabled-model \
python -m uvicorn supplyops.server:from_environment --factory --host 127.0.0.1 --port 8717
~~~

This path can incur cloud charges. The SDK request is contract-tested with a mock. The recorded results come from Qwen on Ollama. The Dockerfile packages the application in read-only mode for Cloud Run or local container testing.

## Architecture

1. A fixed snapshot supplies need dates, stock, reservations, holds, confirmed receipts, cost limits and qualification. Python derives each shortfall and ranks eligible options including partial recovery.
2. The model selects a policy-permitted read-only tool and then references a fact returned by that tool. The application checks both references. Planning arithmetic, eligibility and spending limits come from the deterministic policy.
3. AngularJS renders the queue, planning facts, agent trace and executive brief. In local mode, a simulated reviewer can transparently approve or hold an eligible mitigation. SQLite persists the versioned decision.
4. GitHub Pages serves static recorded evidence with AngularJS 1.8.3 and a same-origin content policy. AngularJS is a legacy dependency isolated in this synthetic case. The rollout memo describes a migration boundary. [AngularJS upstream](https://github.com/angular/angular.js)

## Verify

~~~bash
python -m pip install -r requirements-vertex.txt
python -m unittest discover -s tests -v
python -m scripts.evaluate --output /tmp/verified-replay.json
npm ci --ignore-scripts
python -m scripts.build_site
~~~

The deterministic replay compares 10 authored gold cases with the planning outputs. The recorded Qwen run reports separate tool-selection and output checks. [Inputs](data/snapshot.json) · [Replay data](output/replay.json) · [Tests](tests/test_workflow.py) · [Build workflow](.github/workflows/pages.yml)
