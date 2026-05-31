# Consolidated Dashboard

`make dashboard` (`python -m agentic_bi.build_dashboard --limit 5`) runs the
agent over the eval questions and publishes **one** Tableau workbook containing a
worksheet per non-empty result plus a single fixed-size dashboard. It then prints
a build report grading the workbook against an efficiency + clarity ruleset.

## What it produces

```mermaid
flowchart LR
    R[query results] --> K{single value?}
    K -- yes --> KPI["KPI scorecard<br/>(big formatted number)"]
    K -- no --> BAR["top-N bar chart<br/>(≤15 marks, NULLs dropped)"]
    KPI --> D[one fixed-size dashboard<br/>+ takeaway title band]
    BAR --> D
    D --> REP[build report]
```

![Consolidated dashboard — KPI scorecards + top-N chart](img/dashboard.png)

*One workbook: avg-transactions and lowest-quarter / top-category render as KPI
scorecards; top-15 customers by revenue render as a bar chart (NULLs dropped).*

## Enterprise rules enforced

| Rule | Implementation |
|---|---|
| Push work upstream | Aggregation/joins run in Snowflake via Cortex SQL; Tableau only renders results |
| One extract per sheet | `.hyper` per worksheet; rows trimmed to only the viz columns (hide unused fields) |
| Smart measure | `_viz_fields` skips surrogate keys (`*_SK`/`*_ID`/`*_KEY`); prefers revenue/amount/total-named numeric columns |
| KPI for scalars | Single-value results render as a Text-mark big number (e.g. `4.76T (Sports)`), not a one-bar chart |
| Top-N ranking | Multi-row results sorted by measure, capped at 15 marks; NULL/blank dimension members dropped |
| Number formatting | KPI values formatted K/M/B/T in Python; bar axes rely on Tableau's native abbreviation |
| Data-to-ink | Field-label chrome hidden; value labels only when marks ≤15 and magnitude < 1e6 |
| Consistency | Uniform 9 pt font, single colorblind-safe hue, no decorative Color encoding |
| Hierarchy | Takeaway title band on top; KPI tiles get a short band, charts share the rest |
| Fixed size | 1200×800 dashboard (caches better, no per-client re-layout) |

The printed report lists worksheets-per-dashboard and marks-per-view against
their thresholds (warn / hard-fail), the clarity-pass checklist, any violations,
and the top optimisation opportunities. The build exits non-zero on a hard-fail.

## TWB generation notes

The workbook is hand-authored as a `.twb` zipped into a `.twbx` with the embedded
`.hyper` extracts. Tableau Cloud is strict about the XML:

- Datasource connection must be **federated → hyper**:
  `<connection class='federated'><named-connections><named-connection><connection class='hyper' dbname='Data/Extracts/dsN.hyper' schema='Extract'/>…`.
  A flat `class='hyper'` or `class='textscan'` connection fails the Cloud parser
  with `400011`.
- Dashboard zones must use `type='layout-basic'` / `type='layout-flow'`. The
  `type-v2` variant triggers an opaque `500000: Forbidden` server crash on
  publish.
- KPI Text-mark encoding must be datasource-qualified:
  `<text column='[federated.dsN].[none:KPI:nk]'/>` with empty `<rows/><cols/>`.
- Publish a raw `.hyper` directly as a **published data source**
  (`server.datasources.publish`, `ALLOWED_FILE_EXTENSIONS` includes `hyper`); no
  `.tdsx` wrapper required.

## Known limitations

- **Bar order is alphabetical, not descending.** Tableau silently ignores
  hand-written sort XML (`<sort class='computed'>`) on publish, the same way it
  drops `type-v2`. The top-N *selection* is correct; the displayed *order* is
  A→Z. Workarounds: rank-prefixed dimension labels, or a verified sort element.
- **No `$`/currency axis format.** Tableau's per-field number-format attribute
  could not be verified, so KPI values are formatted via Python strings and bar
  axes use Tableau's automatic K/M/B/T abbreviation.
- **No guided-entry landing dashboard.** With ≤4 small sheets a single overview
  with a takeaway title is sufficient; a multi-dashboard nav with buttons was not
  added (higher TWB-XML risk for little gain at this scale).
