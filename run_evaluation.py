"""Produce every evaluation number in the README from scratch.

    python run_evaluation.py            # writes results/

Fixed design (do not change it to improve a result):
  tapes     seeds 1..10, 5,000 loans each; tape i uses generate_clean_tape(seed=i)
            and the injector with seed=i
  worlds    exact    balances follow the amortisation formula on today's rate
            drifted  balances built through rate resets, overpayments and
                     arrears (synth.apply_drift); the drift shares are
                     assumptions, not fitted to real data
  checkers  v1              the dissertation approach (blanks, exact duplicates, |z| > 3)
            v2, legacy W08  catalogue with the original W08 (formula on today's rate)
            v2, band W08    catalogue with the band W08 (the live version)
            v2 without W08  the same without any W08, to isolate its effect
  test sets seeded      15 types the rules were written for (partly circular)
            held-out 1  5 types; W08 was added AFTER seeing these results
            held-out 2  7 new types frozen before their first run
            held-out 3  7 new types frozen before the band W08 was designed
                        (`--dev` leaves it out, for developing rules without seeing it)
  scoring   pooled over the 10 tapes; ranges are the min and max single tape;
            exact duplicates are scored per group (see evaluate.py)
  band W08 overpayment allowance, chosen by a rule fixed before the sweep
            was first run: the smallest value in ALLOWANCE_GRID whose false
            positive rate on CLEAN drifted tapes is at most FP_BUDGET. It uses
            no error labels, so no held-out set is used to tune it.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import pandas as pd

from loandq.engine import Rule, load_rules, run_rules
from loandq.evaluate import _units, duplicate_units, v1_baseline
from loandq.synth import (DRIFT, FRESH_PREDICTIONS, SET3_PREDICTIONS, generate_clean_tape, inject_errors,
                          inject_fresh_held_out_errors, inject_held_out_errors, inject_set3_errors)

SEEDS = range(1, 11)
N = 5000
RULES_PATH = Path(__file__).parent / "rules" / "loan_tape_rules.yaml"
LEGACY_PATH = Path(__file__).parent / "rules" / "legacy_w08.yaml"
RULES = load_rules(RULES_PATH)
OTHER_RULES = [r for r in RULES if r.id != "W08"]
SETS = {
    "Seeded (15 types)": inject_errors,
    "Held-out 1 (5 types, W08 tuned after)": inject_held_out_errors,
    "Held-out 2 (7 new types, frozen)": inject_fresh_held_out_errors,
    "Held-out 3 (7 new types, frozen before band W08)": inject_set3_errors,
}
PREDICTIONS = {"Held-out 2 (7 new types, frozen)": FRESH_PREDICTIONS,
               "Held-out 3 (7 new types, frozen before band W08)": SET3_PREDICTIONS}
W08_GRID = [0.02, 0.05, 0.10, 0.15, 0.20, 0.30, 0.50]
ALLOWANCE_GRID = [0, 1, 2, 3, 5, 7.5, 10]  # band W08 overpayment allowance, % of balance a year
FP_BUDGET = 0.02  # at most 2% of clean loans flagged by W08: about 100 reviews on a 5,000 loan tape
CHECKERS = ("v1", "v2", "v2 - W08")


def build_tapes(inject, drift: bool) -> list[dict]:
    """Build each test tape once, with the flags of every rule except W08."""
    out = []
    for s in SEEDS:
        tape, truth = inject(generate_clean_tape(N, seed=s, drift=drift), seed=s)
        units = duplicate_units(tape)
        truth = truth.assign(unit=truth.row_id.map(lambda i: units.get(i, i))).drop_duplicates("unit")
        out.append({"tape": tape, "truth": truth, "units": units, "other_flags": run_rules(tape, OTHER_RULES)})
    return out


def evaluate_set(tapes: list[dict], w08: Rule) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    """Return (summary per checker, recall per type per checker, which rules caught each type)."""
    pooled = {c: Counter() for c in CHECKERS}
    per_tape = {c: [] for c in CHECKERS}
    by_type = {c: Counter() for c in CHECKERS}
    type_total, rules_hit = Counter(), {}
    for t in tapes:
        tape, truth, units = t["tape"], t["truth"], t["units"]
        flags = pd.concat([t["other_flags"], run_rules(tape, [w08])], ignore_index=True)
        errors = flags[flags.severity != "info"]
        bad = set(truth.unit)
        type_total.update(truth.error_type)
        e = errors.assign(unit=errors.row_id.map(lambda i: units.get(i, i)))
        for etype, grp in truth.groupby("error_type"):
            hits = e[e.unit.isin(grp.unit)]
            rules_hit.setdefault(etype, Counter()).update(hits.drop_duplicates(["unit", "rule_id"]).rule_id)
        flagged = {"v1": v1_baseline(tape), "v2": set(errors.row_id),
                   "v2 - W08": set(errors.loc[errors.rule_id != "W08", "row_id"])}
        for name, ids in flagged.items():
            f = _units(ids, units)
            tp = len(f & bad)
            pooled[name].update(tp=tp, bad=len(bad), flagged=len(f))
            per_tape[name].append((tp / len(bad), tp / len(f) if f else float("nan")))
            by_type[name].update(truth.loc[truth.unit.isin(f), "error_type"])

    summary = []
    for name, c in pooled.items():
        r = [x[0] for x in per_tape[name]]
        p = [x[1] for x in per_tape[name]]
        summary.append({"checker": name, "errors": c["bad"], "flagged": c["flagged"], "caught": c["tp"],
                        "recall": c["tp"] / c["bad"], "recall_range": (min(r), max(r)),
                        "precision": c["tp"] / c["flagged"], "precision_range": (min(p), max(p))})
    types = pd.DataFrame({name: {k: by_type[name][k] / type_total[k] for k in type_total} for name in CHECKERS})
    types.insert(0, "errors", pd.Series(type_total))
    hits = pd.Series({k: ", ".join(f"{rid} {n / type_total[k]:.0%}" for rid, n in rules_hit[k].most_common(3))
                      or "none" for k in type_total}, name="rules that fired (share of errors)")
    return pd.DataFrame(summary).set_index("checker"), types.sort_index(), hits.sort_index()


def clean_tapes(drift: bool) -> list[pd.DataFrame]:
    return [generate_clean_tape(N, seed=s, drift=drift) for s in SEEDS]


def clean_false_positives(tapes: list[pd.DataFrame], rules: list[Rule]) -> pd.DataFrame:
    """Flags raised on tapes with NO injected errors: every one is a false positive."""
    counts = Counter()
    for tape in tapes:
        counts.update(run_rules(tape, rules).drop_duplicates(["row_id", "rule_id"]).rule_id)
    total = N * len(tapes)
    rows = [{"rule_id": r.id, "rule": r.name, "severity": r.severity, "flags": counts[r.id],
             "rate": counts[r.id] / total} for r in rules]
    return pd.DataFrame(rows).set_index("rule_id")


# ------------------------------------------------------------------ output ---

def pct(x) -> str:
    return f"{x:.1%}"


def md_table(df: pd.DataFrame) -> str:
    cols = [df.index.name or ""] + list(df.columns)
    lines = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    for idx, row in df.iterrows():
        lines.append("| " + " | ".join([str(idx)] + [str(v) for v in row]) + " |")
    return "\n".join(lines)


def show_fp(fp: pd.DataFrame) -> pd.DataFrame:
    return fp.assign(rate=fp.rate.map(lambda x: f"{x:.2%}"))


def slug(set_name: str) -> str:
    return set_name.split(" (")[0].lower().replace(" ", "_").replace("-", "")


def band_w08(allowance: float) -> Rule:
    rules = load_rules(RULES_PATH, overrides={"overpay_allowance_pct_per_year": allowance})
    return next(r for r in rules if r.id == "W08")


def legacy_w08(tolerance: float = 0.02) -> Rule:
    rules = load_rules(LEGACY_PATH, overrides={"amortisation_tolerance": tolerance})
    return next(r for r in rules if r.id == "W08")


def w08_fp_rate(rule: Rule, tapes: list[pd.DataFrame]) -> float:
    return sum(run_rules(t, [rule]).row_id.nunique() for t in tapes) / (N * len(tapes))


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev", action="store_true",
                    help="leave out held-out set 3 (for developing rules without looking at it)")
    args = ap.parse_args()
    sets = {k: v for k, v in SETS.items() if not (args.dev and v is inject_set3_errors)}
    out = Path("results_dev" if args.dev else "results")
    out.mkdir(exist_ok=True)
    for old in out.glob("*.csv"):
        old.unlink()  # generated files only: never leave stale numbers behind

    print("Clean tapes ...")
    exact_clean, drifted_clean = clean_tapes(drift=False), clean_tapes(drift=True)

    # 1. choose the band W08 overpayment allowance: clean drifted tapes only, no labels
    allow = []
    for a in ALLOWANCE_GRID:
        rule = band_w08(a)
        allow.append({"overpay allowance (% a year)": a,
                      "W08 false positives, clean drifted": w08_fp_rate(rule, drifted_clean),
                      "W08 false positives, clean exact": w08_fp_rate(rule, exact_clean)})
    allow = pd.DataFrame(allow).set_index("overpay allowance (% a year)")
    allow.to_csv(out / "band_w08_allowance_sweep.csv")
    ok = [a for a in ALLOWANCE_GRID if allow.loc[a, "W08 false positives, clean drifted"] <= FP_BUDGET]
    chosen = ok[0] if ok else None
    band = band_w08(chosen if chosen is not None else ALLOWANCE_GRID[-1])
    legacy = legacy_w08()
    print(f"  chosen allowance: {chosen}")

    # 2. every test set, both worlds, legacy vs band W08
    head, detail = [], []
    for world, drift in (("exact", False), ("drifted", True)):
        for name, inject in sets.items():
            print(f"{world}: {name} ...")
            tapes = build_tapes(inject, drift=drift)
            s_leg, t_leg, _ = evaluate_set(tapes, legacy)
            s_band, t_band, hits = evaluate_set(tapes, band)
            for label, summ, chk in (("v1", s_band, "v1"), ("v2, legacy W08", s_leg, "v2"),
                                     ("v2, band W08", s_band, "v2"), ("v2 without W08", s_band, "v2 - W08")):
                head.append({"world": world, "test set": name, "checker": label,
                             "recall": summ.loc[chk, "recall"], "precision": summ.loc[chk, "precision"],
                             "recall range": summ.loc[chk, "recall_range"],
                             "precision range": summ.loc[chk, "precision_range"]})
            types = pd.DataFrame({"errors": t_band.errors, "v1": t_band.v1.map(pct),
                                  "v2, legacy W08": t_leg.v2.map(pct), "v2, band W08": t_band.v2.map(pct),
                                  "v2 without W08": t_band["v2 - W08"].map(pct),
                                  "rules that fired, band (share of errors)": hits})
            preds = PREDICTIONS.get(name)
            if preds:
                types["prediction (written before first run)"] = pd.Series(preds)
            types.index.name = "error type"
            types.to_csv(out / f"{world}_{slug(name)}_by_type.csv")
            detail += [f"### {name}, {world} world", "", md_table(types), ""]
    head = pd.DataFrame(head)
    head.drop(columns=["recall range", "precision range"]).to_csv(out / "headline.csv", index=False)

    # 3. false positives per rule on clean tapes, with the band W08
    live = OTHER_RULES + [band]
    fp_exact, fp_drift = clean_false_positives(exact_clean, live), clean_false_positives(drifted_clean, live)
    fp_exact.to_csv(out / "clean_false_positives_exact.csv")
    fp_drift.to_csv(out / "clean_false_positives_drifted.csv")

    # 4. the legacy W08 tolerance sweep, kept for the record
    legacy_sweep = pd.DataFrame([{"legacy W08 tolerance": f"{t:.0%}",
                                  "false positives, clean drifted": pct(w08_fp_rate(legacy_w08(t), drifted_clean))}
                                 for t in W08_GRID]).set_index("legacy W08 tolerance")

    def headline_md(world: str) -> str:
        h = head[head.world == world].copy()
        h["recall"] = [f"{pct(r)} ({pct(a)} to {pct(b)})" for r, (a, b) in zip(h.recall, h["recall range"])]
        h["precision"] = [f"{pct(p)} ({pct(a)} to {pct(b)})" for p, (a, b) in zip(h.precision, h["precision range"])]
        return md_table(h.drop(columns=["world", "recall range", "precision range"]).set_index("test set"))

    md = ["# Evaluation results", "",
          f"Produced by `python run_evaluation.py{' --dev' if args.dev else ''}`: {len(SEEDS)} synthetic tapes "
          f"of {N:,} loans per test set (seeds {SEEDS.start} to {SEEDS.stop - 1}). Recall and precision are "
          "pooled; ranges are the lowest and highest single tape. Exact duplicates are scored per group."
          + (" **Development run: held-out set 3 left out.**" if args.dev else ""), "",
          "## Headline: drifted world (realistic balances)", "",
          f"Balances built through product resets, overpayments and arrears. Assumed shares: {DRIFT}.", "",
          headline_md("drifted"), "",
          "## Headline: exact world (idealised balances)", "",
          "Every balance follows the amortisation formula on the loan's stated rate. This flatters the legacy W08.", "",
          headline_md("exact"), "",
          "## Choosing the band W08 overpayment allowance", "",
          f"Rule fixed before the sweep was first run: the smallest allowance whose W08 false positive rate on "
          f"clean drifted tapes is at most {FP_BUDGET:.0%}. Uses no error labels. "
          + (f"Chosen: **{chosen}% a year**." if chosen is not None else
             f"**No allowance in the grid meets the budget; results use {ALLOWANCE_GRID[-1]}%.**"), "",
          md_table(allow.map(pct)), "",
          "## False positives on clean tapes (band W08)", "",
          md_table(pd.concat({"exact": show_fp(fp_exact)["rate"], "drifted": show_fp(fp_drift)["rate"]}, axis=1)
                   .assign(rule=fp_exact.rule, severity=fp_exact.severity)), "",
          "## Legacy W08 on clean drifted tapes, by tolerance (for the record)", "",
          md_table(legacy_sweep), "",
          "## Recall by error type", ""] + detail
    (out / "results.md").write_text("\n".join(md))
    print(headline_md("drifted"))
    print(headline_md("exact"))
    print(md_table(allow.map(pct)))
    print(f"\nWritten to {out / 'results.md'}")


if __name__ == "__main__":
    main()
