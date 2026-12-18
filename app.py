"""Streamlit front end: upload a tape, confirm the mapping, review the results.

    streamlit run app.py                            # demo mode: nothing is saved
    LOANDQ_SAVE_MAPPINGS=1 streamlit run app.py     # on your own computer: save client mappings

A thin layer over loandq.pipeline.check_tape, the same function the CLI uses,
so the app and run_check.py always agree. This file only decides how things
are shown and how a person confirms the column mapping.
"""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from loandq.engine import load_rules, required_columns
from loandq.load import read_tape
from loandq.mapping import CANONICAL, load_saved, save_confirmed, suggest_mapping
from loandq.pipeline import (DEFAULT_RULES, OPTIONAL_COLUMNS, CheckResult, check_tape,
                             default_snapshot, valid_client)
from loandq.report import flagged_rows
from loandq.synth import generate_clean_tape, inject_errors, ledger_totals, to_client_format

MAPPINGS_DIR = Path("mappings")
# Off unless switched on. A hosted copy is shared by every visitor, so a mapping saved
# under a client name would show that client's column names to the next person who
# typed the same name. With it off, the app never reads or writes MAPPINGS_DIR.
SAVE_MAPPINGS = os.environ.get("LOANDQ_SAVE_MAPPINGS") == "1"
NOT_MAPPED = "(not mapped)"
SEVERITIES = ["critical", "warning", "info"]

st.set_page_config(page_title="Loan tape data quality", page_icon=":material/fact_check:", layout="wide")


# ------------------------------------------------------------------ helpers ---

@st.cache_data(show_spinner=False)
def demo_tape() -> tuple[pd.DataFrame, dict]:
    """A synthetic client-style tape with seeded errors, plus its ledger totals."""
    clean = generate_clean_tape(n=5000, seed=42)
    tape, _ = inject_errors(clean, seed=42)
    raw = to_client_format(tape).astype(str).replace({"nan": "", "None": ""})
    return raw, ledger_totals(clean)


# Parsed uploads are cached so reruns are fast, but only briefly and only a few at a
# time: on a shared server nobody's file should linger in memory.
@st.cache_data(show_spinner=False, ttl="1h", max_entries=5)
def read_upload(data: bytes, name: str) -> pd.DataFrame:
    import io
    return read_tape(io.BytesIO(data), name=name).drop(columns="row_id", errors="ignore")


def reset_results() -> None:
    for k in ("result", "report", "run_signature"):
        st.session_state.pop(k, None)


def mapping_table(raw: pd.DataFrame, client: str) -> pd.DataFrame:
    saved = load_saved(client, MAPPINGS_DIR) if SAVE_MAPPINGS and valid_client(client) else {}
    rows = []
    for s in suggest_mapping(list(raw.columns), saved=saved):
        sample = raw[s["source"]].dropna().astype(str)
        sample = sample[sample.str.strip() != ""]
        rows.append({
            "client column": s["source"],
            # confident or saved matches are pre-filled; uncertain ones are left
            # for a person to choose, so nothing uncertain is applied silently
            "map to": s["target"] if s["status"] in ("saved", "auto") else NOT_MAPPED,
            "status": s["status"],
            "suggestion": s["target"] or "",
            "score": s["score"],
            "example value": sample.iloc[0] if len(sample) else "",
        })
    return pd.DataFrame(rows)


def decision(row: pd.Series) -> str:
    if row["map to"] == NOT_MAPPED:
        return "not mapped"
    if row["status"] in ("saved", "auto") and row["map to"] == row["suggestion"]:
        return row["status"]
    return "confirmed" if row["map to"] == row["suggestion"] else "corrected"


# --------------------------------------------------------------------- page ---

st.title("Loan tape data quality checker")
st.caption("Upload a mortgage loan tape (CSV or Excel), confirm how its columns map, and get a scorecard, "
           "the flagged loans with plain-English reasons, a ledger reconciliation and an Excel report. "
           "The demo tape is synthetic: no real client data is used anywhere in this project.")

# Values chosen by the demo button are applied here, before the widgets that
# own them are drawn (Streamlit does not allow changing a drawn widget's value).
if "pending" in st.session_state:
    st.session_state.update(st.session_state.pop("pending"))

with st.sidebar:
    st.header("Settings")
    client = st.text_input("Client name", value="demo",
                           help="The confirmed column mapping is saved under this name, "
                                "so the next file from the same client maps automatically."
                           if SAVE_MAPPINGS else "Used in the report's file name.")
    if not valid_client(client):
        st.error("Use only letters, digits, '-' and '_'.")
    snapshot = st.date_input("Tape as-at date", value=date.fromisoformat(default_snapshot()),
                             help="Dates and loan ages are judged against this date.")
    use_ledger = st.checkbox("Reconcile to ledger totals", key="use_ledger")
    ledger = None
    if use_ledger:
        count = st.number_input("Ledger loan count", min_value=0, step=1, key="ledger_count")
        balance = st.number_input("Ledger total current balance (£)", min_value=0.0, step=1000.0,
                                  format="%.2f", key="ledger_balance")
        ledger = {"loan_count": int(count), "total_current_balance": float(balance)}

