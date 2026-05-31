from __future__ import annotations

import asyncio
import io
import json
import tempfile
import time
import zipfile
from pathlib import Path

import structlog

from agentic_bi.config import Settings
from agentic_bi.nodes.exceptions import TableauAuthError

log = structlog.get_logger(__name__)

_PROJECT_NAME = "agentic-bi-copilot"
_HYPER_REL = "Data/Extracts/data.hyper"


def _infer_columns(rows: list[dict]) -> dict[str, str]:  # type: ignore[type-arg]
    """Infer a Hyper SqlType tag per column by scanning all non-None values.

    Returns column_name -> one of: "bool", "big_int", "double", "text".
    """
    if not rows:
        return {}

    cols = list(rows[0].keys())
    types: dict[str, str] = {}
    for c in cols:
        saw_bool = saw_int = saw_float = saw_other = False
        for row in rows:
            v = row.get(c)
            if v is None:
                continue
            if isinstance(v, bool):
                saw_bool = True
            elif isinstance(v, int):
                saw_int = True
            elif isinstance(v, float):
                saw_float = True
            else:
                saw_other = True

        if saw_other:
            types[c] = "text"
        elif saw_bool and not (saw_int or saw_float):
            types[c] = "bool"
        elif saw_float:
            types[c] = "double"
        elif saw_int:
            types[c] = "big_int"
        else:  # all None
            types[c] = "text"
    return types


def _coerce(value: object, type_tag: str) -> object:
    if value is None:
        return None
    if type_tag == "big_int":
        return int(value)  # type: ignore[arg-type]
    if type_tag == "double":
        return float(value)  # type: ignore[arg-type]
    if type_tag == "bool":
        return bool(value)
    return str(value)


def _build_hyper(rows: list[dict], path: str) -> None:  # type: ignore[type-arg]
    """Write rows to a Hyper file at `path` with robust per-column typing."""
    from tableauhyperapi import (  # type: ignore[import-untyped]
        Connection,
        CreateMode,
        HyperProcess,
        Inserter,
        SqlType,
        TableDefinition,
        TableName,
        Telemetry,
    )

    col_types = _infer_columns(rows)
    cols = list(col_types.keys())

    sql_factory = {
        "bool": SqlType.bool,
        "big_int": SqlType.big_int,
        "double": SqlType.double,
        "text": SqlType.text,
    }

    table_def = TableDefinition(
        table_name=TableName("Extract", "Extract"),
        columns=[
            TableDefinition.Column(c, sql_factory[col_types[c]]())
            for c in cols
        ],
    )

    with HyperProcess(telemetry=Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU) as hyper:
        with Connection(hyper.endpoint, path, CreateMode.CREATE_AND_REPLACE) as conn:
            conn.catalog.create_schema_if_not_exists("Extract")
            conn.catalog.create_table_if_not_exists(table_def)
            with Inserter(conn, table_def) as inserter:
                for row in rows:
                    inserter.add_row([_coerce(row.get(c), col_types[c]) for c in cols])
                inserter.execute()


# ---------------------------------------------------------------------------
# Workbook (.twb) generation — federated->hyper datasource + auto bar/text viz
# ---------------------------------------------------------------------------

def _meta_type(tag: str) -> tuple[str, str, str]:
    """Return (datatype, local-type, remote-type-code) for Tableau metadata."""
    return {
        "big_int": ("integer", "integer", "5"),
        "double": ("real", "real", "5"),
        "bool": ("boolean", "boolean", "5"),
        "text": ("string", "string", "130"),
    }[tag]


