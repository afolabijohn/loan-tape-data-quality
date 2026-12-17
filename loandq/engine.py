"""Run a YAML rules catalogue against a tape using DuckDB.

DuckDB runs SQL directly on a pandas DataFrame, is fast on files far larger
than pandas handles comfortably, and keeps each rule readable as plain SQL.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import duckdb
import pandas as pd
import yaml

SEVERITY_ORDER = {"critical": 0, "warning": 1, "info": 2}


@dataclass
class Rule:
    id: str
    name: str
    dimension: str
    severity: str
    explain: str
    sql: str  # full query returning row_id


def _sql_literal(value) -> str:
    if isinstance(value, list):
        return "(" + ", ".join("'" + str(v).replace("'", "''") + "'" for v in value) + ")"
    return str(value)


def load_rules(path: str | Path, overrides: dict | None = None) -> list[Rule]:
    """overrides replaces values in the params block, e.g. {"snapshot_date": "2026-12-31"}
    so the same catalogue can be run against a tape with a different as-at date."""
    spec = yaml.safe_load(Path(path).read_text())
    raw = {**spec.get("params", {}), **(overrides or {})}
    params = {k: _sql_literal(v) for k, v in raw.items()}
    macros = spec.get("macros", {})

    def fill(text: str) -> str:
        for k, v in macros.items():
            text = text.replace("{" + k + "}", v)
        for k, v in params.items():
            text = text.replace("{" + k + "}", v)
        return text

    rules = []
    for r in spec["rules"]:
        if "where" in r:
            sql = f"SELECT row_id FROM tape WHERE {r['where']}"
        else:
            sql = r["query"]
        rules.append(Rule(r["id"], r["name"], r["dimension"], r["severity"], r["explain"].strip(), fill(sql)))
    return rules


def required_columns(rule: Rule, known: list[str]) -> set[str]:
    """Which of the known tape columns a rule's SQL refers to (whole-word match)."""
    return {c for c in known if re.search(rf"\b{c}\b", rule.sql)}


def run_rules(tape: pd.DataFrame, rules: list[Rule]) -> pd.DataFrame:
    """Return one row per (row_id, rule) failure."""
    con = duckdb.connect()
    con.register("tape", tape)
    out = []
    for rule in rules:
        try:
            ids = con.execute(rule.sql).df()["row_id"].tolist()
        except duckdb.Error as e:
            raise RuntimeError(f"Rule {rule.id} failed to run: {e}") from e
        out += [(rid, rule.id, rule.name, rule.dimension, rule.severity, rule.explain) for rid in ids]
    con.close()
    return pd.DataFrame(out, columns=["row_id", "rule_id", "rule_name", "dimension", "severity", "explain"])


def scorecard(tape: pd.DataFrame, flags: pd.DataFrame, rules: list[Rule],
              not_run: dict[str, str] | None = None) -> pd.DataFrame:
    """Pass rate per rule, ordered by severity: the one page summary a client sees.
    not_run maps rule_id -> reason for rules that were skipped (for example a
    column missing from the tape); they are listed with no pass rate rather
    than silently reported as 100% passing."""
    n = len(tape)
    not_run = not_run or {}
    counts = flags.groupby("rule_id")["row_id"].nunique()
    rows = []
    for r in rules:
        if r.id in not_run:
            rows.append({"rule_id": r.id, "rule": r.name, "dimension": r.dimension, "severity": r.severity,
                         "status": f"Not run: {not_run[r.id]}", "failed_rows": None, "pass_rate_pct": None})
            continue
        failed = int(counts.get(r.id, 0))
        rows.append({"rule_id": r.id, "rule": r.name, "dimension": r.dimension, "severity": r.severity,
                     "status": "Fail" if failed else "Pass",
                     "failed_rows": failed, "pass_rate_pct": round(100 * (1 - failed / n), 2)})
    return pd.DataFrame(rows).sort_values(["severity", "rule_id"], key=lambda s: s.map(SEVERITY_ORDER) if s.name == "severity" else s)


def reconcile(tape: pd.DataFrame, ledger: dict) -> pd.DataFrame:
    """Compare the tape's control totals with the client's ledger."""
    tape_count = int(len(tape))
    tape_bal = round(float(tape["current_balance"].sum(skipna=True)), 2)
    return pd.DataFrame([
        {"check": "Loan count", "ledger": ledger["loan_count"], "tape": tape_count,
         "difference": tape_count - ledger["loan_count"]},
        {"check": "Total current balance", "ledger": ledger["total_current_balance"], "tape": tape_bal,
         "difference": round(tape_bal - ledger["total_current_balance"], 2)},
    ])
