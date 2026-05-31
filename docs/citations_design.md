# Citations Design

## Overview

agentic-bi-copilot uses the Anthropic Citations API to attach machine-verifiable provenance
to every statement in a BI answer. The source documents are dbt metric definitions loaded
from `bi_metrics.yml`, not retrieved chunks — so the citation path is deterministic and
auditable.

## From dbt schema.yml to Citation documents

The `insight_generation` node converts each `MetricDefinition` into an Anthropic Citations
API document before calling `messages.create`. The conversion is one-to-one:

```python
def metric_to_citation_doc(m: MetricDefinition) -> dict:
    content = (
        f"Metric: {m.name}\n"
        f"Label: {m.label}\n"
        f"Description: {m.description}\n"
        f"Calculation: {m.calculation}\n"
        f"Source table: {m.source_table}\n"
        f"Grain: {m.grain}\n"
    )
    return {"type": "document", "title": m.name, "content": content}
```

All metric documents are passed in the `documents` list of the `messages.create` call.
Claude is instructed to cite every factual claim in the answer.

## MetricDefinition YAML format

Each metric is defined as a top-level entry in `dbt_project/models/bi_metrics.yml`:

```yaml
metrics:
  - name: total_revenue
    label: Total Revenue
    description: >
      Sum of ss_net_paid across all completed store transactions.
    calculation: SUM(ss_net_paid)
    source_table: SNOWFLAKE_SAMPLE_DATA.TPCDS_SF10TCL.STORE_SALES
    grain: transaction
    time_column: d_date
    dimensions: [s_store_name, s_state, i_category, i_brand]
```

Fields:

| Field | Type | Purpose |
|---|---|---|
| `name` | str | Machine identifier, used as `metric_name` in `AgentState` |
| `label` | str | Human-readable name shown in the UI |
| `description` | str | Prose passed to Claude as citation document content |
| `calculation` | str | SQL expression or aggregate; shown in cited spans |
| `source_table` | str | Fully-qualified Snowflake table |
| `grain` | str | `transaction`, `customer`, `store`, `day` |
| `time_column` | str | Column used for date filtering |
| `dimensions` | list[str] | Columns available for GROUP BY in generated SQL |

## Citation document dict format

The exact dict passed to the Anthropic API:

```python
{
    "type": "document",
    "title": "total_revenue",           # metric name
    "content": "Metric: total_revenue\nLabel: Total Revenue\n..."
}
```

The `content` field is a newline-delimited plaintext serialisation of all `MetricDefinition`
fields. Keeping it plain text (rather than JSON or YAML) maximises the probability that the
model produces character-level citations that align with the prose answer.

## How CharLocationCitation maps to CitedSpan

The Anthropic Citations API returns `CharLocationCitation` objects with byte offsets into the
document content string. The `insight_generation` node maps these back to `CitedSpan`:

```python
@dataclass
class CitedSpan:
    text: str                    # the span of the answer that is cited
    cited_text: str              # the exact substring from the metric document
    metric_name: str             # which metric document was cited
    start_char_index: int        # start offset in document content
    end_char_index: int          # end offset in document content
```

This mapping is lossless: `cited_text` is the verbatim slice
`document_content[start_char_index:end_char_index]`, so downstream consumers can verify
citations without calling the API again.

## Why CitationContractError (zero citations = rejected, not warned)

The `insight_generation` node raises `CitationContractError` when the Citations API returns
an answer with zero citations:

```python
if not citations:
    raise CitationContractError("Answer produced zero citations — rejecting.")
```

This is an error, not a warning, because:

1. **BI governance requires auditability.** An uncited revenue figure is indistinguishable
   from a hallucination. Finance and compliance teams cannot accept answers they cannot trace.
2. **Silent degradation is worse than a visible failure.** If citation is merely warned, it
   will be silently missing in production for edge-case inputs. Making it a hard contract
   failure ensures the issue surfaces in CI (eval-smoke) rather than in a user's dashboard.
3. **The contract is achievable.** Every metric definition document contains the calculation,
   description, and source table; there is always something to cite. A zero-citation result
   indicates a prompt regression, not an inherent limitation.

The `CitationContractError` triggers the LangGraph error edge, which routes to
`response_assembly` with a structured error answer. The user sees a clear "unable to answer"
message rather than an uncited claim.

## BI governance value

The full citation chain provides end-to-end auditability for every answer:

```
User sees:  "Q4 2003 revenue was $1.2 B"
              |
              v
CitedSpan.cited_text = "Calculation: SUM(ss_net_paid)"
              |
              v
MetricDefinition.source_table = "TPCDS_SF10TCL.STORE_SALES"
              |
              v
dbt model: fct_sales.sql  ->  SELECT SUM(ss_net_paid) FROM store_sales JOIN date_dim ...
              |
              v
Snowflake:  SNOWFLAKE_SAMPLE_DATA.TPCDS_SF10TCL.STORE_SALES  (raw TPC-DS data)
```

This chain means any analyst can follow a cited number back to the exact SQL calculation and
the exact source table row set — a property that generic RAG systems do not provide.
