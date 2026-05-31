from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict


class MetricDefinition(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    description: str
    calculation: str
    filters: list[str] = []
    source_model: str
    raw_yaml: str


class MetricRegistry:
    def __init__(self, *schema_paths: Path) -> None:
        self._paths = schema_paths
        self._metrics: dict[str, MetricDefinition] | None = None

    def load(self) -> dict[str, MetricDefinition]:
        if self._metrics is not None:
            return self._metrics
        metrics: dict[str, MetricDefinition] = {}
        for path in self._paths:
            if not path.exists():
                continue
            data = yaml.safe_load(path.read_text())
            for m in data.get("metrics", []):
                raw = yaml.dump(m, default_flow_style=False)
                metrics[m["name"]] = MetricDefinition(
                    name=m["name"],
                    description=m.get("description", ""),
                    calculation=m.get("calculation", ""),
                    filters=m.get("filters", []),
                    source_model=m.get("source_model", ""),
                    raw_yaml=raw,
                )
        self._metrics = metrics
        return metrics

    def as_citation_documents(self) -> list[dict]:  # type: ignore[type-arg]
        return [
            {
                "type": "document",
                "source": {
                    "type": "text",
                    "media_type": "text/plain",
                    "data": (
                        f"Metric: {m.name}\n"
                        f"Description: {m.description}\n"
                        f"Calculation: {m.calculation}\n"
                        f"Filters: {', '.join(m.filters)}\n"
                        f"Source model: {m.source_model}"
                    ),
                },
                "title": m.name,
                "citations": {"enabled": True},
            }
            for m in self.load().values()
        ]

    def find_relevant(self, question: str) -> list[MetricDefinition]:
        all_metrics = list(self.load().values())
        q_lower = question.lower()
        matches = [
            m
            for m in all_metrics
            if any(
                word in q_lower
                for word in m.name.lower().split("_") + m.description.lower().split()
            )
        ]
        return matches if matches else all_metrics

    def get_document_index(self, metric_name: str) -> int:
        names = list(self.load().keys())
        try:
            return names.index(metric_name)
        except ValueError:
            return 0

    def metric_name_from_index(self, index: int) -> str:
        names = list(self.load().keys())
        if 0 <= index < len(names):
            return names[index]
        return "unknown"
