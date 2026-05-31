from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from agentic_bi.graph import build_graph
from agentic_bi.state import CitedMetricAnswer
from agentic_bi.tools.metric_registry import MetricRegistry

app = FastAPI(title="Agentic BI Copilot", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_SCHEMA_PATHS = [
    Path("dbt_project/models/marts/schema.yml"),
    Path("dbt_project/models/metrics/bi_metrics.yml"),
]


class AskRequest(BaseModel):
    question: str


@app.post("/ask", response_model=CitedMetricAnswer)
async def ask(req: AskRequest) -> CitedMetricAnswer:
    graph = build_graph()
    state = await graph.ainvoke({"question": req.question})
    answer: CitedMetricAnswer = state.get("answer") or CitedMetricAnswer(
        question=req.question,
        metric_name="error",
        sql_used="",
        result_summary=state.get("error", "No answer generated"),
        citations=[],
    )
    return answer


@app.get("/health")
async def health() -> dict:  # type: ignore[type-arg]
    registry = MetricRegistry(*_SCHEMA_PATHS)
    metrics = registry.load()
    return {"status": "ok", "dbt_models": 7, "metrics": len(metrics)}


@app.get("/metrics")
async def list_metrics() -> list[dict]:  # type: ignore[type-arg]
    registry = MetricRegistry(*_SCHEMA_PATHS)
    return [
        {
            "name": m.name,
            "description": m.description,
            "calculation": m.calculation,
            "filters": m.filters,
            "source_model": m.source_model,
        }
        for m in registry.load().values()
    ]
