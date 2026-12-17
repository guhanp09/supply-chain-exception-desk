"""A bounded, two-step generative AI workflow with read-only tools."""
from dataclasses import dataclass
import json
import os
from urllib.request import Request, urlopen

TOOL_FACTS = {
    "inspect_receipts": ("available", "arrival"),
    "inspect_constraints": ("qualification", "policy"),
    "inspect_commitment": ("demand", "gap"),
}
TOOL_SCHEMA = {
    "type": "object",
    "properties": {"tool": {"type": "string", "enum": list(TOOL_FACTS)}},
    "required": ["tool"], "additionalProperties": False,
}


@dataclass
class Ollama:
    model: str = "qwen3:4b"
    endpoint: str = "http://127.0.0.1:11434"
    name: str = "ollama"

    def generate(self, prompt, schema):
        body = {
            "model": self.model, "messages": [{"role": "user", "content": prompt}],
            "format": schema, "think": False, "stream": False,
            "options": {"temperature": 0, "num_predict": 180, "num_ctx": 4096, "seed": 42},
        }
        request = Request(
            self.endpoint.rstrip("/") + "/api/chat",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urlopen(request, timeout=30) as response:
            message = json.load(response)["message"]["content"]
        return json.loads(message)


@dataclass
class Vertex:
    model: str
    project: str
    location: str
    name: str = "vertex"

    def generate(self, prompt, schema):
        from google import genai
        from google.genai import types

        config = types.GenerateContentConfig(
            temperature=0, response_mime_type="application/json", response_json_schema=schema,
        )
        with genai.Client(
            vertexai=True, project=self.project, location=self.location,
            http_options=types.HttpOptions(timeout=30000),
        ) as client:
            response = client.models.generate_content(model=self.model, contents=prompt, config=config)
        return json.loads(response.text)


def provider():
    selected = os.getenv("SUPPLYOPS_PROVIDER", "ollama")
    if selected == "vertex":
        return Vertex(
            os.environ["SUPPLYOPS_MODEL"], os.environ["SUPPLYOPS_PROJECT"], os.environ["SUPPLYOPS_LOCATION"],
        )
    if selected == "ollama":
        return Ollama(os.getenv("SUPPLYOPS_MODEL", "qwen3:4b"))
    raise ValueError("SUPPLYOPS_PROVIDER must be ollama or vertex")


def allowed_routes(case):
    if case["feed"] != "confirmed" or case["held"]:
        return ["inspect_receipts"]
    if case["days_left"] < 0:
        return ["inspect_commitment"]
    rejected = {reason for option in case["options"] for reason in option["reasons"]}
    if rejected & {"Qualification failed", "Exceeds approval limit"}:
        return ["inspect_constraints"]
    if sum(option["eligible"] for option in case["options"]) > 1:
        return ["inspect_constraints"]
    if not case["gap"]:
        return ["inspect_receipts", "inspect_commitment"]
    if len(case["options"]) > 1:
        return ["inspect_receipts", "inspect_constraints"]
    return ["inspect_receipts"]


def analyse(case, model):
    trace = []
    fact_ids = ("demand", "gap", "mitigation")
    result = {"source": model.name, "model": model.model, "decision": case["action"]}
    try:
        routes = allowed_routes(case)
        schema = {
            **TOOL_SCHEMA,
            "properties": {"tool": {"type": "string", "enum": routes}},
        }
        selection = model.generate(
            "Select a read-only tool that explains the immediate blocker. Apply the first matching rule. "
            "1. A missing or unconfirmed supplier feed or a quality hold needs inspect_receipts. "
            "2. An overdue commitment needs inspect_commitment. "
            "3. A qualification or approval-limit rejection, or a choice between two eligible routes, "
            "needs inspect_constraints. 4. Otherwise use inspect_receipts for usable supply and dates. "
            f'Case {case["title"]}. Feed {case["feed"]}. Held units {case["held"]}. '
            f'Days to need date {case["days_left"]}. Eligible route count '
            f'{sum(option["eligible"] for option in case["options"])}. '
            f'Option checks {case["facts"]["qualification"]}',
            schema,
        )
        tool = selection["tool"]
        if set(selection) != {"tool"} or tool not in routes:
            raise ValueError("Tool outside the permitted routes")
        evidence_ids = (*fact_ids, *TOOL_FACTS[tool])
        evidence = {key: case["facts"][key] for key in evidence_ids}
        trace.append({"tool": tool, "returned": list(TOOL_FACTS[tool])})
        schema = {
            "type": "object", "properties": {
                "decision": {"type": "string", "enum": [case["action"]]},
                "emphasis": {"type": "string", "enum": list(TOOL_FACTS[tool])},
            }, "required": ["decision", "emphasis"], "additionalProperties": False,
        }
        draft = model.generate(
            "Review the trusted evidence below. Confirm the supplied decision ID and pick the source field "
            "that best explains the decision. Return only JSON matching the schema. The human owner approves changes. "
            f'Decision {case["action"]}. Evidence {json.dumps(evidence, ensure_ascii=False)}',
            schema,
        )
        if set(draft) != {"decision", "emphasis"} or draft["decision"] != case["action"]:
            raise ValueError("Decision outside allowed policy")
        if draft["emphasis"] not in TOOL_FACTS[tool]:
            raise ValueError("Reference outside the tool response")
        trace.append({"decision": draft["decision"], "evidence": draft["emphasis"]})
        return {**result, "status": "accepted", "trace": trace, "evidence": list(dict.fromkeys([draft["emphasis"], *fact_ids]))}
    except (OSError, ValueError, KeyError, TypeError, ImportError, AttributeError) as error:
        return {**result, "status": "manual_review", "trace": trace,
                "reason": type(error).__name__, "evidence": list(fact_ids)}
