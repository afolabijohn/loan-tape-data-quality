"""Naive global z-score versus the robust segment method, on property value.

    python run_outlier_study.py          # writes results/outliers.md

Fixed design (do not change it to improve a result):
  tapes      seeds 1..10, 5,000 loans each (exact world: drift does not touch
             property values)
  errors     inject_property_value_errors: 7 types, only property_value changes,
             so a flag on any other row is a false positive
  methods    the ladder in loandq/outliers.py, global_z_raw (v1) to
             segment_robust_log (A01)
  A. false positives on clean tapes at each method's conventional threshold,
     and where they fall (region, value)
  B. recall and precision at conventional thresholds
  C. recall at a MATCHED false positive rate: each method's threshold is set on
     clean tapes so that it flags MATCHED_FP_RATE of clean loans. Compares the
     methods' ranking power, not their default threshold choices. No labels used.
  D. masking: recall and precision as errors become more common (scale x0.5, x1, x3)
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from loandq.outliers import METHODS, flagged, score
from loandq.synth import (PROPERTY_VALUE_PREDICTIONS, generate_clean_tape,
                          inject_property_value_errors)

SEEDS = range(1, 11)
N = 5000
MATCHED_FP_RATE = 0.002  # 0.2% of clean loans: about 10 to review on a 5,000 loan tape
SCALES = [0.5, 1.0, 3.0]


def pct(x: float) -> str:
    return f"{x:.1%}"


def md_table(df: pd.DataFrame) -> str:
    cols = [df.index.name or ""] + list(df.columns)
    lines = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    for idx, row in df.iterrows():
        lines.append("| " + " | ".join([str(idx)] + [str(v) for v in row]) + " |")
    return "\n".join(lines)


def false_positives(clean: list[pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows, by_region = [], {}
    for m in METHODS:
        hits = pd.concat([t[t.row_id.isin(flagged(t, m))] for t in clean])
        rows.append({"method": m, "threshold": METHODS[m][3], "false positives": len(hits),
                     "rate": len(hits) / (N * len(clean)),
                     "median value flagged": f"£{hits.property_value.median():,.0f}" if len(hits) else "-",
                     "share in London": pct((hits.region == "London").mean()) if len(hits) else "-",
                     "share above the tape median": pct((hits.property_value > 265_000).mean()) if len(hits) else "-"})
        by_region[m] = hits.region.value_counts()
    return pd.DataFrame(rows).set_index("method"), pd.DataFrame(by_region).fillna(0).astype(int)


def matched_thresholds(clean: list[pd.DataFrame]) -> dict[str, float]:
    """Threshold at which each method flags MATCHED_FP_RATE of pooled clean loans."""
    out = {}
    for m in METHODS:
        s = pd.concat([score(t, m).abs() for t in clean]).dropna()
        out[m] = float(np.quantile(s, 1 - MATCHED_FP_RATE))
    return out


def evaluate(tapes: list[tuple[pd.DataFrame, pd.DataFrame]], thresholds: dict[str, float | None]
             ) -> tuple[pd.DataFrame, pd.DataFrame]:
    summary, types = [], {}
    for m in METHODS:
        tp = n_bad = n_flag = 0
        caught = []
        for tape, truth in tapes:
            f = flagged(tape, m, thresholds.get(m))
            bad = set(truth.row_id)
            tp += len(f & bad); n_bad += len(bad); n_flag += len(f)
            caught.append(truth.assign(caught=truth.row_id.isin(f)))
        c = pd.concat(caught)
        types[m] = c.groupby("error_type").caught.mean()
        summary.append({"method": m, "recall": tp / n_bad, "precision": tp / n_flag if n_flag else float("nan"),
                        "false positives": n_flag - tp})
    return pd.DataFrame(summary).set_index("method"), pd.DataFrame(types)


def main() -> None:
    out = Path("results"); out.mkdir(exist_ok=True)
    clean = [generate_clean_tape(N, seed=s) for s in SEEDS]

    print("A. false positives on clean tapes ...")
    fp, fp_region = false_positives(clean)
    fp.to_csv(out / "outliers_clean_false_positives.csv")
    fp_region.to_csv(out / "outliers_clean_false_positives_by_region.csv")

    print("B/D. error tapes at several error rates ...")
    conventional = {m: None for m in METHODS}
    by_scale, types_at_1 = [], None
    for scale in SCALES:
        tapes = [inject_property_value_errors(generate_clean_tape(N, seed=s), seed=s, scale=scale) for s in SEEDS]
        summ, types = evaluate(tapes, conventional)
        for m in METHODS:
            by_scale.append({"method": m, "error rate": f"x{scale:g} ({sum(len(t[1]) for t in tapes) / (N * len(SEEDS)):.1%} of loans)",
                             "recall": pct(summ.loc[m, "recall"]), "precision": pct(summ.loc[m, "precision"])})
        if scale == 1.0:
            base_tapes, summ_1, types_at_1 = tapes, summ, types
    masking = pd.DataFrame(by_scale).pivot(index="method", columns="error rate", values=["recall", "precision"])
    masking.columns = [f"{a} {b}" for a, b in masking.columns]
    masking = masking.loc[list(METHODS)]
    masking.to_csv(out / "outliers_masking.csv")

    print("C. matched false positive rate ...")
    thr = matched_thresholds(clean)
    summ_m, types_m = evaluate(base_tapes, thr)

    summ_1.to_csv(out / "outliers_conventional.csv")
    types_at_1.to_csv(out / "outliers_conventional_by_type.csv")
    summ_m.assign(threshold=pd.Series(thr)).to_csv(out / "outliers_matched.csv")
    types_m.to_csv(out / "outliers_matched_by_type.csv")

    head = pd.DataFrame({
        "threshold": [METHODS[m][3] for m in METHODS],
        "clean false positive rate": fp.rate.map(lambda x: f"{x:.2%}"),
        "recall": summ_1.recall.map(pct), "precision": summ_1.precision.map(pct),
        f"recall at matched {MATCHED_FP_RATE:.1%} false positives": summ_m.recall.map(pct),
        "matched threshold": [f"{thr[m]:.2f}" for m in METHODS],
    }, index=pd.Index(list(METHODS), name="method"))

    t1 = types_at_1.map(pct)
    t1["prediction (written before first run)"] = pd.Series(PROPERTY_VALUE_PREDICTIONS)
    t1.index.name = "error type (conventional thresholds)"
    tm = types_m.map(pct)
    tm.index.name = f"error type (matched {MATCHED_FP_RATE:.1%} false positives)"
    fps = fp.drop(columns=["rate"]).assign(rate=fp.rate.map(lambda x: f"{x:.2%}"))

    md = ["# Property value outliers: naive global z-score versus robust segment method", "",
          f"Produced by `python run_outlier_study.py`: {len(SEEDS)} tapes of {N:,} loans (seeds "
          f"{SEEDS.start} to {SEEDS.stop - 1}), 7 property value error types, only property_value changed.", "",
          "## Headline (error rate x1, 2.8% of loans)", "", md_table(head), "",
          "## A. False positives on clean tapes, conventional thresholds", "", md_table(fps), "",
          "Clean false positives by region:", "", md_table(fp_region.rename_axis("region")), "",
          "## B. Recall by error type, conventional thresholds", "", md_table(t1), "",
          "## C. Recall by error type at a matched false positive rate", "",
          f"Each method's threshold is set on clean tapes so it flags {MATCHED_FP_RATE:.1%} of clean loans.", "",
          md_table(tm), "",
          "## D. Masking: as errors become more common", "", md_table(masking), ""]
    (out / "outliers.md").write_text("\n".join(md))
    print(md_table(head)); print(); print(md_table(t1.drop(columns=t1.columns[-1]))); print()
    print(md_table(tm)); print(); print(md_table(masking)); print(); print(md_table(fps))
    print(f"\nWritten to {out / 'outliers.md'}")


if __name__ == "__main__":
    main()
