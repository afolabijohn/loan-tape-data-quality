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
    assert (n["rail_defects_hit"], n["rail_defects"], n["rail_runs"]) == ("289", "299", "30")
    assert (n["rail_weak"], n["rail_worst"]) == ("3", "67%")
    assert "96%" in n["rail_bars"] and "60%" in n["rail_bars"]


def test_try_it_limits_agree_with_the_real_method():
    # The page's accept/flag limits must flag exactly the homes the Python code flags.
    data = build_site.chart_data()
    t = generate_clean_tape(5000, seed=build_site.CHART_SEED)
    lim = [data["limits"][f"{r}|{k}"] for r, k in zip(t.region, t.property_type)]
    page = np.array([v < lo or v > hi for v, (lo, _, hi) in zip(t.property_value, lim)])
    assert (page == (score(t, build_site.NEW).abs() > 3.5).to_numpy()).all()
    old = ((t.property_value > data["oldHigh"]) | (t.property_value < data["oldLow"])).to_numpy()
    assert (old == (score(t, build_site.OLD).abs() > 3.0).to_numpy()).all()