# 1. load
st.subheader("1. Load a tape")
if not SAVE_MAPPINGS:
    st.warning("Please don't upload real client or personal data. Uploaded files are kept in memory for "
               "at most an hour and never written to disk, but they do pass through the server hosting this app. For real tapes, "
               "run the app on your own computer.", title="This is a public demo", icon=":material/shield:")
c1, c2 = st.columns([2, 1], vertical_alignment="bottom")
upload = c1.file_uploader("Loan tape", type=["csv", "xlsx"], label_visibility="collapsed")
if c2.button("Try the demo tape", width="stretch"):
    raw, led = demo_tape()
    st.session_state.update(raw=raw, source_name="synthetic_demo_tape.csv")
    st.session_state["pending"] = {"use_ledger": True, "ledger_count": led["loan_count"],
                                   "ledger_balance": led["total_current_balance"]}
    reset_results()
    st.rerun()
if upload is not None and st.session_state.get("source_name") != upload.name:
    try:
        st.session_state.update(raw=read_upload(upload.getvalue(), upload.name), source_name=upload.name)
        reset_results()
    except Exception as e:  # unreadable file: say so plainly rather than crash
        st.error(f"Could not read {upload.name}: {e}")

raw: pd.DataFrame | None = st.session_state.get("raw")
if raw is None:
    st.info("Upload a file, or try the demo tape: 5,000 synthetic loans with 15 kinds of seeded error.")
    st.stop()

st.write(f"**{st.session_state['source_name']}**: {len(raw):,} rows, {raw.shape[1]} columns")
with st.expander("Preview the first rows"):
    st.dataframe(raw.head(20), hide_index=True)

# 2. map
st.subheader("2. Confirm the column mapping")
table = mapping_table(raw, client)
st.caption("Status: **saved** = from this client's saved mapping; **auto** = confident match (score 90+); "
           "**review** = uncertain, needs a person; **unmapped** = no likely match (often a column we do not use).")

edited = st.data_editor(
    table,
    hide_index=True,
    width="stretch",
    disabled=["client column", "example value", "suggestion", "score", "status"],
    column_config={
        "map to": st.column_config.SelectboxColumn("map to", options=[NOT_MAPPED] + list(CANONICAL),
                                                   required=True, width="medium"),
        "score": st.column_config.NumberColumn(format="%.0f"),
    },
    height=min(36 * (len(table) + 1) + 3, 600),
    key=f"mapping_{st.session_state['source_name']}_{client}",
)
undecided = edited[(edited.status == "review") & (edited["map to"] == NOT_MAPPED)]
if len(undecided):
    st.warning(f"Uncertain match, not mapped yet: **{', '.join(undecided['client column'])}**. "
               "Choose the right field in **map to**, or leave it unmapped.")
elif (table.status == "review").any():
    st.success("Every uncertain match has been decided. Check the table and continue.")
else:
    st.success("Every column was matched confidently or from this client's saved mapping. Check and continue.")
mapping = {r["client column"]: r["map to"] for _, r in edited.iterrows() if r["map to"] != NOT_MAPPED}
log = [{"source_column": r["client column"], "mapped_to": None if r["map to"] == NOT_MAPPED else r["map to"],
        "score": r["score"], "suggested": r["suggestion"] or None, "decision": decision(r)}
       for _, r in edited.iterrows()]

targets = pd.Series(list(mapping.values()))
dupes = sorted(targets[targets.duplicated()].unique())
problems = []
if dupes:
    problems.append(f"More than one column is mapped to: {', '.join(dupes)}. Each field can be used once.")
if not valid_client(client):
    problems.append("Fix the client name in the sidebar.")
for p in problems:
    st.error(p)

missing = [c for c in CANONICAL if c not in mapping.values()]
if missing:
    rules = load_rules(DEFAULT_RULES)
    hard_missing = [c for c in missing if c not in OPTIONAL_COLUMNS]
    skipped = sorted({r.id for r in rules if required_columns(r, hard_missing)})
    msg = f"No column for: {', '.join(missing)}."
    if skipped:
        msg += f" These rules will be reported as not run: {', '.join(skipped)}."
    if any(c in OPTIONAL_COLUMNS for c in missing):
        msg += " " + "; ".join(f"{c} {OPTIONAL_COLUMNS[c]}" for c in missing if c in OPTIONAL_COLUMNS) + "."
    st.info(msg)

if SAVE_MAPPINGS:
    c1, c2 = st.columns(2)
    if c1.button(f"Save this mapping for '{client}'", disabled=bool(problems) or not mapping,
                 width="stretch"):
        save_confirmed(client, mapping, MAPPINGS_DIR)
        st.toast(f"Saved: the next file from {client} will map automatically.")
else:
    c2 = st.container()

