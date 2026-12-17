"""The one checking pipeline, shared by run_check.py (CLI) and app.py (Streamlit).

Everything after the column mapping has been decided lives here, so the two
front ends cannot give different answers for the same file. Each front end
only handles what is genuinely different about it: how a person confirms the
mapping (terminal prompts or a table) and how results are shown.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import yaml

from .engine import Rule, load_rules, reconcile, required_columns, run_rules, scorecard
from .load import DATES, NUMERIC, coerce_types
from .mapping import CANONICAL
from .report import verdict, write_report

DEFAULT_RULES = Path(__file__).resolve().parent.parent / "rules" / "loan_tape_rules.yaml"

PARSE_RULE = Rule(
    id="P01", name="Value can be read", dimension="validity", severity="warning",
    explain="A value is present but could not be read as a number or date.", sql="",
)

# Columns a tape may legitimately leave out, with the assumption made instead.
# Months in arrears is often missing from performing-loan tapes; assuming 0
# keeps W08 running (it only uses arrears to widen the band) rather than
# silently skipping it. The assumption is stated in the report.
OPTIONAL_COLUMNS = {"months_in_arrears": "assumed 0 for every loan (column not supplied)"}


def valid_client(name: str) -> bool:
    """Client names become file names, so only allow safe characters."""
    return bool(re.fullmatch(r"[A-Za-z0-9_-]+", name or ""))


def default_snapshot(rules_file: str | Path = DEFAULT_RULES) -> str:
    return str(yaml.safe_load(Path(rules_file).read_text()).get("params", {}).get("snapshot_date"))


def parse_flags(issues: pd.DataFrame) -> pd.DataFrame:
    """Unreadable values become P01 flags whose reason quotes the actual value."""
    rows = []
    for r in issues.itertuples():
        kind = "a date" if r.column in DATES else "a number" if r.column in NUMERIC else "text"
        rows.append((r.row_id, PARSE_RULE.id, PARSE_RULE.name, PARSE_RULE.dimension, PARSE_RULE.severity,
                     f"'{r.raw_value}' in {r.column} could not be read as {kind}."))
    return pd.DataFrame(rows, columns=["row_id", "rule_id", "rule_name", "dimension", "severity", "explain"])


@dataclass
class CheckResult:
    tape: pd.DataFrame
    flags: pd.DataFrame
    scorecard: pd.DataFrame
    recon: pd.DataFrame
    mapping_log: pd.DataFrame
    not_run: dict
    meta: dict
    notes: list[str] = field(default_factory=list)

    def loans_with(self, severity: str) -> int:
        return int(self.flags.loc[self.flags.severity == severity, "row_id"].nunique())

    @property
    def verdict(self) -> str:
        return verdict(self.flags)

    def write(self, target) -> None:
        """Write the Excel report to a path or a file-like object."""
        write_report(target, meta=self.meta, tape=self.tape, flags=self.flags, score=self.scorecard,
                     recon=self.recon, mapping=self.mapping_log)

    def report_bytes(self) -> bytes:
        buf = io.BytesIO()
        self.write(buf)
        return buf.getvalue()


def check_tape(raw: pd.DataFrame, mapping: dict[str, str], *, client: str, source_name: str,
               rules_file: str | Path = DEFAULT_RULES, snapshot: str | None = None,
               ledger: dict | None = None, mapping_log: list[dict] | None = None) -> CheckResult:
    """Run the full check on a raw client tape.

    raw      the file as read (text columns, client headers)
    mapping  {client column: our field}, already confirmed by a person or saved
    ledger   {"loan_count": int, "total_current_balance": float} or None
    """
    if not valid_client(client):
        raise ValueError("Client name may contain only letters, digits, '-' and '_'")
    rules_file = Path(rules_file)
    snapshot = snapshot or default_snapshot(rules_file)
    date.fromisoformat(snapshot)  # fail early on a bad date
    if len(set(mapping.values())) != len(mapping):
        raise ValueError("Two columns are mapped to the same field")

    raw = raw.drop(columns="row_id", errors="ignore")  # internal name; never trust an incoming one
    tape = raw[list(mapping)].rename(columns=mapping)
    tape.insert(0, "row_id", range(len(tape)))
    tape, issues = coerce_types(tape)

    notes = []
    for col, assumption in OPTIONAL_COLUMNS.items():
        if col not in tape:
            tape[col] = pd.Series(pd.NA, index=tape.index, dtype="Int64")
            notes.append(f"{col}: {assumption}")

    rules = load_rules(rules_file, overrides={"snapshot_date": snapshot})
    present = set(tape.columns)
    not_run = {}
    for r in rules:
        missing = required_columns(r, list(CANONICAL)) - present
        if missing:
            not_run[r.id] = "missing " + ", ".join(sorted(missing))
    runnable = [r for r in rules if r.id not in not_run]
    flags = pd.concat([run_rules(tape, runnable), parse_flags(issues)], ignore_index=True)
    score = scorecard(tape, flags, rules + [PARSE_RULE], not_run=not_run)

    if ledger and "current_balance" in tape:
        recon = reconcile(tape, ledger)
        recon["note"] = recon["difference"].map(lambda d: "Agrees" if d == 0 else "Does not agree: investigate")
    else:
        bal = round(float(tape["current_balance"].sum()), 2) if "current_balance" in tape else None
        recon = pd.DataFrame([
            {"check": "Loan count", "ledger": None, "tape": len(tape), "difference": None},
            {"check": "Total current balance", "ledger": None, "tape": bal, "difference": None},
        ])
        recon["note"] = "No ledger totals given"
    if "current_balance" in tape and tape["current_balance"].isna().any():
        recon.loc[recon.check == "Total current balance", "note"] += \
            f" ({tape['current_balance'].isna().sum()} blank or unreadable balances excluded from the total)"

    meta = {
        "client": client, "source_file": source_name, "snapshot_date": snapshot,
        "run_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "rules_file": rules_file.name,
        "rules_run": len(runnable) + 1, "rules_not_run": len(not_run), "notes": "; ".join(notes) or "None",
    }
    log = pd.DataFrame(mapping_log) if mapping_log is not None else pd.DataFrame(
        [{"source_column": s, "mapped_to": t} for s, t in mapping.items()])
    return CheckResult(tape, flags, score, recon, log, not_run, meta, notes)
