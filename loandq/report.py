"""Write the Excel report a client or reviewer actually opens.

Sheets, in reading order:
  Summary         verdict, headline counts, run details
  Scorecard       pass rate per rule, worst severity first
  Flagged rows    one row per flagged loan, with every reason in plain English
                  and the loan's values alongside so nobody has to look it up
  Reconciliation  tape control totals against the client's ledger
  Mapping         which client column was read as which field (audit trail)
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .engine import SEVERITY_ORDER

FILLS = {
    "critical": PatternFill("solid", fgColor="F4CCCC"),
    "warning": PatternFill("solid", fgColor="FCE5CD"),
    "info": PatternFill("solid", fgColor="DDEBF7"),
}
HEADER_FONT = Font(bold=True)


def flagged_rows(tape: pd.DataFrame, flags: pd.DataFrame) -> pd.DataFrame:
    """Collapse the long (row, rule) flag list to one row per loan."""
    if flags.empty:
        return pd.DataFrame(columns=["source_row", "worst_severity", "rules_failed", "reasons"])
    f = flags.copy()
    f["rank"] = f.severity.map(SEVERITY_ORDER)
    f = f.sort_values(["row_id", "rank", "rule_id"])
    f["reason"] = "[" + f.severity.str.upper() + "] " + f.rule_name + ": " + f.explain
    grouped = f.groupby("row_id").agg(
        worst_rank=("rank", "min"),
        rules_failed=("rule_id", lambda s: ", ".join(s)),
        reasons=("reason", lambda s: "\n".join(s)),
    )
    inv = {v: k for k, v in SEVERITY_ORDER.items()}
    grouped.insert(0, "worst_severity", grouped.pop("worst_rank").map(inv))
    values = tape.set_index("row_id").drop(columns=["source_row"], errors="ignore")
    out = grouped.join(values).reset_index()
    out.insert(0, "source_row", out["row_id"] + 2)  # +1 for the header, +1 because Excel counts from 1
    out["_rank"] = out.worst_severity.map(SEVERITY_ORDER)
    return out.sort_values(["_rank", "source_row"]).drop(columns=["_rank", "row_id"])


def verdict(flags: pd.DataFrame) -> str:
    if (flags.severity == "critical").any():
        return "NOT READY: fix critical issues before using this tape"
    if (flags.severity == "warning").any():
        return "USABLE WITH CARE: review the warnings"
    return "READY: no critical or warning issues found"


def summary_table(meta: dict, tape: pd.DataFrame, flags: pd.DataFrame) -> pd.DataFrame:
    by_sev = {s: flags.loc[flags.severity == s, "row_id"].nunique() for s in SEVERITY_ORDER}
    n = len(tape)
    rows = [
        ("Verdict", verdict(flags)),
        ("Client", meta["client"]),
        ("Source file", meta["source_file"]),
        ("Tape as-at date", meta["snapshot_date"]),
        ("Run at", meta["run_at"]),
        ("Rules catalogue", meta["rules_file"]),
        ("Loans in tape", n),
        ("Loans with a critical issue", f"{by_sev['critical']} ({by_sev['critical'] / n:.1%})" if n else 0),
        ("Loans with a warning", f"{by_sev['warning']} ({by_sev['warning'] / n:.1%})" if n else 0),
        ("Loans with info notes only",
         len(set(flags.loc[flags.severity == "info", "row_id"]) - set(flags.loc[flags.severity != "info", "row_id"]))),
        ("Rules run", meta["rules_run"]),
        ("Rules not run", meta["rules_not_run"]),
        ("Assumptions", meta.get("notes", "None")),
    ]
    return pd.DataFrame(rows, columns=["Item", "Value"])


def _format_sheet(ws, df: pd.DataFrame, wrap_cols: tuple[str, ...] = (), severity_col: str | None = None,
                  max_width: int = 60) -> None:
    for cell in ws[1]:
        cell.font = HEADER_FONT
    ws.freeze_panes = "A2"
    if len(df):
        ws.auto_filter.ref = ws.dimensions
    for i, col in enumerate(df.columns, start=1):
        sample = [str(col)] + [str(v) for v in df[col].head(200).tolist()]
        width = min(max(len(line) for v in sample for line in v.split("\n")) + 2, max_width)
        ws.column_dimensions[get_column_letter(i)].width = width
        if col in wrap_cols:
            for cell in ws[get_column_letter(i)][1:]:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
    if severity_col and severity_col in df.columns:
        idx = list(df.columns).index(severity_col) + 1
        for row in ws.iter_rows(min_row=2):
            fill = FILLS.get(str(row[idx - 1].value))
            if fill:
                row[idx - 1].fill = fill


def write_report(path, *, meta: dict, tape: pd.DataFrame, flags: pd.DataFrame,
                 score: pd.DataFrame, recon: pd.DataFrame, mapping: pd.DataFrame):
    """path: a file path, or a file-like object such as io.BytesIO (for downloads)."""
    if isinstance(path, (str, Path)):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
    flagged = flagged_rows(tape, flags)
    # Excel shows datetimes with a time part; dates are cleaner as dates
    for col in flagged.select_dtypes("datetime").columns:
        flagged[col] = flagged[col].dt.date
    sheets = {
        "Summary": (summary_table(meta, tape, flags), {}),
        "Scorecard": (score, {"severity_col": "severity"}),
        "Flagged rows": (flagged, {"severity_col": "worst_severity", "wrap_cols": ("reasons",)}),
        "Reconciliation": (recon, {"wrap_cols": ("note",)}),
        "Mapping": (mapping, {}),
    }
    with pd.ExcelWriter(path, engine="openpyxl") as xl:
        for name, (df, fmt) in sheets.items():
            df.to_excel(xl, sheet_name=name, index=False)
            _format_sheet(xl.sheets[name], df, **fmt)
        ws = xl.sheets["Flagged rows"]
        reasons_col = list(flagged.columns).index("reasons") + 1 if "reasons" in flagged else None
        if reasons_col:
            ws.column_dimensions[get_column_letter(reasons_col)].width = 90
        xl.sheets["Summary"]["B2"].font = Font(bold=True)
    return path
