import pandas as pd

from loandq.engine import load_rules, reconcile, run_rules
from loandq.evaluate import compare
from loandq.mapping import suggest_mapping
from loandq.synth import generate_clean_tape, inject_errors, inject_held_out_errors, ledger_totals

RULES = load_rules("rules/loan_tape_rules.yaml")


def test_clean_tape_raises_no_critical_flags():
    flags = run_rules(generate_clean_tape(n=2000, seed=1), RULES)
    assert (flags.severity == "critical").sum() == 0


def test_every_seeded_error_type_is_caught():
    clean = generate_clean_tape(n=3000, seed=2)
    tape, truth = inject_errors(clean, seed=2)
    _, by_type = compare(tape, truth, run_rules(tape, RULES))
    assert (by_type["v2"] == 1.0).all(), by_type


def test_v2_beats_v1_on_held_out_errors():
    clean = generate_clean_tape(n=3000, seed=3)
    tape, truth = inject_held_out_errors(clean, seed=3)
    summary, _ = compare(tape, truth, run_rules(tape, RULES))
    assert summary.loc["precision", "v2 (rules catalogue)"] > summary.loc["precision", "v1 (dissertation approach)"]


def test_reconciliation_spots_duplicates():
    clean = generate_clean_tape(n=1000, seed=4)
    tape, _ = inject_errors(clean, seed=4)
    rec = reconcile(tape, ledger_totals(clean)).set_index("check")
    assert rec.loc["Loan count", "difference"] > 0


def test_mapping_never_auto_applies_low_confidence():
    for s in suggest_mapping(["LOAN_NO", "Orig. Advance", "Broker Name"]):
        if s["score"] < 90:
            assert s["status"] in ("review", "unmapped")


def test_duplicates_score_per_group_whichever_twin_is_flagged():
    from loandq.evaluate import duplicate_units, score
    tape, truth = inject_errors(generate_clean_tape(n=1000, seed=8), seed=8)
    dups = truth[truth.error_type == "duplicate_row"]
    units = duplicate_units(tape)
    twins = {u: rid for rid, u in units.items() if rid not in set(dups.row_id)}  # the "originals"
    flag_originals = set(twins.values())
    assert score(flag_originals, dups, units)["recall"] == 1.0


def test_fresh_held_out_errors_change_one_field_per_row():
    from loandq.synth import FRESH_PREDICTIONS, FRESH_SPECS, inject_fresh_held_out_errors
    clean = generate_clean_tape(n=1500, seed=9).set_index("row_id")
    tape, truth = inject_fresh_held_out_errors(clean.reset_index(), seed=9)
    tape = tape.set_index("row_id").loc[clean.index]
    changed = pd.DataFrame({c: ~((tape[c] == clean[c]) | (tape[c].isna() & clean[c].isna())) for c in clean.columns})
    assert set(changed.index[changed.any(axis=1)]) == set(truth.row_id)
    assert (changed.sum(axis=1) <= 1).all()
    assert set(truth.error_type) == {s.name for s in FRESH_SPECS} == set(FRESH_PREDICTIONS)


def test_drift_changes_only_rate_and_balance_and_is_repeatable():
    exact = generate_clean_tape(n=800, seed=10)
    drifted = generate_clean_tape(n=800, seed=10, drift=True)
    assert generate_clean_tape(n=800, seed=10, drift=True).equals(drifted)
    changed = [c for c in exact.columns if not exact[c].equals(drifted[c])]
    assert changed == ["current_balance", "interest_rate_pct"]
    assert (drifted.current_balance >= 0).all()
    assert (drifted.current_balance <= drifted.original_balance * 1.001).all()
    # drift must not trip the rules that do not depend on rate history
    flags = run_rules(drifted, RULES)
    assert (flags.severity == "critical").sum() == 0


def test_band_w08_is_quiet_on_realistic_balances_but_catches_gross_errors():
    w08 = [r for r in RULES if r.id == "W08"]
    drifted = generate_clean_tape(n=3000, seed=12, drift=True)
    assert run_rules(drifted, w08).row_id.nunique() / len(drifted) <= 0.03
    broken = drifted.copy()
    rows = broken.index[:30]
    broken.loc[rows, "current_balance"] = broken.loc[rows, "current_balance"] / 1000  # reported in £000s
    caught = set(run_rules(broken, w08).row_id)
    assert set(broken.loc[rows, "row_id"]) <= caught


def test_legacy_w08_still_loads_for_comparison():
    legacy = load_rules("rules/legacy_w08.yaml")
    assert [r.id for r in legacy] == ["W08"]


def test_outlier_study_method_is_the_live_a01_rule():
    from loandq.outliers import flagged
    from loandq.synth import inject_property_value_errors
    a01 = [r for r in RULES if r.id == "A01"]
    tape, _ = inject_property_value_errors(generate_clean_tape(n=3000, seed=13), seed=13)
    assert set(run_rules(tape, a01).row_id) == flagged(tape, "segment_robust_log")


def test_raw_z_cannot_see_low_values_but_log_robust_can():
    from loandq.outliers import flagged
    tape = generate_clean_tape(n=3000, seed=14)
    rows = tape.index[:20]
    tape.loc[rows, "property_value"] = tape.loc[rows, "property_value"] / 10
    bad = set(tape.loc[rows, "row_id"])
    assert not flagged(tape, "global_z_raw") & bad
    assert bad <= flagged(tape, "segment_robust_log")
