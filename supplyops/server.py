"""Local application interface and read-only cloud replay."""
import json
import os
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from supplyops.agent import analyse, provider
from supplyops.decisions import DecisionError, Ledger
from supplyops.planning import PROJECT, digest, load_snapshot, reviewed

SITE = PROJECT / "_site"


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid")
    command_id: str = Field(min_length=8, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")
    revision: str = Field(min_length=16, max_length=16, pattern=r"^[a-f0-9]+$")
    version: int = Field(ge=0)
    state: Literal["approved", "held"]
    actor: Literal["Planning", "Procurement", "Quality", "Finance"]
    reason: str = Field(min_length=1, max_length=600)


def create_app(site=SITE, ledger_path=None, readonly=False, model_factory=provider):
    app = FastAPI(title="Supply chain exception desk")
    cases = reviewed(load_snapshot())
    case_index = {case["id"]: case for case in cases}
    public_results = json.loads((PROJECT / "output" / "replay.json").read_text(encoding="utf-8"))
    ledger = None if readonly else Ledger(ledger_path or PROJECT / "review.sqlite3")

    def lookup(case_id):
        if case_id not in case_index:
            raise HTTPException(status_code=404, detail="Case unavailable")
        return case_index[case_id]

    @app.get("/api/bootstrap")
    def bootstrap():
        states = ledger.current() if ledger else {}
        return {
            **public_results, "mode": "replay" if readonly else "local", "states": states,
            "cases": cases, "digest": digest(cases, states),
        }

    @app.get("/api/pilot-readout")
    def readout():
        return json.loads((site / "pilot-readout.json").read_text(encoding="utf-8"))

    @app.post("/api/cases/{case_id}/analyse")
    def run_analysis(case_id: str):
        if readonly:
            raise HTTPException(status_code=403, detail="Inference is disabled in public replay")
        case = lookup(case_id)
        try:
            return analyse(case, model_factory())
        except (KeyError, ValueError) as error:
            raise HTTPException(status_code=503, detail="Model configuration unavailable") from error

    @app.post("/api/cases/{case_id}/decision")
    def record_decision(case_id: str, command: Command):
        if ledger is None:
            raise HTTPException(status_code=403, detail="Review writes are disabled in public replay")
        case = lookup(case_id)
        try:
            return ledger.decide(case, command.model_dump())
        except DecisionError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error

    @app.get("/", response_class=HTMLResponse)
    def index():
        page = (site / "index.html").read_text(encoding="utf-8")
        return page if readonly else page.replace(
            'name="app-mode" content="replay"', 'name="app-mode" content="local"',
        )

    app.mount("/", StaticFiles(directory=site, html=True), name="review")
    return app


def from_environment():
    return create_app(readonly=os.getenv("SUPPLYOPS_MODE") == "replay")
