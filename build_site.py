"""Build the portfolio site (docs/) from the templates and the evaluation results.

    python build_site.py

No number is typed by hand into a page. Templates contain {{placeholders}};
this script fills them from results/ (written by run_evaluation.py and
run_outlier_study.py) and from one synthetic tape for the interactive chart.
An unknown or unfilled placeholder stops the build.

The output folder is called docs/ because GitHub Pages can serve it directly.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from loandq.outliers import METHODS, SEGMENT, flagged
from loandq.synth import generate_clean_tape

ROOT = Path(__file__).parent
RESULTS, TEMPLATES, OUT = ROOT / "results", ROOT / "site_templates", ROOT / "docs"
# Copied from the rail-defect-localisation repository's results/ folder, written there by
# benchmark.py (synthetic network), junction_study.py (real track) and export_explainer.py.
# Copy them again whenever those change.
SITE_DATA = ROOT / "site_data"
RAIL = SITE_DATA / "rail_benchmark_runs.csv"
RAIL_JUNCTIONS = SITE_DATA / "rail_junction_runs.csv"
RAIL_PREDICTIONS = SITE_DATA / "rail_junction_predictions.csv"
RAIL_EXPLAINER = SITE_DATA / "rail_explainer.json"
NEAR, HMM = "Nearest track", "HMM (Viterbi)"
RAIL_MAIN_NOISE = 8.0
PAGES = ["index.html", "loan-checker.html", "rail.html", "style.css"]
OLD, NEW = "global_z_raw", "segment_robust_log"  # v1 (dissertation) and rule A01
CHART_SEED = 1  # the one tape drawn in the chart; headline numbers pool all ten

PLAIN_NAMES = {  # error type -> (what a reader would call it, example)
    "value_in_thousands": ("Typed in thousands", "£250,000 entered as 250"),
    "value_missing_zero": ("A missing zero", "£250,000 entered as £25,000"),
    "value_extra_zero": ("An extra zero", "£250,000 entered as £2,500,000"),
    "value_placeholder": ("A dummy value", "a filler such as £9,999,999"),
    "value_digits_transposed": ("Two digits swapped", "£190,000 entered as £910,000"),
    "value_from_another_loan": ("Copied from another loan", "a real price on the wrong home"),
    "value_stale_original": ("An out-of-date value", "a price from years ago"),
}


def whole_pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def numbers() -> dict[str, str]:
    """Every figure quoted in the text, read from results/."""
    fp = pd.read_csv(RESULTS / "outliers_clean_false_positives.csv", index_col="method")
    recall = pd.read_csv(RESULTS / "outliers_conventional.csv", index_col="method")
    masking = pd.read_csv(RESULTS / "outliers_masking.csv", index_col="method")
    sweep = pd.read_csv(RESULTS / "band_w08_allowance_sweep.csv", index_col=0)
    head = pd.read_csv(RESULTS / "headline.csv")
    # The fairest test: error types frozen before the balance rule was redesigned,
    # on realistic ("drifted") balances. Held-out 1 is quoted too, as the weakest result.
    hard = head[(head.world == "drifted") & head["test set"].str.startswith("Held-out 3")].set_index("checker")
    weak = head[(head.world == "drifted") & head["test set"].str.startswith("Held-out 1")].set_index("checker")
    # The old balance rule's false alarm rate is only recorded in results.md.
    section = (RESULTS / "results.md").read_text().split("## Legacy W08 on clean drifted tapes")[1]
    legacy = float(re.search(r"\| 2% \| ([\d.]+)% \|", section).group(1))
    v1, v2 = hard.loc["v1"], hard.loc["v2, band W08"]
    return {
        "old_fp": f"{fp.loc[OLD, 'false positives']:,}",
        "new_fp": f"{fp.loc[NEW, 'false positives']:,}",
        "old_london": whole_pct(float(fp.loc[OLD, "share in London"].rstrip("%")) / 100),
        "old_recall": whole_pct(recall.loc[OLD, "recall"]),
        "new_recall": whole_pct(recall.loc[NEW, "recall"]),
        "old_fp_dirty": str(recall.loc[OLD, "false positives"]),
        "new_fp_dirty": str(recall.loc[NEW, "false positives"]),
        "old_recall_few": whole_pct(float(masking.loc[OLD].iloc[0].rstrip("%")) / 100),
        "old_recall_many": whole_pct(float(masking.loc[OLD].iloc[2].rstrip("%")) / 100),
        "new_recall_few": whole_pct(float(masking.loc[NEW].iloc[0].rstrip("%")) / 100),
        "new_recall_many": whole_pct(float(masking.loc[NEW].iloc[2].rstrip("%")) / 100),
        "hard_v1_recall": whole_pct(v1.recall), "hard_v2_recall": whole_pct(v2.recall),
        "weak_v2_recall": whole_pct(weak.loc["v2, band W08", "recall"]),
        "hard_v1_precision": whole_pct(v1.precision), "hard_v2_precision": whole_pct(v2.precision),
        "balance_old_fp": f"{legacy}%",
        "balance_new_fp": whole_pct(sweep.loc[7.5].iloc[0]),
    }


def error_bars() -> str:
    """One row per kind of mistake: share caught by the old and new method."""
    r = pd.read_csv(RESULTS / "outliers_conventional_by_type.csv", index_col="error_type")
    if set(r.index) != set(PLAIN_NAMES):
        raise ValueError("PLAIN_NAMES does not match the error types in results/")
    rows = []
    for key, (name, example) in PLAIN_NAMES.items():
        bars = "".join(
            f'<div class="bar {cls}"><span class="who">{label}</span><span class="track">'
            f'<i style="width:{r.loc[key, m] * 100:.1f}%"></i></span><b>{whole_pct(r.loc[key, m])}</b></div>'
            for m, cls, label in [(OLD, "old", "Old"), (NEW, "new", "New")])
        rows.append(f'<div class="kind"><div><strong>{name}</strong><small>{example}</small></div><div>{bars}</div></div>')
    return "\n".join(rows)


def region_bars() -> str:
    """Old method's false alarms on clean tapes, by region (home page chart)."""
    s = pd.read_csv(RESULTS / "outliers_clean_false_positives_by_region.csv", index_col=0)[OLD]
    s = s.sort_values(ascending=False)
    shown = s[s > 0]
    rows = [(k, int(v)) for k, v in shown.items()] + [(f"The other {len(s) - len(shown)} regions", 0)]
    return "\n".join(f'<div class="bar {"new" if k == "London" else "old"}"><span class="who">{k}</span>'
                     f'<span class="track"><i style="width:{v / s.max() * 100:.1f}%"></i></span><b>{v}</b></div>'
                     for k, v in rows)


