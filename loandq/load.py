"""Read a client tape (CSV or Excel) and convert columns to the right types.

Client files arrive as text: "£125,000.00", "4.25%", "01/03/2019". Everything
is read as a string first (so loan numbers keep leading zeros) and then
converted column by column. A value that cannot be converted is NOT quietly
turned into a blank: it is recorded as a parse issue and reported, because a
silent blank would hide exactly the kind of problem this tool exists to find.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

NUMERIC = ["property_value", "original_balance", "current_balance", "interest_rate_pct",
           "original_term_months", "months_in_arrears"]
DATES = ["origination_date", "maturity_date"]
TEXT = ["loan_number", "region", "property_type", "repayment_type", "epc_rating"]

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")


def read_tape(path, sheet: str | int = 0, name: str | None = None) -> pd.DataFrame:
    """Read every cell as text. Excel dates come back as datetimes, which is fine.
    path may be a file path or a file-like object (an upload); then name gives
    its file name, which decides CSV or Excel."""
    suffix = Path(name or getattr(path, "name", None) or path).suffix.lower()
    if suffix == ".csv":
        df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    elif suffix in (".xlsx", ".xlsm", ".xls"):
        df = pd.read_excel(path, sheet_name=sheet, dtype=object)
    else:
        raise ValueError(f"Unsupported file type '{suffix}': use .csv or .xlsx")
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _blank(s: pd.Series) -> pd.Series:
    return s.isna() | s.astype(str).str.strip().isin(["", "nan", "NaN", "None", "NULL", "null", "NaT"])


def _to_number(s: pd.Series) -> pd.Series:
    cleaned = s.astype(str).str.replace(r"[£$,%\s]", "", regex=True)
    # accounting style negatives: (1,234.00) means -1234
    cleaned = cleaned.str.replace(r"^\((.*)\)$", r"-\1", regex=True)
    return pd.to_numeric(cleaned, errors="coerce")


def _to_date(s: pd.Series) -> pd.Series:
    """ISO dates (2019-03-01) are parsed as ISO. Everything else is parsed as UK
    day-first (01/03/2019 is 1 March). Doing both in one pass with dayfirst=True
    would wrongly turn 2019-03-01 into 3 January."""
    out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
    is_dt = s.map(lambda v: isinstance(v, (pd.Timestamp,)) or hasattr(v, "year"))
    out[is_dt] = pd.to_datetime(s[is_dt], errors="coerce")
    text = s[~is_dt].astype(str).str.strip()
    iso = text.str.match(ISO_DATE)
    out[text[iso].index] = pd.to_datetime(text[iso].str[:10], format="%Y-%m-%d", errors="coerce")
    rest = text[~iso]
    if len(rest):
        out[rest.index] = pd.to_datetime(rest, dayfirst=True, format="mixed", errors="coerce")
    return out


def coerce_types(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (typed tape, parse issues). Parse issues has one row per cell that
    had a value which could not be read: row_id, column, raw_value."""
    out = df.copy()
    issues = []
    for col in out.columns:
        raw = out[col]
        blank = _blank(raw)
        if col in NUMERIC:
            conv = _to_number(raw.where(~blank))
        elif col in DATES:
            conv = _to_date(raw.where(~blank))
        elif col in TEXT:
            conv = raw.astype(object).where(~blank).map(lambda v: str(v).strip() if pd.notna(v) else None)
            # Excel turns 100234 into 100234.0; strip that for identifiers
            if col == "loan_number":
                conv = conv.map(lambda v: v[:-2] if isinstance(v, str) and re.fullmatch(r"\d+\.0", v) else v)
        else:
            continue
        failed = ~blank & conv.isna()
        for idx in out.index[failed]:
            issues.append((out.at[idx, "row_id"], col, str(raw[idx])))
        out[col] = conv
    for col in ("original_term_months", "months_in_arrears"):
        if col in out:
            out[col] = out[col].astype("Int64") if out[col].dropna().mod(1).eq(0).all() else out[col]
    return out, pd.DataFrame(issues, columns=["row_id", "column", "raw_value"])
