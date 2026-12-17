"""Suggest-then-confirm column mapping.

Client files rarely use our column names ("Curr Bal", "Outstanding Balance",
"LOAN_NO"...). Fuzzy matching proposes a mapping with a confidence score, a
person confirms or corrects it once, and the confirmed mapping is saved per
client so the next file from that client maps automatically. Low confidence
suggestions are never applied silently.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from rapidfuzz import fuzz, process

CANONICAL = {
    "loan_number": ["loan number", "loan no", "loan id", "account number", "loan ref"],
    "region": ["region", "area", "geographic region"],
    "property_type": ["property type", "dwelling type", "prop type"],
    "property_value": ["property value", "valuation", "current valuation", "prop value"],
    "original_balance": ["original balance", "original advance", "advance amount", "orig bal"],
    "current_balance": ["current balance", "outstanding balance", "curr bal", "balance outstanding"],
    "interest_rate_pct": ["interest rate", "current interest rate", "rate", "int rate"],
    "repayment_type": ["repayment type", "repayment method", "repayment basis"],
    "origination_date": ["origination date", "completion date", "start date", "orig date"],
    "original_term_months": ["original term", "term months", "term"],
    "maturity_date": ["maturity date", "loan maturity date", "end date", "redemption date"],
    "epc_rating": ["epc rating", "epc", "energy rating"],
    "months_in_arrears": ["months in arrears", "arrears months", "arrears"],
}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def suggest_mapping(columns: list[str], auto_accept: float = 90, min_score: float = 70,
                    saved: dict | None = None) -> list[dict]:
    """Return one suggestion per incoming column, with a status of
    'saved', 'auto' (high confidence), 'review' (needs a person) or 'unmapped'."""
    saved = saved or {}
    choices = {alias: canon for canon, aliases in CANONICAL.items() for alias in aliases + [canon.replace("_", " ")]}
    out, used = [], set()
    for col in columns:
        if col in saved:
            out.append({"source": col, "target": saved[col], "score": 100.0, "status": "saved"}); used.add(saved[col]); continue
        match = process.extractOne(_norm(col), list(choices), scorer=fuzz.token_sort_ratio)
        target, score = (choices[match[0]], match[1]) if match else (None, 0)
        if target in used or score < min_score:
            out.append({"source": col, "target": None, "score": round(score, 1), "status": "unmapped"}); continue
        status = "auto" if score >= auto_accept else "review"
        used.add(target)
        out.append({"source": col, "target": target, "score": round(score, 1), "status": status})
    return out


def load_saved(client: str, store: str | Path = "mappings") -> dict:
    p = Path(store) / f"{client}.json"
    return json.loads(p.read_text()) if p.exists() else {}


def save_confirmed(client: str, confirmed: dict, store: str | Path = "mappings") -> None:
    p = Path(store); p.mkdir(exist_ok=True)
    existing = load_saved(client, store)
    existing.update(confirmed)
    (p / f"{client}.json").write_text(json.dumps(existing, indent=2))