# 3. run
signature = (st.session_state["source_name"], client, str(snapshot), str(ledger), tuple(sorted(mapping.items())))
if c2.button("Run the checks", type="primary", disabled=bool(problems) or not mapping, width="stretch"):
    with st.spinner("Running the rules ..."):
        result = check_tape(raw, mapping, client=client, source_name=st.session_state["source_name"],
                            snapshot=str(snapshot), ledger=ledger, mapping_log=log)
        st.session_state.update(result=result, report=result.report_bytes(), run_signature=signature)

result: CheckResult | None = st.session_state.get("result")
if result is None:
    st.stop()

# 4. results
st.divider()
st.subheader("3. Results")
if st.session_state.get("run_signature") != signature:
    st.warning("The settings or mapping have changed since this run. Run the checks again to update.")

v = result.verdict
(st.error if v.startswith("NOT") else st.warning if v.startswith("USABLE") else st.success)(f"**{v}**")
n = len(result.tape)
m = st.columns(5)
m[0].metric("Loans", f"{n:,}")
help_text = {"critical": "Loans with at least one critical flag: the tape should not be used until fixed.",
             "warning": "Loans with at least one warning: review before analysis.",
             "info": "Loans with an info note: worth knowing, not an error."}
for col, sev in zip(m[1:4], SEVERITIES):
    k = result.loans_with(sev)
    col.metric(sev.capitalize(), f"{k:,}", help=help_text[sev], border=False)
    col.caption(f"{k / n:.1%} of loans" if n else "")
m[4].metric("Not run", len(result.not_run), help="Rules that could not run because their columns are missing.")
for note in result.notes:
    st.info(f"Assumption: {note}")

st.download_button("Download the Excel report", data=st.session_state["report"],
                   file_name=f"{client}_{Path(st.session_state['source_name']).stem}_dq_report.xlsx",
                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                   type="primary", icon=":material/download:")

t_score, t_flags, t_recon, t_map = st.tabs(["Scorecard", "Flagged loans", "Reconciliation", "Mapping used"])

with t_score:
    sc = result.scorecard.copy()
    st.dataframe(
        sc, hide_index=True, width="stretch",
        column_config={"pass_rate_pct": st.column_config.ProgressColumn("pass rate", format="%.1f%%",
                                                                        min_value=0, max_value=100),
                       "failed_rows": st.column_config.NumberColumn("failed loans")},
    )
    st.caption("Critical: do not use the tape until fixed. Warning: review before analysis. Info: worth knowing. "
               "Rules that could not run are shown as not run, never as passed.")

with t_flags:
    flagged = flagged_rows(result.tape, result.flags)
    sev = st.pills("Worst severity", SEVERITIES, selection_mode="multi", default=["critical", "warning"])
    f2, f3 = st.columns([2, 1])
    rule_ids = sorted(result.flags.rule_id.unique())
    names = dict(zip(result.flags.rule_id, result.flags.rule_name))
    chosen = f2.multiselect("Rule", rule_ids, format_func=lambda r: f"{r}: {names.get(r, r)}")
    search = f3.text_input("Loan number contains")
    view = flagged[flagged.worst_severity.isin(sev)]
    if chosen:
        view = view[view.rules_failed.map(lambda s: any(r in s.split(", ") for r in chosen))]
    if search:
        view = view[view.loan_number.fillna("").str.contains(search, case=False, regex=False)]
    st.write(f"{len(view):,} of {len(flagged):,} flagged loans. Click a row to read its reasons in full.")
    first = ["source_row", "loan_number", "worst_severity", "rules_failed", "reasons"]
    view = view[first + [c for c in view.columns if c not in first]].reset_index(drop=True)
    picked = st.dataframe(
        view.assign(reasons=view.reasons.str.replace("\n", "  •  ")),
        hide_index=True, width="stretch", height=420, on_select="rerun", selection_mode="single-row",
        column_config={"source_row": st.column_config.NumberColumn("row in file", format="%d"),
                       "loan_number": "loan number", "worst_severity": "worst severity",
                       "rules_failed": "rules failed", "reasons": st.column_config.TextColumn(width="large")},
        key="flagged_table",
    )
    if picked.selection.rows:
        row = view.iloc[picked.selection.rows[0]]
        with st.container(border=True):
            st.markdown(f"**Row {row.source_row} in the file, loan {row.loan_number or '(no loan number)'}**")
            for reason in row.reasons.split("\n"):
                st.markdown(f"- {reason}")
            values = row.drop(["source_row", "worst_severity", "rules_failed", "reasons"])
            st.dataframe(values.astype(str).rename("value").to_frame(), width="stretch")

with t_recon:
    st.dataframe(result.recon, hide_index=True, width="stretch")
    if not ledger:
        st.caption("Tick 'Reconcile to ledger totals' in the sidebar to compare with the client's ledger.")

with t_map:
    st.dataframe(result.mapping_log, hide_index=True, width="stretch")