def _build_twb(col_types: dict[str, str], caption: str) -> str:
    ds_name = "federated.ds0"
    conn_name = "hyper.conn0"
    cols = list(col_types.keys())

    dim = next((c for c in cols if col_types[c] == "text"), cols[0])
    measure = next((c for c in cols if col_types[c] in ("big_int", "double")), None)

    metadata_parts: list[str] = []
    column_parts: list[str] = []
    for c in cols:
        dt, lt, rt = _meta_type(col_types[c])
        is_measure = col_types[c] in ("big_int", "double")
        metadata_parts.append(
            f"""        <metadata-record class='column'>
          <remote-name>{c}</remote-name>
          <remote-type>{rt}</remote-type>
          <local-name>[{c}]</local-name>
          <parent-name>[Extract]</parent-name>
          <remote-alias>{c}</remote-alias>
          <ordinal>{cols.index(c)}</ordinal>
          <local-type>{lt}</local-type>
          <aggregation>{'Sum' if is_measure else 'Count'}</aggregation>
          <contains-null>true</contains-null>
        </metadata-record>"""
        )
        role = "measure" if is_measure else "dimension"
        qtype = "quantitative" if is_measure else "nominal"
        agg = " aggregation='Sum'" if is_measure else ""
        column_parts.append(
            f"      <column datatype='{dt}' name='[{c}]' role='{role}' type='{qtype}'{agg}/>"
        )

    metadata_xml = "\n".join(metadata_parts)
    columns_xml = "\n".join(column_parts)

    cols_shelf = f"[{ds_name}].[none:{dim}:nk]"
    rows_shelf = f"[{ds_name}].[sum:{measure}:qk]" if measure else ""
    measure_instance = (
        f"<column-instance column='[{measure}]' derivation='Sum' "
        f"name='[sum:{measure}:qk]' pivot='key' type='quantitative'/>"
        if measure
        else ""
    )
    mark_class = "Bar" if measure else "Text"

    return f"""<?xml version='1.0' encoding='utf-8' ?>
<workbook source-build='2023.3.0' source-platform='mac' version='18.1' xmlns:user='http://www.tableausoftware.com/xml/user'>
  <datasources>
    <datasource caption='{caption}' inline='true' name='{ds_name}' version='18.1'>
      <connection class='federated'>
        <named-connections>
          <named-connection caption='data' name='{conn_name}'>
            <connection class='hyper' dbname='{_HYPER_REL}' default-settings='yes' schema='Extract' server='' username=''/>
          </named-connection>
        </named-connections>
        <relation connection='{conn_name}' name='Extract' table='[Extract].[Extract]' type='table'/>
        <metadata-records>
{metadata_xml}
        </metadata-records>
      </connection>
{columns_xml}
    </datasource>
  </datasources>
  <worksheets>
    <worksheet name='Chart'>
      <table>
        <view>
          <datasources>
            <datasource caption='{caption}' name='{ds_name}'/>
          </datasources>
          <datasource-dependencies datasource='{ds_name}'>
{columns_xml}
            <column-instance column='[{dim}]' derivation='None' name='[none:{dim}:nk]' pivot='key' type='nominal'/>
            {measure_instance}
          </datasource-dependencies>
          <aggregation value='true'/>
        </view>
        <style/>
        <panes>
          <pane>
            <view>
              <breakdown value='auto'/>
            </view>
            <mark class='{mark_class}'/>
          </pane>
        </panes>
        <rows>{rows_shelf}</rows>
        <cols>{cols_shelf}</cols>
      </table>
    </worksheet>
  </worksheets>
  <windows source-height='30'>
    <window class='worksheet' name='Chart'>
      <cards>
        <edge name='left'>
          <strip size='160'>
            <card type='pages'/>
            <card type='filters'/>
            <card type='marks'/>
          </strip>
        </edge>
      </cards>
    </window>
  </windows>
</workbook>
"""


def _build_twbx(rows: list[dict], caption: str, hyper_path: str) -> bytes:  # type: ignore[type-arg]
    """Zip a hand-built workbook.twb + the prebuilt Hyper extract into a .twbx."""
    col_types = _infer_columns(rows)
    twb = _build_twb(col_types, caption)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("workbook.twb", twb)
        zf.write(hyper_path, _HYPER_REL)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Consolidated workbook: N datasources + N worksheets + one fixed-size dashboard
# (best-practice ruleset: extract per sheet, only viz columns kept, fixed size)
# ---------------------------------------------------------------------------

import re as _re

