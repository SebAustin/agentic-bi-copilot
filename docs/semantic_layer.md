# Semantic Layer

## Overview

The semantic layer is the bridge between natural-language BI questions and Snowflake SQL. It
is defined in `dbt_project/models/bi_metrics.yml` and serves two consumers:

1. **Snowflake Cortex Analyst** — uses the YAML to generate syntactically correct,
   semantically grounded SQL without a bespoke prompt.
2. **Anthropic Citations API** — each metric definition becomes a Citation document so
   generated answers are traceable back to a specific calculation and source table.

---

## The five core metrics

### 1. `total_revenue`

**Label:** Total Revenue

**What it measures:** The total amount paid by customers across all completed store
transactions in a given period and/or dimension slice.

**Calculation:**
```sql
SUM(ss_net_paid)
```

**Source table:** `STORE_SALES` (joined to `DATE_DIM`, `STORE`, `ITEM` for filtering and
grouping).

**Typical questions:**
- "What was total revenue in Q4 2003?"
- "Which state had the highest revenue last year?"
- "Compare revenue by product category."

---

### 2. `avg_order_value`

**Label:** Average Order Value

**What it measures:** The mean revenue per transaction basket. A transaction basket is
identified by `ss_ticket_number` — all line items with the same ticket number belong to one
shopping trip.

**Calculation:**
```sql
SUM(ss_net_paid) / NULLIF(COUNT(DISTINCT ss_ticket_number), 0)
```

**Source table:** `STORE_SALES`.

**Typical questions:**
- "What is the average order value by store?"
- "Which product category has the highest average basket size?"

---

### 3. `customer_ltv`

**Label:** Customer Lifetime Value

**What it measures:** The total historical spend by each customer across all transactions.
This is a historical (not predictive) LTV computed from `STORE_SALES`.

**Calculation:**
```sql
SUM(ss_net_paid)  -- grouped by c_customer_sk
```

**Source tables:** `STORE_SALES` joined to `CUSTOMER` on `ss_customer_sk = c_customer_sk`.

**Typical questions:**
- "Who are the top 10 customers by lifetime value?"
- "What is the average LTV across all customers?"
- "Which customers spent more than $10,000 total?"

---

### 4. `return_rate`

**Label:** Return Rate

**What it measures:** The proportion of store sales revenue that was returned, expressed as
a decimal (e.g. `0.08` = 8% return rate).

**Calculation:**
```sql
SUM(sr_return_amt) / NULLIF(SUM(ss_net_paid), 0)
```

**Source tables:** `STORE_SALES` left-joined to `STORE_RETURNS` on
`(ss_item_sk = sr_item_sk AND ss_ticket_number = sr_ticket_number)`.

**Typical questions:**
- "Which store has the highest return rate?"
- "What is the average return rate by product category?"
- "Which stores had a return rate above 10% in 2003?"

---

### 5. `store_performance`

**Label:** Store Performance Score

**What it measures:** A composite ranking metric that combines total revenue and return rate
to produce a single performance score per store. Used for rankings and comparisons rather
than absolute dollar figures.

**Calculation:**
```sql
SUM(ss_net_paid) * (1 - SUM(sr_return_amt) / NULLIF(SUM(ss_net_paid), 0))
-- i.e. revenue adjusted downward for returns
```

**Source tables:** `STORE_SALES`, `STORE_RETURNS`, `STORE`, `DATE_DIM`.

**Typical questions:**
- "What were the top 5 stores by performance last quarter?"
- "Show store performance ranking for 2003."
- "Which stores improved performance year-over-year?"

---

## How `bi_metrics.yml` feeds Cortex Analyst

Snowflake Cortex Analyst consumes a semantic model file (in Snowflake's YAML format) that
describes tables, columns, and metrics. `bi_metrics.yml` is the source of truth that is
either:

- Uploaded directly as a Snowflake stage file and referenced in the Cortex Analyst REST API
  call, **or**
- Compiled by dbt's MetricFlow integration into Snowflake's native semantic layer.

The `sql_generation` node calls the Cortex Analyst REST endpoint:

```
POST /api/v2/cortex/analyst/message
{
  "messages": [{"role": "user", "content": "<natural language question>"}],
  "semantic_model_file": "@BI_COPILOT_STAGE/bi_metrics.yml"
}
```

Cortex Analyst returns a SQL statement grounded in the metric definitions. This SQL is then
executed by `SnowflakeExecutor` in the `execution` node.

### Why a semantic layer instead of a raw prompt

1. **Correctness:** Column names, join keys, and aggregation expressions are defined once in
   YAML, not duplicated in prompts. Schema changes only need to be made in one place.
2. **Consistency:** The same `SUM(ss_net_paid)` definition is used whether the question
   comes from a human or the eval harness.
3. **Auditability:** The MetricDefinition that Cortex Analyst used is the same document that
   the Citations API cites, giving an unbroken chain from answer to data.