def pair_bars(rows: list[tuple[str, float, float]]) -> str:
    """One row per item: a grey bar for nearest-track snapping, a coloured one for the layout model."""
    out = []
    for name, near, hmm in rows:
        bars = "".join(f'<div class="bar {cls}"><span class="who">{label}</span><span class="track">'
                       f'<i style="width:{v * 100:.1f}%"></i></span><b>{whole_pct(v)}</b></div>'
                       for v, cls, label in [(near, "old", "Nearest"), (hmm, "new", "Layout")])
        out.append(f'<div class="kind"><div><strong>{name}</strong></div><div>{bars}</div></div>')
    return "\n".join(out)


def rail_numbers() -> dict[str, str]:
    """Rail figures for the homepage and the rail page, from the real track study
    (and the synthetic benchmark for comparison)."""
    j = pd.read_csv(RAIL_JUNCTIONS)
    main = j[j.noise_m == RAIL_MAIN_NOISE]
    rate = main.groupby("method").correct_track_rate.mean()
    by_layout = main.pivot_table(index="junction", columns="method", values="correct_track_rate", aggfunc="mean")
    by_layout = by_layout.sort_values(HMM, ascending=False)
    if not (by_layout[HMM] > by_layout[NEAR]).all():
        raise ValueError("The rail page says the layout model was ahead at every station; that is no longer true")
    by_noise = j.pivot_table(index="noise_m", columns="method", values="correct_track_rate", aggfunc="mean")
    if not (by_noise[HMM].is_monotonic_decreasing and by_noise[NEAR].is_monotonic_decreasing):
        raise ValueError("The rail page says both methods get worse with noisier GPS; that is no longer true")
    syn = pd.read_csv(RAIL).groupby("method").correct_track_rate.mean()
    defects = main.groupby("method")[["defect_hits", "defect_total"]].sum()
    hmm_runs = main[main.method == HMM]
    hard = hmm_runs.loc[hmm_runs.correct_track_rate.idxmin()]
    homepage_bars = "\n".join(
        f'<div class="bar {cls}"><span class="who">{label}</span><span class="track">'
        f'<i style="width:{rate[m] * 100:.1f}%"></i></span><b>{whole_pct(rate[m])}</b></div>'
        for m, cls, label in [(NEAR, "old", "Nearest track"), (HMM, "new", "Track layout model")])
    n_layouts, per_layout = j.junction.nunique(), j.seed.nunique()
    return {
        "rail_near": whole_pct(rate[NEAR]), "rail_hmm": whole_pct(rate[HMM]),
        "rail_bars": homepage_bars, "rail_layouts": str(n_layouts), "rail_runs": str(per_layout),
        "rail_total_runs": str(len(hmm_runs)), "main_noise": f"{RAIL_MAIN_NOISE:g}",
        "rail_worst": whole_pct(hard.correct_track_rate), "rail_worst_layout": hard.junction,
        "layout_bars": pair_bars([(k, r[NEAR], r[HMM]) for k, r in by_layout.iterrows()]
                                 + [("Test network (made up)", syn[NEAR], syn[HMM])]),
        "noise_bars": pair_bars([(f"GPS {k:g} m off", r[NEAR], r[HMM]) for k, r in by_noise.iterrows()]),
        "defects_hmm": whole_pct(defects.loc[HMM, "defect_hits"] / defects.loc[HMM, "defect_total"]),
        "defects_near": whole_pct(defects.loc[NEAR, "defect_hits"] / defects.loc[NEAR, "defect_total"]),
        "defects_total": f"{defects.loc[HMM, 'defect_total']:,}",
    }