# Surrogate-key / id columns must NOT be charted as a measure (e.g. CUSTOMER_SK).
_KEY_RE = _re.compile(r"(_sk|_id|_key|_pk|_fk)$|^id$", _re.IGNORECASE)
_MEASURE_KW = (
    "revenue", "amount", "amt", "total", "sales", "sum", "count", "qty",
    "quantity", "avg", "average", "price", "value", "margin", "profit", "num",
)


def _viz_fields(col_types: dict[str, str]) -> tuple[str, str | None]:
    """Pick (dimension, measure) for a viz.

    Measure: prefer a non-key numeric column whose name reads like a metric
    (revenue/amount/...); never a surrogate key (CUSTOMER_SK etc.).
    Dimension: prefer a non-key text column.
    """
    cols = list(col_types.keys())
    numeric = [c for c in cols if col_types[c] in ("big_int", "double")]
    non_key_num = [c for c in numeric if not _KEY_RE.search(c)]
    measure = next((c for c in non_key_num if any(k in c.lower() for k in _MEASURE_KW)), None)
    measure = measure or (non_key_num[0] if non_key_num else (numeric[0] if numeric else None))

    text_cols = [c for c in cols if col_types[c] == "text"]
    dim = next((c for c in text_cols if not _KEY_RE.search(c)), None)
    dim = dim or (text_cols[0] if text_cols else None)
    if dim is None:
        dim = next((c for c in cols if c != measure), cols[0])
    return dim, measure


def _fmt_num(v: object) -> str:
    """Human/exec number formatting: 4_764_774_959_874 -> '4.76T', 52.447 -> '52.45'."""
    try:
        x = float(v)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return str(v)
    a = abs(x)
    for div, suf in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= div:
            return f"{x / div:,.2f}{suf}"
    return f"{int(x):,}" if x == int(x) else f"{x:,.2f}"


def _sanitize_sheet_name(title: str, used: set[str]) -> str:
    # Readable title: strip trailing '?', capitalize, truncate at a word boundary
    # (no mid-word cuts like "...among t"). Tableau names can't contain some chars.
    clean = "".join(ch for ch in title if ch.isalnum() or ch in " -_").strip()
    clean = clean.rstrip("?").strip()
    clean = (clean[0].upper() + clean[1:]) if clean else "Metric"
    if len(clean) > 55:
        clean = clean[:55].rsplit(" ", 1)[0] + "…"
    name = clean
    i = 2
    while name in used:
        name = f"{clean} ({i})"
        i += 1
    used.add(name)
    return name


