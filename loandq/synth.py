"""Synthetic UK mortgage loan tape with deliberately seeded errors.

Why synthetic: real loan tapes are confidential client data. A realistic
synthetic tape lets the project be shared publicly, and because we inject
the errors ourselves we know the ground truth, which makes it possible to
measure how many problems a checker catches (recall) and how many of its
flags are false alarms (precision).

generate_clean_tape() -> a tape where every row is internally consistent
inject_errors()       -> a corrupted copy plus a ground-truth table of
                         (row_id, error_type) for every injected problem
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

REGIONS = {  # rough relative house price levels
    "London": 2.0, "South East": 1.45, "East of England": 1.3, "South West": 1.2,
    "West Midlands": 0.95, "East Midlands": 0.9, "North West": 0.85,
    "Yorkshire and the Humber": 0.8, "North East": 0.65, "Wales": 0.8, "Scotland": 0.75,
}
PROPERTY_TYPES = {"Detached": 1.45, "Semi-detached": 1.0, "Terraced": 0.85, "Flat": 0.8, "Bungalow": 1.1}
EPC = ["A", "B", "C", "D", "E", "F", "G"]
EPC_P = [0.01, 0.08, 0.32, 0.38, 0.14, 0.05, 0.02]
TERMS_MONTHS = [120, 180, 240, 300, 360, 420]
SNAPSHOT = pd.Timestamp("2026-10-31")  # the "as at" date of the tape


def _base_rate(year: int) -> float:
    """Rough average UK mortgage rate by origination year (percent)."""
    table = {2012: 3.6, 2014: 3.1, 2016: 2.4, 2018: 2.3, 2020: 2.0, 2022: 3.0, 2023: 5.0, 2024: 4.6, 2025: 4.3}
    years = sorted(table)
    return float(np.interp(year, years, [table[y] for y in years]))


def _amortised_balance(principal, annual_rate_pct, term_months, months_elapsed):
    r = annual_rate_pct / 100 / 12
    n, k = term_months, np.minimum(months_elapsed, term_months)
    factor = (1 + r) ** n
    paid_factor = (1 + r) ** k
    return principal * (factor - paid_factor) / (factor - 1)


def generate_clean_tape(n: int = 5000, seed: int = 42, drift: bool = False) -> pd.DataFrame:
    """drift=False: every balance follows the amortisation formula exactly on
    the loan's stated rate (the original, idealised generator).
    drift=True: balances drift the way real ones do (see apply_drift), which
    is needed to measure how many false alarms W08 raises on real-looking data."""
    rng = np.random.default_rng(seed)
    region = rng.choice(list(REGIONS), n, p=np.array([.13, .14, .1, .09, .09, .08, .1, .08, .04, .05, .1]))
    ptype = rng.choice(list(PROPERTY_TYPES), n, p=[.22, .3, .25, .15, .08])
    base = 265_000 * np.array([REGIONS[r] for r in region]) * np.array([PROPERTY_TYPES[p] for p in ptype])
    property_value = np.round(base * rng.lognormal(0, 0.28, n), -3)

    orig = pd.to_datetime("2012-01-01") + pd.to_timedelta(rng.integers(0, 365 * 13, n), unit="D")
    orig = orig.normalize().to_period("M").to_timestamp()  # loans start on the 1st
    term = rng.choice(TERMS_MONTHS, n, p=[.05, .1, .2, .3, .3, .05])
    # a live tape only holds loans that have not yet matured
    elapsed = ((SNAPSHOT.year - orig.year) * 12 + (SNAPSHOT.month - orig.month)).to_numpy()
    for i in np.where(term <= elapsed + 12)[0]:
        term[i] = min(t for t in TERMS_MONTHS if t > elapsed[i] + 12)
    ltv = np.clip(rng.beta(6, 3, n) * 0.95, 0.3, 0.95)
    original_balance = np.round(property_value * ltv, -2)
    rate = np.round(np.array([_base_rate(d.year) for d in orig]) + rng.normal(0.4, 0.35, n), 2)
    rate = np.clip(rate, 1.2, 7.5)
    repayment_type = rng.choice(["Repayment", "Interest Only"], n, p=[0.88, 0.12])

    months_elapsed = ((SNAPSHOT.year - orig.year) * 12 + (SNAPSHOT.month - orig.month)).to_numpy()
    amortised = _amortised_balance(original_balance, rate, term, months_elapsed)
    current_balance = np.round(np.where(repayment_type == "Repayment", amortised, original_balance), 2)
    maturity = [d + pd.DateOffset(months=int(t)) for d, t in zip(orig, term)]

    df = pd.DataFrame({
        "row_id": np.arange(n),
        "loan_number": [f"LN{100000 + i}" for i in range(n)],
        "region": region,
        "property_type": ptype,
        "property_value": property_value,
        "original_balance": original_balance,
        "current_balance": current_balance,
        "interest_rate_pct": rate,
        "repayment_type": repayment_type,
        "origination_date": orig,
        "original_term_months": term,
        "maturity_date": pd.to_datetime(maturity),
        "epc_rating": rng.choice(EPC, n, p=EPC_P),
        "months_in_arrears": rng.choice([0, 0, 0, 0, 0, 0, 0, 0, 1, 2, 3], n),
    })
    # EPC is genuinely missing for some older properties: that is normal, not an error
    df.loc[rng.random(n) < 0.04, "epc_rating"] = None
    return apply_drift(df, seed) if drift else df


# ---------------------------------------------------------------------------
# Balance drift. Real balances do not follow the formula on today's rate:
#   1. product resets: most UK loans start on a 2 or 5 year fix, then move to
#      a new fix at the market rate of the day, or fall onto the lender's
#      standard variable rate (SVR). The tape shows only TODAY's rate, so the
#      balance was built up at rates the tape does not show. At each reset the
#      payment is recalculated over the remaining term.
#   2. overpayments: some borrowers overpay, typically up to the 10% a year
#      most lenders allow without a charge.
#   3. arrears: a borrower N months in arrears has made N fewer payments.
# These are ASSUMPTIONS with made-up but plausible shares. They are not fitted
# to real data, so any false positive rate measured on drifted tapes is only
# as good as these assumptions.
# ---------------------------------------------------------------------------

DRIFT = {
    "fix_months": ([24, 60], [0.6, 0.4]),  # length of each fixed-rate product
    "svr_share_at_reset": 0.2,             # share of resets that fall onto SVR and stay there
    "svr_margin_pct": 3.5,                 # SVR = market rate + this margin
    "overpayer_share": 0.15,
    "overpay_pct_per_year": (1.0, 10.0),   # uniform range, % of balance per year
}


def _amortise(principal, rate_pct, remaining_term, months):
    """Balance after `months` payments of a loan with `remaining_term` months left."""
    if months <= 0:
        return principal
    r = rate_pct / 1200
    if r == 0:
        return principal * (1 - months / remaining_term)
    f = (1 + r) ** remaining_term
    return principal * (f - (1 + r) ** months) / (f - 1)


def apply_drift(clean: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Rebuild rate and balance through a history of product resets,
    overpayments and missed payments. Uses its own random stream, so a tape
    generated with drift=False is unchanged by this code existing."""
    rng = np.random.default_rng([seed, 2026])
    df = clean.copy()
    orig = pd.to_datetime(df.origination_date)
    elapsed = ((SNAPSHOT.year - orig.dt.year) * 12 + (SNAPSHOT.month - orig.dt.month)).to_numpy()
    lengths, probs = DRIFT["fix_months"]
    lo, hi = DRIFT["overpay_pct_per_year"]
    rates, balances = [], []
    for i in range(len(df)):
        repay = df.repayment_type.iat[i] == "Repayment"
        bal, rate = float(df.original_balance.iat[i]), float(df.interest_rate_pct.iat[i])
        remaining = int(df.original_term_months.iat[i])
        to_pay = max(int(elapsed[i]) - int(df.months_in_arrears.iat[i]), 0) if repay else 0
        t, on_svr = 0, False
        while True:
            seg = int(elapsed[i]) - t if on_svr else min(int(rng.choice(lengths, p=probs)), int(elapsed[i]) - t)
            paid = min(seg, to_pay)
            if repay:
                bal = _amortise(bal, rate, remaining, paid)
                remaining -= paid
                to_pay -= paid
            t += seg
            if t >= elapsed[i]:
                break
            market = _base_rate(orig.dt.year.iat[i] + t // 12)
            if rng.random() < DRIFT["svr_share_at_reset"]:
                rate, on_svr = market + DRIFT["svr_margin_pct"], True
            else:
                rate = float(np.clip(market + rng.normal(0.4, 0.35), 1.2, 7.5))
        if rng.random() < DRIFT["overpayer_share"]:
            bal *= (1 - rng.uniform(lo, hi) / 100) ** (elapsed[i] / 12)
        rates.append(round(rate, 2))
        balances.append(round(bal, 2))
    df["interest_rate_pct"] = rates
    df["current_balance"] = balances
    return df


@dataclass
class ErrorSpec:
    name: str
    share: float  # fraction of rows affected
    description: str


ERROR_SPECS = [
    ErrorSpec("missing_loan_number", 0.004, "identifier blank"),
    ErrorSpec("missing_current_balance", 0.004, "critical numeric field blank"),
    ErrorSpec("duplicate_row", 0.004, "whole record repeated"),
    ErrorSpec("duplicate_loan_number", 0.003, "two different records share an identifier"),
    ErrorSpec("maturity_before_origination", 0.003, "dates swapped"),
    ErrorSpec("maturity_term_mismatch", 0.004, "maturity does not equal origination plus term"),
    ErrorSpec("balance_above_original", 0.004, "repayment loan balance has grown"),
    ErrorSpec("stale_balance", 0.006, "repayment loan never updated for payments"),
    ErrorSpec("property_value_extra_zero", 0.003, "keying error, value x10"),
    ErrorSpec("current_balance_extra_zero", 0.003, "keying error, balance x10"),
    ErrorSpec("rate_stored_as_decimal", 0.004, "4.25 stored as 0.0425"),
    ErrorSpec("negative_balance", 0.002, "sign error"),
    ErrorSpec("invalid_epc", 0.003, "value outside A to G"),
    ErrorSpec("invalid_region", 0.003, "misspelt category"),
    ErrorSpec("future_origination", 0.002, "origination after the tape date"),
]


def inject_errors(clean: pd.DataFrame, seed: int = 7) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (corrupted tape, ground truth). Each affected row gets exactly
    one injected error so that results are easy to attribute."""
    rng = np.random.default_rng(seed)
    df = clean.copy()
    df["epc_rating"] = df["epc_rating"].astype(object)
    df["region"] = df["region"].astype(object)
    df["loan_number"] = df["loan_number"].astype(object)
    available = set(df.index)
    truth = []

    def take(k, cond=None):
        pool = [i for i in available if cond is None or cond(df.loc[i])]
        chosen = list(rng.choice(pool, size=min(k, len(pool)), replace=False))
        available.difference_update(chosen)
        return chosen

    n = len(df)
    extra_rows = []
    for spec in ERROR_SPECS:
        k = max(1, int(round(spec.share * n)))
        repayment_old = lambda r: r.repayment_type == "Repayment" and r.origination_date < pd.Timestamp("2023-01-01")
        if spec.name == "missing_loan_number":
            rows = take(k); df.loc[rows, "loan_number"] = None
        elif spec.name == "missing_current_balance":
            rows = take(k); df.loc[rows, "current_balance"] = np.nan
        elif spec.name == "duplicate_row":
            rows = take(k); extra_rows += [("dup", r) for r in rows]
        elif spec.name == "duplicate_loan_number":
            rows = take(k)
            donors = take(k)
            for r, d in zip(rows, donors):
                df.at[r, "loan_number"] = df.at[d, "loan_number"]
                truth.append((d, spec.name))  # both rows are part of the clash
        elif spec.name == "maturity_before_origination":
            rows = take(k)
            df.loc[rows, ["origination_date", "maturity_date"]] = df.loc[rows, ["maturity_date", "origination_date"]].to_numpy()
        elif spec.name == "maturity_term_mismatch":
            rows = take(k)
            df.loc[rows, "maturity_date"] = df.loc[rows, "maturity_date"] + pd.to_timedelta(rng.integers(400, 2000, len(rows)), unit="D")
        elif spec.name == "balance_above_original":
            rows = take(k, repayment_old)
            df.loc[rows, "current_balance"] = (df.loc[rows, "original_balance"] * rng.uniform(1.05, 1.25, len(rows))).round(2)
        elif spec.name == "stale_balance":
            rows = take(k, repayment_old)
            df.loc[rows, "current_balance"] = df.loc[rows, "original_balance"]
        elif spec.name == "property_value_extra_zero":
            rows = take(k); df.loc[rows, "property_value"] *= 10
        elif spec.name == "current_balance_extra_zero":
            rows = take(k, lambda r: r.current_balance > 20_000); df.loc[rows, "current_balance"] *= 10
        elif spec.name == "rate_stored_as_decimal":
            rows = take(k); df.loc[rows, "interest_rate_pct"] = (df.loc[rows, "interest_rate_pct"] / 100).round(4)
        elif spec.name == "negative_balance":
            rows = take(k); df.loc[rows, "current_balance"] *= -1
        elif spec.name == "invalid_epc":
            rows = take(k); df.loc[rows, "epc_rating"] = rng.choice(["H", "N/A", "Unknown", "c+"], len(rows))
        elif spec.name == "invalid_region":
            rows = take(k); df.loc[rows, "region"] = rng.choice(["Lodnon", "West Midland", "N. East", "Yorkshire"], len(rows))
        elif spec.name == "future_origination":
            rows = take(k)
            df.loc[rows, "origination_date"] = pd.Timestamp("2027-03-01")
            df.loc[rows, "maturity_date"] = [pd.Timestamp("2027-03-01") + pd.DateOffset(months=int(t)) for t in df.loc[rows, "original_term_months"]]
        if spec.name != "duplicate_row":
            truth += [(r, spec.name) for r in rows]

    # append exact duplicates; the copy (not the original) is the error
    if extra_rows:
        dups = df.loc[[r for _, r in extra_rows]].copy()
        start = df["row_id"].max() + 1
        dups["row_id"] = np.arange(start, start + len(dups))
        truth += [(rid, "duplicate_row") for rid in dups["row_id"]]
        df = pd.concat([df, dups], ignore_index=True)

    # map index-based truth to row_id (index == row_id for original rows)
    gt = pd.DataFrame(truth, columns=["row_id", "error_type"]).drop_duplicates()
    df = df.sample(frac=1, random_state=seed).reset_index(drop=True)  # shuffle like a real file
    return df, gt.sort_values("row_id").reset_index(drop=True)


HELD_OUT_SPECS = [
    ErrorSpec("rates_swapped_between_loans", 0.006, "plausible rate from another loan"),
    ErrorSpec("balance_off_by_8pct", 0.006, "balance wrong but plausible"),
    ErrorSpec("term_typo_30_for_300", 0.004, "term keyed as 30 instead of 300, dates left correct"),
    ErrorSpec("property_type_mislabelled", 0.006, "category valid but wrong"),
    ErrorSpec("origination_shifted_one_year", 0.004, "origination and maturity both moved a year"),
]


def inject_held_out_errors(clean: pd.DataFrame, seed: int = 11) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Errors the rules were NOT written to catch. Used to test how well the
    checker generalises, which is the honest measure of its value."""
    rng = np.random.default_rng(seed)
    df = clean.copy()
    df["property_type"] = df["property_type"].astype(object)
    pool = list(df.index)
    rng.shuffle(pool)
    truth, pos = [], 0
    n = len(df)
    for spec in HELD_OUT_SPECS:
        k = max(1, int(round(spec.share * n)))
        if spec.name == "term_typo_30_for_300":
            cand = [i for i in pool[pos:] if df.at[i, "original_term_months"] == 300][:k]
            pool = [i for i in pool if i not in cand]
            rows = cand
        else:
            rows = pool[pos:pos + k]; pos += k
        if spec.name == "rates_swapped_between_loans":
            df.loc[rows, "interest_rate_pct"] = rng.permutation(df.loc[rows, "interest_rate_pct"].to_numpy())
            rows = [r for r in rows if df.at[r, "interest_rate_pct"] != clean.at[r, "interest_rate_pct"]]
        elif spec.name == "balance_off_by_8pct":
            df.loc[rows, "current_balance"] = (df.loc[rows, "current_balance"] * rng.choice([0.92, 1.08], len(rows))).round(2)
        elif spec.name == "term_typo_30_for_300":
            df.loc[rows, "original_term_months"] = 30
        elif spec.name == "property_type_mislabelled":
            new = [rng.choice([p for p in PROPERTY_TYPES if p != df.at[r, "property_type"]]) for r in rows]
            df.loc[rows, "property_type"] = new
        elif spec.name == "origination_shifted_one_year":
            df.loc[rows, "origination_date"] = df.loc[rows, "origination_date"] - pd.DateOffset(years=1)
            df.loc[rows, "maturity_date"] = df.loc[rows, "maturity_date"] - pd.DateOffset(years=1)
        truth += [(r, spec.name) for r in rows]
    gt = pd.DataFrame(truth, columns=["row_id", "error_type"]).drop_duplicates()
    return df.sample(frac=1, random_state=seed).reset_index(drop=True), gt


# ---------------------------------------------------------------------------
# Held-out set 2. Frozen on 2026-12-11, BEFORE it was run against the rules.
#
# Why a second set: W08 (amortisation check) was added after looking at the
# results on held-out set 1, so set 1 can no longer measure W08 fairly.
# These types are new mechanisms, not variants of set 1. They were chosen
# for realism, not to suit any rule, and the predicted outcome for each was
# written down here before the first run. Nothing in the rules or in these
# specs may be changed in response to the results; a change means a set 3.
#
# Honest limit: they were written by someone who knew what W08 does, so
# this is fairer than set 1 but not a blind test.
# ---------------------------------------------------------------------------

FRESH_SPECS = [
    ErrorSpec("balance_in_thousands", 0.005, "balance reported in £000s, e.g. 125.3 for £125,300"),
    ErrorSpec("balance_one_year_stale", 0.005, "repayment balance as it was 12 months before the tape date"),
    ErrorSpec("repayment_type_flipped", 0.005, "Repayment labelled Interest Only, or the reverse"),
    ErrorSpec("balance_from_another_loan", 0.005, "misaligned paste: current balance belongs to a different loan"),
    ErrorSpec("origination_day_month_swapped", 0.005, "UK/US date confusion: 01/03/2019 read as 3 January 2019"),
    ErrorSpec("original_balance_is_property_value", 0.005, "wrong field copied into original advance"),
    ErrorSpec("arrears_longer_than_loan", 0.005, "months in arrears exceeds months since origination"),
]

# Written before the first run. Compared with the actual result in the report.
FRESH_PREDICTIONS = {
    "balance_in_thousands": "W08 catches nearly all",
    "balance_one_year_stale": "W08 catches some; drift is near the 2% tolerance on long loans",
    "repayment_type_flipped": "W08 catches most; young loans have barely paid down so are missed",
    "balance_from_another_loan": "W08 catches most; W05 and W07 catch some",
    "origination_day_month_swapped": "W04 catches when the shift is over 31 days (March onwards); February missed",
    "original_balance_is_property_value": "W08 catches most",
    "arrears_longer_than_loan": "Nothing: no rule looks at arrears",
}


def _months_elapsed(orig: pd.Series) -> pd.Series:
    orig = pd.to_datetime(orig)
    return (SNAPSHOT.year - orig.dt.year) * 12 + (SNAPSHOT.month - orig.dt.month)


def inject_fresh_held_out_errors(clean: pd.DataFrame, seed: int = 13) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Held-out set 2 (see FRESH_SPECS). One error per affected row."""
    rng = np.random.default_rng(seed)
    df = clean.copy()
    df["repayment_type"] = df["repayment_type"].astype(object)
    elapsed = _months_elapsed(df["origination_date"])
    available = set(df.index)
    truth = []

    def take(k, mask=None):
        pool = sorted(available if mask is None else available & set(df.index[mask]))
        chosen = list(rng.choice(pool, size=min(k, len(pool)), replace=False))
        available.difference_update(chosen)
        return chosen

    n = len(df)
    for spec in FRESH_SPECS:
        k = max(1, int(round(spec.share * n)))
        if spec.name == "balance_in_thousands":
            rows = take(k, df.current_balance > 0)
            df.loc[rows, "current_balance"] = (df.loc[rows, "current_balance"] / 1000).round(2)
        elif spec.name == "balance_one_year_stale":
            rows = take(k, (df.repayment_type == "Repayment") & (elapsed >= 13))
            df.loc[rows, "current_balance"] = np.round(_amortised_balance(
                df.loc[rows, "original_balance"], df.loc[rows, "interest_rate_pct"],
                df.loc[rows, "original_term_months"], elapsed[rows] - 12), 2)
        elif spec.name == "repayment_type_flipped":
            rows = take(k)
            df.loc[rows, "repayment_type"] = df.loc[rows, "repayment_type"].map(
                {"Repayment": "Interest Only", "Interest Only": "Repayment"})
        elif spec.name == "balance_from_another_loan":
            rows = take(k)
            donors = rng.choice([i for i in df.index if i not in rows], size=len(rows), replace=False)
            df.loc[rows, "current_balance"] = clean.loc[donors, "current_balance"].to_numpy()
        elif spec.name == "origination_day_month_swapped":
            rows = take(k, pd.to_datetime(df.origination_date).dt.month > 1)  # January would be unchanged
            o = pd.to_datetime(df.loc[rows, "origination_date"])
            df.loc[rows, "origination_date"] = pd.to_datetime(
                {"year": o.dt.year, "month": o.dt.day, "day": o.dt.month})
        elif spec.name == "original_balance_is_property_value":
            rows = take(k)
            df.loc[rows, "original_balance"] = df.loc[rows, "property_value"]
        elif spec.name == "arrears_longer_than_loan":
            rows = take(k)
            df.loc[rows, "months_in_arrears"] = elapsed[rows] + rng.integers(6, 37, len(rows))
        truth += [(r, spec.name) for r in rows]

    gt = pd.DataFrame(truth, columns=["row_id", "error_type"])
    return df.sample(frac=1, random_state=seed).reset_index(drop=True), gt.sort_values("row_id").reset_index(drop=True)


# ---------------------------------------------------------------------------
# Held-out set 3. Error types frozen on 2026-12-11 BEFORE the band version of
# W08 was designed, so the design could not be shaped by them. Predictions
# (SET3_PREDICTIONS) were added after the design but before the first run.
# Mechanisms are new: none is a variant of sets 1 or 2. Same rule as set 2:
# never edit after the first run; a change means a set 4.
# ---------------------------------------------------------------------------

SET3_SPECS = [
    ErrorSpec("balance_is_monthly_payment", 0.005, "monthly payment keyed into the balance field"),
    ErrorSpec("rate_is_tracker_margin", 0.005, "tracker margin (e.g. 1.25) stored instead of the full rate"),
    ErrorSpec("near_duplicate_loan_number", 0.004, "record repeated with the loan number in a different format"),
    ErrorSpec("balance_doubled", 0.005, "joint borrowers' record counted twice into one balance"),
    ErrorSpec("maturity_extended_term_unchanged", 0.005, "term extension recorded on maturity date only"),
    ErrorSpec("original_balance_in_thousands", 0.005, "original advance reported in £000s"),
    ErrorSpec("balance_straight_line", 0.005, "system reduced the balance in equal slices, ignoring interest"),
]

# Written after the band W08 was designed (allowance 7.5% a year chosen on clean
# drifted tapes) and BEFORE set 3 was first run.
SET3_PREDICTIONS: dict[str, str] = {
    "balance_is_monthly_payment": "Band W08 catches nearly all: far below any plausible balance",
    "rate_is_tracker_margin": "Nothing (band ignores the stated rate; margins sit above W01's 0.5% floor)",
    "near_duplicate_loan_number": "Nothing: C03 and C04 compare loan numbers exactly",
    "balance_doubled": "Nearly all: W05 for young loans, band W08 (above the high edge) for older ones",
    "maturity_extended_term_unchanged": "W04 catches all (shift of 2 years or more)",
    "original_balance_in_thousands": "W05 catches all; W08 skips them (expected balance under £1,000)",
    "balance_straight_line": "Almost none: the gap is smaller than the 7.5% a year overpayment allowance",
}


def inject_set3_errors(clean: pd.DataFrame, seed: int = 17) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Held-out set 3 (see SET3_SPECS). One error per affected row; the
    near-duplicate is an extra row and the extra row is the error."""
    rng = np.random.default_rng(seed)
    df = clean.copy()
    df["loan_number"] = df["loan_number"].astype(object)
    elapsed = _months_elapsed(df["origination_date"])
    available = set(df.index)
    truth, extra = [], None

    def take(k, mask=None):
        pool = sorted(available if mask is None else available & set(df.index[mask]))
        chosen = list(rng.choice(pool, size=min(k, len(pool)), replace=False))
        available.difference_update(chosen)
        return chosen

    n = len(df)
    for spec in SET3_SPECS:
        k = max(1, int(round(spec.share * n)))
        if spec.name == "balance_is_monthly_payment":
            rows = take(k)
            r = df.loc[rows, "interest_rate_pct"] / 1200
            nn = df.loc[rows, "original_term_months"]
            p = df.loc[rows, "original_balance"]
            pay = np.where(df.loc[rows, "repayment_type"] == "Repayment", p * r / (1 - (1 + r) ** -nn), p * r)
            df.loc[rows, "current_balance"] = np.round(pay, 2)
        elif spec.name == "rate_is_tracker_margin":
            rows = take(k)
            df.loc[rows, "interest_rate_pct"] = np.round(rng.uniform(0.75, 2.0, len(rows)), 2)
        elif spec.name == "near_duplicate_loan_number":
            rows = take(k)
            copies = df.loc[rows].copy()
            fmt = [lambda s: s.lower(), lambda s: s + " ", lambda s: s.replace("LN", "LN-"), lambda s: "0" + s]
            copies["loan_number"] = [fmt[i % 4](v) for i, v in enumerate(copies.loan_number)]
            start = df["row_id"].max() + 1
            copies["row_id"] = np.arange(start, start + len(copies))
            extra = copies
            truth += [(rid, spec.name) for rid in copies.row_id]
            continue
        elif spec.name == "balance_doubled":
            rows = take(k)
            df.loc[rows, "current_balance"] = df.loc[rows, "current_balance"] * 2
        elif spec.name == "maturity_extended_term_unchanged":
            rows = take(k)
            df.loc[rows, "maturity_date"] = [d + pd.DateOffset(months=int(m)) for d, m in
                                             zip(df.loc[rows, "maturity_date"], rng.integers(24, 121, len(rows)))]
        elif spec.name == "original_balance_in_thousands":
            rows = take(k)
            df.loc[rows, "original_balance"] = (df.loc[rows, "original_balance"] / 1000).round(1)
        elif spec.name == "balance_straight_line":
            rows = take(k, (df.repayment_type == "Repayment") & (elapsed >= 24))
            done = np.minimum(elapsed[rows], df.loc[rows, "original_term_months"]) / df.loc[rows, "original_term_months"]
            df.loc[rows, "current_balance"] = (df.loc[rows, "original_balance"] * (1 - done)).round(2)
        truth += [(df.at[r, "row_id"], spec.name) for r in rows]
    if extra is not None:
        df = pd.concat([df, extra], ignore_index=True)
    gt = pd.DataFrame(truth, columns=["row_id", "error_type"])
    return df.sample(frac=1, random_state=seed).reset_index(drop=True), gt.sort_values("row_id").reset_index(drop=True)


# ---------------------------------------------------------------------------
# Property value error suite, for the outlier method comparison
# (run_outlier_study.py). Frozen on 2026-12-11 before the study was first run,
# with predictions written at the same time. Only property_value is changed,
# so any flag on another row is a false positive.
# ---------------------------------------------------------------------------

PROPERTY_VALUE_SPECS = [
    ErrorSpec("value_extra_zero", 0.004, "x10 keying error"),
    ErrorSpec("value_missing_zero", 0.004, "/10 keying error"),
    ErrorSpec("value_in_thousands", 0.004, "reported in £000s"),
    ErrorSpec("value_digits_transposed", 0.004, "first two digits swapped, e.g. 245,000 -> 425,000"),
    ErrorSpec("value_from_another_loan", 0.004, "misaligned paste from a random other loan"),
    ErrorSpec("value_placeholder", 0.004, "system default such as 1 or 9,999,999"),
    ErrorSpec("value_stale_original", 0.004, "valuation at origination, not indexed to today"),
]

PROPERTY_VALUE_PREDICTIONS = {
    "value_extra_zero": "Segment robust catches nearly all; global raw z misses cheap regions (a x10 North East flat looks like a London house)",
    "value_missing_zero": "Log-scale methods catch nearly all; global raw z catches none (cannot see low values on a right-skewed scale)",
    "value_in_thousands": "All log-scale methods catch all; global raw z none",
    "value_digits_transposed": "Partial for every method; only large swaps (e.g. 19x to 91x) stand out",
    "value_from_another_loan": "Segment methods catch some (cross-region swaps); global methods almost none",
    "value_placeholder": "Log methods catch both ends; global raw z catches only the high placeholder",
    "value_stale_original": "Almost none for any method: a 20-45% drop is inside normal spread",
}


def inject_property_value_errors(clean: pd.DataFrame, seed: int = 19, scale: float = 1.0
                                 ) -> tuple[pd.DataFrame, pd.DataFrame]:
    """scale multiplies every share, to test how methods cope as errors become common."""
    rng = np.random.default_rng(seed)
    df = clean.copy()
    elapsed = _months_elapsed(df["origination_date"])
    available = set(df.index)
    truth = []

    def take(k, mask=None):
        pool = sorted(available if mask is None else available & set(df.index[mask]))
        chosen = list(rng.choice(pool, size=min(k, len(pool)), replace=False))
        available.difference_update(chosen)
        return chosen

    n = len(df)
    for spec in PROPERTY_VALUE_SPECS:
        k = max(1, int(round(spec.share * scale * n)))
        v = df["property_value"]
        if spec.name == "value_extra_zero":
            rows = take(k); df.loc[rows, "property_value"] = v[rows] * 10
        elif spec.name == "value_missing_zero":
            rows = take(k); df.loc[rows, "property_value"] = (v[rows] / 10).round()
        elif spec.name == "value_in_thousands":
            rows = take(k); df.loc[rows, "property_value"] = (v[rows] / 1000).round(1)
        elif spec.name == "value_digits_transposed":
            def swap(x):
                d = str(int(x))
                return float(d[1] + d[0] + d[2:])
            ok = v.map(lambda x: len(str(int(x))) >= 2 and str(int(x))[0] != str(int(x))[1] and str(int(x))[1] != "0")
            rows = take(k, ok); df.loc[rows, "property_value"] = v[rows].map(swap)
        elif spec.name == "value_from_another_loan":
            rows = take(k)
            donors = rng.choice([i for i in df.index if i not in rows], size=len(rows), replace=False)
            df.loc[rows, "property_value"] = clean.loc[donors, "property_value"].to_numpy()
        elif spec.name == "value_placeholder":
            rows = take(k); df.loc[rows, "property_value"] = rng.choice([1.0, 9_999_999.0], len(rows))
        elif spec.name == "value_stale_original":
            rows = take(k, elapsed >= 60)
            df.loc[rows, "property_value"] = (v[rows] * rng.uniform(0.55, 0.8, len(rows))).round(-3)
        truth += [(df.at[r, "row_id"], spec.name) for r in rows]
    gt = pd.DataFrame(truth, columns=["row_id", "error_type"])
    return df.sample(frac=1, random_state=seed).reset_index(drop=True), gt.sort_values("row_id").reset_index(drop=True)


def ledger_totals(clean: pd.DataFrame) -> dict:
    """Control totals a client's ledger would report, used for reconciliation."""
    return {"loan_count": int(len(clean)), "total_current_balance": round(float(clean["current_balance"].sum()), 2)}


CLIENT_HEADERS = {  # how a typical client file might name our fields
    "loan_number": "Loan No", "region": "Region", "property_type": "Prop Type",
    "property_value": "Current Valuation", "original_balance": "Orig. Advance",
    "current_balance": "Curr Bal", "interest_rate_pct": "Int Rate", "repayment_type": "Repayment Method",
    "origination_date": "Completion Date", "original_term_months": "Term (months)",
    "maturity_date": "Redemption Date", "epc_rating": "EPC", "months_in_arrears": "Arrears Months",
}


def to_client_format(tape: pd.DataFrame) -> pd.DataFrame:
    """Dress a synthetic tape up like a client export: client column names,
    UK dates, £ and thousands separators, an extra column we do not use, and
    no row_id. Used to demo and test run_check.py end to end."""
    df = tape.drop(columns="row_id").copy()
    for col in ("origination_date", "maturity_date"):
        df[col] = pd.to_datetime(df[col]).dt.strftime("%d/%m/%Y")
    for col in ("property_value", "original_balance", "current_balance"):
        df[col] = df[col].map(lambda v: "" if pd.isna(v) else f"£{v:,.2f}")
    df["Broker Name"] = "Broker " + (tape["row_id"] % 7).astype(str)
    return df.rename(columns=CLIENT_HEADERS)


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    ap = argparse.ArgumentParser(description="Write a synthetic client-style tape with seeded errors.")
    ap.add_argument("--out", default="outputs/demo_tape.csv")
    ap.add_argument("--n", type=int, default=5000)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    clean = generate_clean_tape(n=a.n, seed=a.seed)
    tape, truth = inject_errors(clean, seed=a.seed)
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    client = to_client_format(tape)
    client.to_excel(out, index=False) if out.suffix == ".xlsx" else client.to_csv(out, index=False)
    led = ledger_totals(clean)
    print(f"Wrote {len(client):,} rows to {out} ({truth.row_id.nunique()} rows with seeded errors)")
    print(f"Ledger totals: --ledger-count {led['loan_count']} --ledger-balance {led['total_current_balance']}")
