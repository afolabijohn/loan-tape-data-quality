"""Every results figure in the README must match the saved results."""
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).parent.parent
README = (ROOT / "README.md").read_text()
RESULTS = ROOT / "results"


def row(start: str) -> list[str]:
    """Cells after the first, from the one README table row starting with `start`."""
    lines = [x for x in README.splitlines() if x.startswith(f"| {start}")]
    assert len(lines) == 1, f"expected one row starting {start!r}, found {len(lines)}"
    return [c.strip() for c in lines[0].strip("|").split("|")][1:]


def pct(x: float) -> str:
    return f"{x:.1%}"


def test_main_and_balance_check_tables():
    h = pd.read_csv(RESULTS / "headline.csv")
    h = h[h.world == "drifted"]
    def cells(test, checker):
        r = h[h["test set"].str.startswith(test) & (h.checker == checker)].iloc[0]
        return [pct(r.recall), pct(r.precision)]
    for test in ["Seeded", "Held-out 1", "Held-out 2", "Held-out 3"]:
        assert row(test + ":") == cells(test, "v1") + cells(test, "v2, band W08")
    assert row("First balance check") == cells("Held-out 3", "v2, legacy W08")
    assert row("New balance check") == cells("Held-out 3", "v2, band W08")
    assert row("No balance check") == cells("Held-out 3", "v2 without W08")


def test_property_value_figures():
    fp = pd.read_csv(RESULTS / "outliers_clean_false_positives.csv", index_col=0)
    r = pd.read_csv(RESULTS / "outliers_conventional.csv", index_col=0)
    for label, m in [("v1: distance", "global_z_raw"), ("v2: distance", "segment_robust_log")]:
        assert row(label) == [str(fp.loc[m, "false positives"]), pct(r.loc[m, "recall"])]
    assert f"{fp.loc['global_z_raw', 'share in London']} of the false alarms were in London" in README
    assert (f"raised {r.loc['global_z_raw', 'false positives']} false alarm, against "
            f"{r.loc['segment_robust_log', 'false positives']} for v2") in README
    by_type = pd.read_csv(RESULTS / "outliers_conventional_by_type.csv", index_col=0)
    assert by_type.loc["value_missing_zero", "global_z_raw"] == 0


def test_missed_mistakes_table():
    t = pd.concat([pd.read_csv(RESULTS / f"drifted_heldout_{i}_by_type.csv", index_col=0) for i in (1, 2, 3)])
    for label, key in [("Arrears longer", "arrears_longer_than_loan"), ("Interest rates swapped", "rates_swapped_between_loans"),
                       ("The same loan number", "near_duplicate_loan_number"), ("A tracker margin", "rate_is_tracker_margin"),
                       ("Wrong property type", "property_type_mislabelled"), ("Balance paid down", "balance_straight_line")]:
        assert row(label) == [t.loc[key, "v2, band W08"]]


def test_balance_false_alarms_and_rule_count():
    sweep = pd.read_csv(RESULTS / "band_w08_allowance_sweep.csv", index_col=0)
    assert f"wrongly flags **{pct(sweep.loc[7.5].iloc[0])}** of clean loans" in README
    assert "| 2% | 60.5% |" in (RESULTS / "results.md").read_text() and "wrongly flagged **60.5%**" in README
    rules = yaml.safe_load((ROOT / "rules/loan_tape_rules.yaml").read_text())
    assert f"against {len(rules['rules'])} rules" in README