def _ds_ws_blocks(idx: int, rows: list[dict], caption: str, ws_name: str) -> tuple[str, str]:  # type: ignore[type-arg]
    """Build (datasource_xml, worksheet_xml) for one result, keeping only viz columns."""
    col_types = _infer_columns(rows)
    dim, measure = _viz_fields(col_types)
    keep = [dim] + ([measure] if measure else [])  # R1.3: drop unused fields
    col_types = {c: col_types[c] for c in keep}

    ds_name = f"federated.ds{idx}"
    conn_name = f"hyper.conn{idx}"
    hyper_rel = f"Data/Extracts/ds{idx}.hyper"

    meta, coldefs = [], []
    for c in keep:
        dt, lt, rt = _meta_type(col_types[c])
        is_m = col_types[c] in ("big_int", "double")
        meta.append(
            f"""        <metadata-record class='column'>
          <remote-name>{c}</remote-name><remote-type>{rt}</remote-type>
          <local-name>[{c}]</local-name><parent-name>[Extract]</parent-name>
          <remote-alias>{c}</remote-alias><ordinal>{keep.index(c)}</ordinal>
          <local-type>{lt}</local-type><aggregation>{'Sum' if is_m else 'Count'}</aggregation>
          <contains-null>true</contains-null></metadata-record>"""
        )
        agg = " aggregation='Sum'" if is_m else ""
        role = "measure" if is_m else "dimension"
        qt = "quantitative" if is_m else "nominal"
        coldefs.append(f"      <column datatype='{dt}' name='[{c}]' role='{role}' type='{qt}'{agg}/>")

    coldefs_xml = "\n".join(coldefs)
    ds_xml = f"""    <datasource caption='{caption}' inline='true' name='{ds_name}' version='18.1'>
      <connection class='federated'>
        <named-connections>
          <named-connection caption='data' name='{conn_name}'>
            <connection class='hyper' dbname='{hyper_rel}' default-settings='yes' schema='Extract' server='' username=''/>
          </named-connection>
        </named-connections>
        <relation connection='{conn_name}' name='Extract' table='[Extract].[Extract]' type='table'/>
        <metadata-records>
{chr(10).join(meta)}
        </metadata-records>
      </connection>
{coldefs_xml}
    </datasource>"""

    cols_shelf = f"[{ds_name}].[none:{dim}:nk]"
    rows_shelf = f"[{ds_name}].[sum:{measure}:qk]" if measure else ""
    minst = (
        f"<column-instance column='[{measure}]' derivation='Sum' name='[sum:{measure}:qk]' pivot='key' type='quantitative'/>"
        if measure
        else ""
    )
    mark = "Bar" if measure else "Text"
    # R6.1 data-to-ink + R6.5 clarity: drop redundant field-label chrome, uniform 9pt
    # font (R6.2), and show value labels only when the mark count is small enough that
    # labels aid rather than clutter (R4.3 — per-mark labels are costly at scale).
    n_marks = len({r.get(dim) for r in rows}) if rows else 0
    # Labels only when few marks AND values are small enough to read raw; large
    # magnitudes (>=1e6) rely on the axis's K/M/B/T abbreviation instead of an
    # unformatted 13-digit label.
    max_abs = 0.0
    if measure:
        vals = [abs(float(r[measure])) for r in rows if isinstance(r.get(measure), (int, float))]
        max_abs = max(vals) if vals else 0.0
    show_labels = "true" if (n_marks <= 15 and max_abs < 1e6) else "false"
    ws_style = f"""        <style>
          <style-rule element='worksheet'>
            <format attr='display-field-labels' scope='cols' value='false' />
            <format attr='display-field-labels' scope='rows' value='false' />
            <format attr='font-size' value='9' />
          </style-rule>
          <style-rule element='mark'>
            <format attr='mark-labels-show' value='{show_labels}' />
          </style-rule>
        </style>"""
    ws_xml = f"""    <worksheet name='{ws_name}'>
      <table>
        <view>
          <datasources><datasource caption='{caption}' name='{ds_name}'/></datasources>
          <datasource-dependencies datasource='{ds_name}'>
{coldefs_xml}
            <column-instance column='[{dim}]' derivation='None' name='[none:{dim}:nk]' pivot='key' type='nominal'/>
            {minst}
          </datasource-dependencies>
          <aggregation value='true'/>
        </view>
{ws_style}
        <panes><pane><view><breakdown value='auto'/></view><mark class='{mark}'/></pane></panes>
        <rows>{rows_shelf}</rows>
        <cols>{cols_shelf}</cols>
      </table>
    </worksheet>"""
    return ds_xml, ws_xml


