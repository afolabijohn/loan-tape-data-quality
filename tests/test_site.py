"""The portfolio pages must match the results they quote."""
import numpy as np

import build_site
from loandq.outliers import score
from loandq.synth import generate_clean_tape


def test_docs_are_up_to_date():
    # Fails if results/ or a template changed and build_site.py was not re-run.
    for name, text in build_site.render().items():
        assert (build_site.OUT / name).read_text() == text, f"run build_site.py: docs/{name} is stale"


def test_headline_numbers():
    n = build_site.numbers()
    assert (n["old_recall"], n["new_recall"]) == ("19%", "64%")
    assert (n["old_fp"], n["new_fp"], n["old_london"]) == ("803", "77", "82%")
    assert (n["balance_old_fp"], n["balance_new_fp"]) == ("60.5%", "2%")


def test_rail_numbers():
    n = build_site.rail_numbers()
    assert (n["rail_near"], n["rail_hmm"], n["rail_total_runs"], n["rail_layouts"]) == ("45%", "79%", "120", "4")
    assert (n["rail_worst"], n["rail_worst_layout"]) == ("5%", "Derby")
    assert (n["defects_hmm"], n["defects_near"], n["defects_total"]) == ("81%", "47%", "1,198")
    assert "96%" in n["layout_bars"] and "60%" in n["layout_bars"]  # synthetic network, for comparison


def test_rail_animation_scores_match_the_study():
    import json
    import pandas as pd
    runs = pd.read_csv(build_site.RAIL_JUNCTIONS)
    for r in json.loads(build_site.RAIL_EXPLAINER.read_text())["runs"]:
        row = runs[(runs.junction == r["layout"]) & (runs.seed == r["seed"]) & (runs.noise_m == r["noise"])]
        for key, method in [("hmm", build_site.HMM), ("near", build_site.NEAR)]:
            study = row[row.method == method].correct_track_rate.iloc[0]
            assert abs(study - r["rate"][key]) < 1e-3
            marks = [m[2] for m in r[key] if m]
            assert abs(sum(marks) / len(marks) - study) < 1e-3  # the page's running score ends here


def test_try_it_limits_agree_with_the_real_method():
    # The page's accept/flag limits must flag exactly the homes the Python code flags.
    data = build_site.chart_data()
    t = generate_clean_tape(5000, seed=build_site.CHART_SEED)
    lim = [data["limits"][f"{r}|{k}"] for r, k in zip(t.region, t.property_type)]
    page = np.array([v < lo or v > hi for v, (lo, _, hi) in zip(t.property_value, lim)])
    assert (page == (score(t, build_site.NEW).abs() > 3.5).to_numpy()).all()
    old = ((t.property_value > data["oldHigh"]) | (t.property_value < data["oldLow"])).to_numpy()
    assert (old == (score(t, build_site.OLD).abs() > 3.0).to_numpy()).all()