RAIL_PLAIN = {  # the prediction keys in rail_junction_predictions.csv, in plain English
    "hmm_beats_nearest": "The layout model would beat nearest-track snapping at every station.",
    "smaller_gain": "Its lead would be smaller than on my made-up test network.",
    "noise": "As GPS got worse, nearest-track snapping would fall off faster.",
    "defects": "It would put at least 90% of defects on the right track.",
}


def rail_predictions() -> str:
    p = pd.read_csv(RAIL_PREDICTIONS)
    if set(p.key) != set(RAIL_PLAIN):
        raise ValueError("RAIL_PLAIN does not match the predictions in site_data/")
    return "\n".join(f'    <li><strong>{RAIL_PLAIN[r.key]}</strong> {"Held" if r.held else "Did not hold"}: '
                      f'{html.escape(r.evidence.replace("HMM", "layout model").replace(" layouts", " stations"))}.</li>' for r in p.itertuples())


def rail_page() -> dict[str, str]:
    n = rail_numbers()
    data = json.loads(RAIL_EXPLAINER.read_text())
    j = pd.read_csv(RAIL_JUNCTIONS)
    data["total"] = int(len(j[(j.noise_m == RAIL_MAIN_NOISE) & (j.method == HMM)]))
    data["perLayout"] = int(j.seed.nunique())
    shown = next(r["layout"] for r in data["runs"] if r["kind"] == "typical")
    return n | {
        "shown_layout": shown,
        "lead": f"Follow the shape of the railway. On real track around {n['rail_layouts']} UK stations, a model that "
                f"knows the layout put {n['rail_hmm']} of GPS positions on the right track. Snapping each one to the "
                f"nearest track managed {n['rail_near']}.",
        "layouts_title": "The layout model was ahead at every station",
        "noise_title": "Both get worse as GPS gets worse",
        "runs": n["rail_runs"],
        "predictions": rail_predictions(),
        "hard_sentence": f"In the hardest of the {n['rail_total_runs']} runs, at {n['rail_worst_layout']}, it put only "
                         f"{n['rail_worst']} of positions on the right track.",
        # "</" inside a script tag would end it early; JSON allows the escaped form.
        "explainer_json": json.dumps(data, separators=(",", ":")).replace("</", "<\\/"),
    }


def chart_data() -> dict:
    """One clean tape plus the cut-offs both methods derive from it."""
    t = generate_clean_tape(5000, seed=CHART_SEED)
    v = t.property_value
    order = t.groupby("region").property_value.median().sort_values(ascending=False).index.tolist()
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
        "types": sorted(t.property_type.unique()),
        # each home: region number, price in £000, flag (1 = old method, 2 = new, 3 = both), type number
        "homes": [[order.index(r), round(p / 1000), int(a) + 2 * int(b), sorted(t.property_type.unique()).index(q)]
                  for r, p, a, b, q in zip(t.region, v, old, new, t.property_type)],
        "oldLow": round(float(v.mean() - cut)), "oldHigh": round(float(v.mean() + cut)),
        "limits": limits,  # [lowest accepted, typical, highest accepted]
    }


def render() -> dict[str, str]:
    data = chart_data()
    if data["oldLow"] >= 0:
        raise ValueError("The page says the old method's lower limit is below £0; that is no longer true")
    values = numbers() | rail_page() | {
        "error_bars": error_bars(), "region_bars": region_bars(),
        "chart_json": json.dumps(data, separators=(",", ":")),
        # Changes whenever the stylesheet does, so browsers don't keep an old copy.
        "css_version": hashlib.sha256((TEMPLATES / "style.css").read_bytes()).hexdigest()[:8],
        "old_high": f"£{round(data['oldHigh'], -4):,}",
    }

    def fill(match: re.Match) -> str:
        return values[match.group(1)]  # KeyError = a placeholder nobody defined

    return {p: re.sub(r"\{\{(\w+)\}\}", fill, (TEMPLATES / p).read_text()) for p in PAGES}


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, text in render().items():
        (OUT / name).write_text(text)
        print(f"Wrote docs/{name} ({len(text) / 1024:.0f} KB)")
