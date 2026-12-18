"""Write the data behind the interactive chart on the portfolio page.

    python export_explainer.py

The portfolio site (github.com/afolabijohn/afolabijohn.github.io) is built in its own
repository and cannot run this project's code, so this script saves what the chart
needs to results/explainer.json: one clean synthetic tape, which homes each method
flags, and the accept/flag limits the page uses for "Try to fool it".
Copy results/ to the portfolio's site_data/loan/ after re-running it.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from loandq.outliers import METHODS, SEGMENT, flagged
from loandq.synth import generate_clean_tape

OUT = Path(__file__).parent / "results" / "explainer.json"
OLD, NEW = "global_z_raw", "segment_robust_log"  # v1 (dissertation) and rule A01
CHART_SEED = 1  # the one tape drawn in the chart; headline numbers pool all ten


def chart_data() -> dict:
    """One clean tape plus the cut-offs both methods derive from it."""
    t = generate_clean_tape(5000, seed=CHART_SEED)
    v = t.property_value
    order = t.groupby("region").property_value.median().sort_values(ascending=False).index.tolist()
    types = sorted(t.property_type.unique())
    old, new = t.row_id.isin(flagged(t, OLD)), t.row_id.isin(flagged(t, NEW))
    cut = METHODS[OLD][3] * v.std()
    k = METHODS[NEW][3]
    limits = {}
    for (region, kind), g in t.groupby(SEGMENT):
        logs = np.log(g.property_value)
        mid = logs.median()
        spread = (logs - mid).abs().median() / 0.6745
        limits[f"{region}|{kind}"] = [round(float(np.exp(mid + s * k * spread))) for s in (-1, 0, 1)]
    return {
        "regions": order,
        "types": types,
        # each home: region number, price in £000, flag (1 = old method, 2 = new, 3 = both), type number
        "homes": [[order.index(r), round(p / 1000), int(a) + 2 * int(b), types.index(q)]
                  for r, p, a, b, q in zip(t.region, v, old, new, t.property_type)],
        "oldLow": round(float(v.mean() - cut)), "oldHigh": round(float(v.mean() + cut)),
        "limits": limits,  # [lowest accepted, typical, highest accepted]
    }


def text() -> str:
    return json.dumps(chart_data(), separators=(",", ":")) + "\n"


if __name__ == "__main__":
    OUT.write_text(text())
    print("Wrote results/explainer.json")
