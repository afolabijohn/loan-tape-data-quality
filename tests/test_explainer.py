"""The data saved for the portfolio's interactive chart must match the real method."""
import json

import numpy as np

import export_explainer as ex
from loandq.outliers import score
from loandq.synth import generate_clean_tape


def test_explainer_data_is_up_to_date():
    # Fails if the method or the synthetic data changed and export_explainer.py was not re-run.
    assert ex.OUT.read_text() == ex.text(), "run export_explainer.py"


def test_try_it_limits_agree_with_the_real_method():
    # The page's accept/flag limits must flag exactly the homes the Python code flags.
    data = json.loads(ex.OUT.read_text())
    t = generate_clean_tape(5000, seed=ex.CHART_SEED)
    lim = [data["limits"][f"{r}|{k}"] for r, k in zip(t.region, t.property_type)]
    page = np.array([v < lo or v > hi for v, (lo, _, hi) in zip(t.property_value, lim)])
    assert (page == (score(t, ex.NEW).abs() > 3.5).to_numpy()).all()
    old = ((t.property_value > data["oldHigh"]) | (t.property_value < data["oldLow"])).to_numpy()
    assert (old == (score(t, ex.OLD).abs() > 3.0).to_numpy()).all()
