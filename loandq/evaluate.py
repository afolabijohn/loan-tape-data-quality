"""Measure how well a checker finds the seeded errors.

recall    = share of rows with an injected error that the checker flagged
precision = share of flagged rows that really had an injected error

Exact duplicates are scored per group, not per row. Which of two identical
rows is "the copy" is arbitrary: a checker that flags either one has found
the problem. Scoring per row would reward a checker for happening to flag
the same twin the generator labelled, which depends only on row order.

Two checkers are compared:
  v1  the approach from the original dissertation: blank values in any
      column, exact duplicate rows, and a global z-score above 3 on each
      numeric column
  v2  the rules catalogue (critical, warning and anomaly rules; info rules
      are reported but not counted as error flags)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

NUMERIC = ["property_value", "original_balance", "current_balance", "interest_rate_pct", "original_term_months"]


def v1_baseline(tape: pd.DataFrame) -> set:
    flagged = set(tape.loc[tape.drop(columns="row_id").isna().any(axis=1), "row_id"])
    flagged |= set(tape.loc[tape.drop(columns="row_id").duplicated(keep="first"), "row_id"])
    for col in NUMERIC:
        x = tape[col]
        z = (x - x.mean()) / x.std()
        flagged |= set(tape.loc[z.abs() > 3, "row_id"])
    return flagged


def v2_flagged(flags: pd.DataFrame) -> set:
    return set(flags.loc[flags.severity != "info", "row_id"])


def duplicate_units(tape: pd.DataFrame) -> dict:
    """Map each row_id in an exact-duplicate group to the group's smallest
    row_id. Rows that are not duplicated are left out (they map to themselves)."""
    cols = [c for c in tape.columns if c != "row_id"]
    dup = tape[tape.duplicated(subset=cols, keep=False)]
    if dup.empty:
        return {}
    first = dup.groupby(cols, dropna=False)["row_id"].transform("min")
    return dict(zip(dup.row_id, first))


def _units(ids, units: dict) -> set:
    return {units.get(i, i) for i in ids}


def score(flagged: set, truth: pd.DataFrame, units: dict | None = None) -> dict:
    units = units or {}
    bad, flagged = _units(truth.row_id, units), _units(flagged, units)
    tp = len(flagged & bad)
    return {
        "rows_flagged": len(flagged),
        "true_positives": tp,
        "recall": round(tp / len(bad), 3) if bad else None,
        "precision": round(tp / len(flagged), 3) if flagged else None,
    }


def recall_by_type(flagged: set, truth: pd.DataFrame, units: dict | None = None) -> pd.Series:
    units = units or {}
    t = truth.copy()
    t["caught"] = t.row_id.map(lambda i: units.get(i, i)).isin(_units(flagged, units))
    return t.groupby("error_type")["caught"].mean().round(2)


def compare(tape: pd.DataFrame, truth: pd.DataFrame, flags: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    v1, v2 = v1_baseline(tape), v2_flagged(flags)
    u = duplicate_units(tape)
    summary = pd.DataFrame({"v1 (dissertation approach)": score(v1, truth, u), "v2 (rules catalogue)": score(v2, truth, u)})
    by_type = pd.DataFrame({"v1": recall_by_type(v1, truth, u), "v2": recall_by_type(v2, truth, u)})
    return summary, by_type