def _kpi_ds_ws_blocks(idx: int, display: str, caption: str, ws_name: str) -> tuple[str, str]:
    """Build (datasource, worksheet) for a single-value KPI scorecard (big number).

    `display` is a pre-formatted string (e.g. '4.76T  (Sports)') shown via a Text mark.
    """
    ds_name = f"federated.ds{idx}"
    conn_name = f"hyper.conn{idx}"
    hyper_rel = f"Data/Extracts/ds{idx}.hyper"
    col = "KPI"
    dt, lt, rt = _meta_type("text")
    meta = (
        f"        <metadata-record class='column'><remote-name>{col}</remote-name>"
        f"<remote-type>{rt}</remote-type><local-name>[{col}]</local-name>"
        f"<parent-name>[Extract]</parent-name><remote-alias>{col}</remote-alias>"
        f"<ordinal>0</ordinal><local-type>{lt}</local-type><aggregation>Count</aggregation>"
        f"<contains-null>true</contains-null></metadata-record>"
    )
    coldef = f"      <column datatype='{dt}' name='[{col}]' role='dimension' type='nominal'/>"
    ds_xml = f"""    <datasource caption='{caption}' inline='true' name='{ds_name}' version='18.1'>
      <connection class='federated'>
        <named-connections>
          <named-connection caption='data' name='{conn_name}'>
            <connection class='hyper' dbname='{hyper_rel}' default-settings='yes' schema='Extract' server='' username=''/>
          </named-connection>
        </named-connections>
        <relation connection='{conn_name}' name='Extract' table='[Extract].[Extract]' type='table'/>
        <metadata-records>
{meta}
        </metadata-records>
      </connection>
{coldef}
    </datasource>"""

    ws_xml = f"""    <worksheet name='{ws_name}'>
      <table>
        <view>
          <datasources><datasource caption='{caption}' name='{ds_name}'/></datasources>
          <datasource-dependencies datasource='{ds_name}'>
{coldef}
            <column-instance column='[{col}]' derivation='None' name='[none:{col}:nk]' pivot='key' type='nominal'/>
          </datasource-dependencies>
          <aggregation value='true'/>
        </view>
        <style>
          <style-rule element='worksheet'>
            <format attr='display-field-labels' scope='cols' value='false' />
            <format attr='display-field-labels' scope='rows' value='false' />
          </style-rule>
          <style-rule element='mark'>
            <format attr='mark-labels-show' value='true' />
            <format attr='font-size' value='28' />
          </style-rule>
        </style>
        <panes><pane><view/><mark class='Text'/><encodings><text column='[{ds_name}].[none:{col}:nk]'/></encodings></pane></panes>
        <rows/>
        <cols/>
      </table>
    </worksheet>"""
    return ds_xml, ws_xml


