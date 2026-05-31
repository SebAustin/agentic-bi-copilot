from __future__ import annotations

from pathlib import Path

import pytest

from agentic_bi.tools.metric_registry import MetricDefinition, MetricRegistry


@pytest.fixture
def registry() -> MetricRegistry:
    schema = Path("tests/fixtures/sample_metric_schema.yml")
    return MetricRegistry(schema)


def test_load_returns_two_metrics(registry: MetricRegistry) -> None:
    metrics = registry.load()
    assert len(metrics) == 2
    assert "total_revenue" in metrics
    assert "avg_order_value" in metrics


def test_load_returns_metric_definition_type(registry: MetricRegistry) -> None:
    metrics = registry.load()
    assert isinstance(metrics["total_revenue"], MetricDefinition)


def test_as_citation_documents_format(registry: MetricRegistry) -> None:
    docs = registry.as_citation_documents()
    assert len(docs) == 2
    doc = docs[0]
    assert doc["type"] == "document"
    assert doc["citations"] == {"enabled": True}
    assert "text" in doc["source"]["data"]
    assert "Metric:" in doc["source"]["data"]


def test_find_relevant_by_name(registry: MetricRegistry) -> None:
    results = registry.find_relevant("total revenue last quarter")
    names = [m.name for m in results]
    assert "total_revenue" in names


def test_find_relevant_fallback(registry: MetricRegistry) -> None:
    results = registry.find_relevant("xyzzy unrelated question")
    assert len(results) == 2


def test_metric_name_from_index(registry: MetricRegistry) -> None:
    registry.load()
    name = registry.metric_name_from_index(0)
    assert name == "total_revenue"


def test_metric_name_from_index_out_of_range(registry: MetricRegistry) -> None:
    registry.load()
    assert registry.metric_name_from_index(99) == "unknown"
