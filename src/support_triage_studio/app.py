"""FastAPI app: /health, /triage, /config, /scenarios, /tools, /ui."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from .agent import TriageAgent
from .config import StudioConfig
from .config_store import (
    DEFAULT_PATH,
    export_json,
    import_json,
    list_configs,
    load_config,
    save_config,
)
from .identifiers import test_identifier
from .tools import ToolRegistry
from .tracing import list_traces

BASE = Path(__file__).resolve().parents[2]
SCENARIOS_PATH = BASE / "data" / "scenarios.json"

app = FastAPI(title="Support Triage Studio", version="0.1.0")
_config: StudioConfig = load_config()
_agent = TriageAgent(_config)


def get_agent() -> TriageAgent:
    return _agent


def _reload(cfg: StudioConfig) -> None:
    global _config, _agent
    _config, _agent = cfg, TriageAgent(cfg)


class TriageRequest(BaseModel):
    ticket_text: str = Field(min_length=1)
    use_mock: bool = True


class ToolTestRequest(BaseModel):
    tool: str
    identifiers: dict[str, list[str]] = Field(default_factory=dict)


class Scenario(BaseModel):
    id: str
    name: str = ""
    ticket_text: str
    expected_category: str
    expected_identifiers: dict[str, list[str]] = Field(default_factory=dict)
    expected_tools: list[str] = Field(default_factory=list)
    expected_outcome: str = "answer"


def _load_scenarios() -> list[dict]:
    if not SCENARIOS_PATH.exists():
        return []
    return json.loads(SCENARIOS_PATH.read_text())


def _save_scenarios(scenarios: list[dict]) -> None:
    SCENARIOS_PATH.write_text(json.dumps(scenarios, indent=2))


def _run_scenario(agent: TriageAgent, sc: dict) -> dict:
    result = agent.triage(sc["ticket_text"])
    got_ids = result.identifiers
    checks = {
        "category": result.category == sc["expected_category"],
        "identifiers": all(
            set(got_ids.get(k, [])) >= set(v) for k, v in sc.get("expected_identifiers", {}).items()
        ),
        "tools": set(result.tools_tried) == set(sc.get("expected_tools", [])),
        "outcome": result.outcome == sc.get("expected_outcome", "answer"),
    }
    # Grounded-answer check: an "answer" must cite tool evidence, unless
    # its category is auto_answer (e.g. feature requests).
    auto = next((c for c in agent.config.categories if c.name == result.category), None)
    checks["grounded"] = (
        bool(result.evidence) or (auto is not None and auto.escalation_rule == "auto_answer")
        if result.outcome == "answer" else True
    )
    return {"id": sc["id"], "name": sc.get("name", ""), "checks": checks,
            "passed": all(checks.values()), "actual": result.to_dict()}


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "config": _config.name, "version": _config.version,
            "categories": len(_config.categories), "tools": len(_config.tools)}


@app.post("/triage")
def triage(req: TriageRequest) -> dict:
    return get_agent().triage(req.ticket_text, use_mock=req.use_mock).to_dict()


@app.get("/config")
def get_config() -> dict:
    return _config.model_dump(mode="json")


@app.put("/config")
def put_config(payload: dict) -> dict:
    try:
        cfg = StudioConfig.model_validate(payload)
    except Exception as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    save_config(cfg, DEFAULT_PATH)
    _reload(cfg)
    return {"status": "saved", "name": cfg.name, "version": cfg.version}


@app.get("/config/export")
def export_config() -> JSONResponse:
    return JSONResponse(content=json.loads(export_json(_config)))


@app.get("/config/list")
def list_config_files() -> dict:
    return {"configs": list_configs()}


@app.post("/config/import")
def import_config(payload: dict) -> dict:
    try:
        cfg = import_json(json.dumps(payload))
    except Exception as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    save_config(cfg, DEFAULT_PATH)
    _reload(cfg)
    return {"status": "imported", "name": cfg.name}


@app.get("/scenarios")
def list_scenarios() -> dict:
    return {"scenarios": _load_scenarios()}


@app.post("/scenarios")
def add_scenario(sc: Scenario) -> dict:
    scenarios = _load_scenarios()
    if any(s["id"] == sc.id for s in scenarios):
        raise HTTPException(status_code=409, detail=f"scenario {sc.id} already exists")
    scenarios.append(sc.model_dump())
    _save_scenarios(scenarios)
    return {"status": "added", "id": sc.id}


@app.delete("/scenarios/{scenario_id}")
def delete_scenario(scenario_id: str) -> dict:
    scenarios = [s for s in _load_scenarios() if s["id"] != scenario_id]
    _save_scenarios(scenarios)
    return {"status": "deleted", "id": scenario_id}


@app.post("/scenarios/run")
def run_scenarios(payload: dict | None = None) -> dict:
    scenarios = _load_scenarios()
    only = (payload or {}).get("id")
    if only:
        scenarios = [s for s in scenarios if s["id"] == only]
        if not scenarios:
            raise HTTPException(status_code=404, detail=f"scenario {only} not found")
    results = [_run_scenario(get_agent(), s) for s in scenarios]
    passed = sum(r["passed"] for r in results)
    return {"total": len(results), "passed": passed, "failed": len(results) - passed,
            "results": results}


@app.get("/tools")
def list_tools() -> dict:
    return {"tools": ToolRegistry(_config).list_tools()}


@app.post("/tools/test")
def test_tool(req: ToolTestRequest) -> dict:
    registry = ToolRegistry(_config)
    tool = registry.tools.get(req.tool)
    if not tool:
        raise HTTPException(status_code=404, detail=f"unknown tool {req.tool}")
    return registry.execute_mock(tool, req.identifiers).to_dict()


@app.post("/identifiers/test")
def test_identifier_endpoint(payload: dict) -> dict:
    name, sample = payload.get("name"), payload.get("sample", "")
    ident = next((i for i in _config.identifiers if i.name == name), None)
    if not ident:
        raise HTTPException(status_code=404, detail=f"unknown identifier {name}")
    return test_identifier(ident, sample)


@app.get("/traces")
def traces(limit: int = 20) -> dict:
    return {"traces": list_traces(limit)}


@app.get("/ui")
def ui() -> FileResponse:
    return FileResponse(BASE / "static" / "index.html", media_type="text/html")


@app.get("/")
def root() -> dict:
    return {"service": "Support Triage Studio", "ui": "/ui", "health": "/health"}