def build_dashboard_twbx(
    items: list[tuple[str, list[dict]]],  # type: ignore[type-arg]
    dash_title: str,
) -> tuple[bytes, list[str]]:
    """One .twbx: a datasource+worksheet per item + one fixed-size vertical dashboard.

    Returns (twbx_bytes, ordered worksheet names). Each item's rows are trimmed to
    only the dimension + measure used by its viz (R1.3 hide unused fields).
    """
    ds_blocks, ws_blocks, sheet_names, kinds = [], [], [], []
    hyper_files: list[tuple[str, str]] = []
    used: set[str] = set()
    top_n = 15  # R4.1 fewer marks + enterprise "top N" ranking

    for i, (title, rows) in enumerate(items):
        col_types = _infer_columns(rows)
        dim, measure = _viz_fields(col_types)
        ws_name = _sanitize_sheet_name(title, used)
        sheet_names.append(ws_name)
        rel = f"Data/Extracts/ds{i}.hyper"
        distinct = len({r.get(dim) for r in rows}) if (rows and dim) else 0
        is_kpi = measure is not None and (distinct <= 1 or len(rows) == 1)

        with tempfile.NamedTemporaryFile(suffix=".hyper", delete=True) as f:
            hp = f.name

        if is_kpi:
            kinds.append("kpi")
            val = rows[0].get(measure)
            lbl = rows[0].get(dim) if (dim and dim != measure) else None
            display = _fmt_num(val) + (f"  ({lbl})" if lbl not in (None, "") else "")
            _build_hyper([{"KPI": display}], hp)
            ds_xml, ws_xml = _kpi_ds_ws_blocks(i, display, title[:60], ws_name)
        else:
            kinds.append("bar")
            keep = [dim] + ([measure] if measure else [])
            # Data hygiene: drop NULL/blank dimension members (no "Null" bar in an
            # exec view) before ranking.
            clean_rows = [
                r for r in rows
                if str(r.get(dim)).strip().lower() not in ("", "none", "null")
            ] or rows
            ordered = (
                sorted(clean_rows, key=lambda r: (r.get(measure) is not None, r.get(measure)), reverse=True)[:top_n]
                if measure
                else clean_rows[:top_n]
            )
            trimmed = [{c: r.get(c) for c in keep} for r in ordered]
            _build_hyper(trimmed, hp)
            ds_xml, ws_xml = _ds_ws_blocks(i, trimmed, title[:60], ws_name)

        hyper_files.append((rel, hp))
        ds_blocks.append(ds_xml)
        ws_blocks.append(ws_xml)

    # R6.5 hierarchy: title band on top; KPI scorecards get a short fixed band,
    # charts share the remaining height.
    n = len(sheet_names)
    title_h = 7000
    kpi_h = 9000
    n_kpi = kinds.count("kpi")
    n_bar = n - n_kpi
    bar_total = 100000 - title_h - n_kpi * kpi_h
    bar_h = (bar_total // n_bar) if n_bar else 0
    zone_lines, vps = [], []
    zid = 10
    zone_lines.append(f"            <zone h='{title_h}' id='9' type='title' w='100000' x='0' y='0' />")
    y = title_h
    placed_bar = 0
    for i, name in enumerate(sheet_names):
        if kinds[i] == "kpi":
            h = kpi_h
        else:
            placed_bar += 1
            h = bar_h if placed_bar < n_bar else (100000 - y)
        zone_lines.append(f"            <zone h='{h}' id='{zid}' name='{name}' w='100000' x='0' y='{y}' />")
        vps.append(f"        <viewpoint name='{name}'><zoom type='entire-view' /></viewpoint>")
        y += h
        zid += 1

    title_text = f"{dash_title} — key metrics at a glance"
    twb = f"""<?xml version='1.0' encoding='utf-8' ?>
<workbook source-build='2023.3.0' source-platform='mac' version='18.1' xmlns:user='http://www.tableausoftware.com/xml/user'>
  <datasources>
{chr(10).join(ds_blocks)}
  </datasources>
  <worksheets>
{chr(10).join(ws_blocks)}
  </worksheets>
  <dashboards>
    <dashboard name='{dash_title}'>
      <layout-options>
        <title>
          <formatted-text>
            <run bold='true' fontsize='14'>{title_text}</run>
          </formatted-text>
        </title>
      </layout-options>
      <style/>
      <size maxheight='800' maxwidth='1200' minheight='800' minwidth='1200'/>
      <zones>
        <zone h='100000' id='3' type='layout-basic' w='100000' x='0' y='0'>
          <zone h='100000' id='4' param='vert' type='layout-flow' w='100000' x='0' y='0'>
{chr(10).join(zone_lines)}
          </zone>
        </zone>
      </zones>
    </dashboard>
  </dashboards>
  <windows source-height='30'>
    <window class='dashboard' name='{dash_title}'>
      <viewpoints>
{chr(10).join(vps)}
      </viewpoints>
      <active id='-1' />
    </window>
  </windows>
</workbook>
"""

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("workbook.twb", twb)
        for rel, hp in hyper_files:
            zf.write(hp, rel)
    for _, hp in hyper_files:
        Path(hp).unlink(missing_ok=True)
    return buf.getvalue(), sheet_names


class TableauClient:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _find_or_create_project(self, server, TSC) -> str:  # type: ignore[no-untyped-def]
        all_projects, _ = server.projects.get()
        for proj in all_projects:
            if proj.name == _PROJECT_NAME:
                return str(proj.id)
        created = server.projects.create(TSC.ProjectItem(name=_PROJECT_NAME))
        return str(created.id)

    def _sync_publish(self, title: str, df_json: str, question: str) -> str:
        import tableauserverclient as TSC  # type: ignore[import-untyped]

        rows: list[dict] = json.loads(df_json) if df_json else []  # type: ignore[type-arg]
        if not rows:
            return ""

        auth = TSC.PersonalAccessTokenAuth(
            token_name=self._settings.tableau_token_name,
            personal_access_token=self._settings.tableau_token_secret,
            site_id=self._settings.tableau_site_id,
        )
        server = TSC.Server(self._settings.tableau_server_url, use_server_version=True)
        server_url = self._settings.tableau_server_url

        # Hyper requires the target path not pre-exist (CREATE_AND_REPLACE rejects
        # the empty temp file), so capture the name then let the context delete it.
        with tempfile.NamedTemporaryFile(suffix=".hyper", delete=True) as f:
            hyper_path = f.name
        _build_hyper(rows, hyper_path)

        twbx_path: str | None = None
        try:
            with server.auth.sign_in(auth):
                project_id = self._find_or_create_project(server, TSC)
                safe_title = f"{title[:40]}_{int(time.time())}"

                # 1) Publish the raw .hyper as a reusable published data source.
                try:
                    ds = TSC.DatasourceItem(project_id=project_id, name=safe_title)
                    new_ds = server.datasources.publish(
                        ds, hyper_path, mode=TSC.Server.PublishMode.Overwrite
                    )
                    log.info("tableau_datasource_published", id=str(new_ds.id))
                except Exception as exc:  # datasource failure shouldn't block workbook
                    log.warning("tableau_datasource_failed", error=str(exc))

                # 2) Build + publish a self-contained workbook with an auto viz.
                twbx_bytes = _build_twbx(rows, safe_title, hyper_path)
                with tempfile.NamedTemporaryFile(suffix=".twbx", delete=False) as wf:
                    wf.write(twbx_bytes)
                    twbx_path = wf.name

                wb = TSC.WorkbookItem(project_id=project_id, name=safe_title, show_tabs=True)
                new_wb = server.workbooks.publish(
                    wb, twbx_path, mode=TSC.Server.PublishMode.CreateNew
                )
                log.info("tableau_workbook_published", id=str(new_wb.id))

                server.workbooks.populate_views(new_wb)
                if new_wb.views:
                    return f"{server_url}/#/site/{self._settings.tableau_site_id}/views/{new_wb.views[0].content_url}"
                return getattr(new_wb, "webpage_url", None) or f"{server_url}/workbooks/{new_wb.id}"
        except Exception as exc:
            raise TableauAuthError(f"Tableau publish error: {exc}") from exc
        finally:
            Path(hyper_path).unlink(missing_ok=True)
            if twbx_path:
                Path(twbx_path).unlink(missing_ok=True)

    async def publish_workbook(self, title: str, df_json: str, question: str) -> str:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._sync_publish, title, df_json, question)

    def _sync_publish_dashboard(
        self,
        items: list[tuple[str, list[dict]]],  # type: ignore[type-arg]
        dash_title: str,
    ) -> str:
        import tableauserverclient as TSC  # type: ignore[import-untyped]

        if not items:
            return ""

        twbx_bytes, _sheets = build_dashboard_twbx(items, dash_title)

        auth = TSC.PersonalAccessTokenAuth(
            token_name=self._settings.tableau_token_name,
            personal_access_token=self._settings.tableau_token_secret,
            site_id=self._settings.tableau_site_id,
        )
        server = TSC.Server(self._settings.tableau_server_url, use_server_version=True)
        server_url = self._settings.tableau_server_url

        with tempfile.NamedTemporaryFile(suffix=".twbx", delete=False) as wf:
            wf.write(twbx_bytes)
            twbx_path = wf.name
        try:
            with server.auth.sign_in(auth):
                project_id = self._find_or_create_project(server, TSC)
                name = f"{dash_title[:40]}_{int(time.time())}"
                wb = TSC.WorkbookItem(project_id=project_id, name=name, show_tabs=True)
                new_wb = server.workbooks.publish(
                    wb, twbx_path, mode=TSC.Server.PublishMode.CreateNew
                )
                log.info("tableau_dashboard_published", id=str(new_wb.id), sheets=len(items))
                server.workbooks.populate_views(new_wb)
                dash = next((v for v in new_wb.views if v.name == dash_title), None)
                target = dash or (new_wb.views[0] if new_wb.views else None)
                if target:
                    return f"{server_url}/#/site/{self._settings.tableau_site_id}/views/{target.content_url}"
                return getattr(new_wb, "webpage_url", None) or f"{server_url}/workbooks/{new_wb.id}"
        except Exception as exc:
            raise TableauAuthError(f"Tableau dashboard publish error: {exc}") from exc
        finally:
            Path(twbx_path).unlink(missing_ok=True)

    async def publish_dashboard(
        self,
        items: list[tuple[str, list[dict]]],  # type: ignore[type-arg]
        dash_title: str = "Overview",
    ) -> str:
        """Publish ONE workbook: a worksheet per item + a single fixed-size dashboard."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._sync_publish_dashboard, items, dash_title)
