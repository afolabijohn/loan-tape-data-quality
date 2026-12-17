import pandas as pd
import pytest

import run_check
from loandq.load import coerce_types
from loandq.mapping import suggest_mapping
from loandq.synth import generate_clean_tape, inject_errors, to_client_format


@pytest.fixture
def client_csv(tmp_path):
    clean = generate_clean_tape(n=800, seed=5)
    tape, truth = inject_errors(clean, seed=5)
    path = tmp_path / "tape.csv"
    to_client_format(tape).to_csv(path, index=False)
    return path, truth


def _args(path, tmp_path, *extra):
    return run_check.build_parser().parse_args(
        [str(path), "--client", "acme", "--mappings-dir", str(tmp_path / "maps"),
         "--out", str(tmp_path / "report.xlsx"), *extra])


def _answers(*replies):
    it = iter(replies)
    return lambda question: next(it, "")


def test_coerce_types_reads_client_formats_and_reports_junk():
    raw = pd.DataFrame({
        "row_id": [0, 1, 2],
        "loan_number": ["007", "LN2", ""],
        "current_balance": ["£1,250.50", "(300.00)", "twelve"],
        "origination_date": ["01/03/2019", "2019-03-01", "31/02/2019"],
    })
    typed, issues = coerce_types(raw)
    assert typed.loan_number.tolist()[:2] == ["007", "LN2"]  # leading zeros kept
    assert typed.loan_number.isna()[2]  # blank is blank, not an issue
    assert typed.current_balance.tolist()[:2] == [1250.5, -300.0]
    # UK day-first and ISO both mean 1 March 2019
    assert (typed.origination_date[:2] == pd.Timestamp("2019-03-01")).all()
    assert set(zip(issues.row_id, issues.column)) == {(2, "current_balance"), (2, "origination_date")}


def test_uncertain_match_is_never_applied_without_a_person():
    sugg = suggest_mapping(["Orig. Advance"])
    assert sugg[0]["status"] == "review"
    mapping, log = run_check.confirm_mapping(sugg, interactive=False)
    assert mapping == {} and "not applied" in log[0]["decision"]


def test_reviewer_can_accept_correct_or_reject():
    sugg = suggest_mapping(["Orig. Advance", "Curr. O/S", "Broker Name"])
    review = [s for s in sugg if s["status"] == "review"]
    mapping, _ = run_check.confirm_mapping(review[:1], True, _answers("original_balance"))
    assert mapping == {"Orig. Advance": "original_balance"}
    mapping, log = run_check.confirm_mapping(review[:1], True, _answers("n"))
    assert mapping == {} and log[0]["decision"] == "rejected"


def test_no_input_run_reports_skipped_rules_as_not_run(client_csv, tmp_path):
    path, _ = client_csv
    res = run_check.run(_args(path, tmp_path, "--no-input"))
    assert "W05" in res["not_run"]  # needs original_balance, which needed a reviewer
    status = res["scorecard"].set_index("rule_id").status
    assert status["W05"].startswith("Not run")
    assert not (tmp_path / "maps" / "acme.json").exists()  # nothing confirmed, nothing saved
    assert pd.ExcelFile(res["report"]).sheet_names == ["Summary", "Scorecard", "Flagged rows", "Reconciliation", "Mapping"]


def test_confirmed_mapping_is_saved_and_reused(client_csv, tmp_path):
    path, truth = client_csv
    first = run_check.run(_args(path, tmp_path), prompt=_answers("y", "", "y"))
    assert first["not_run"] == {}
    assert (tmp_path / "maps" / "acme.json").exists()
    # one C04 flag per injected duplicate (which twin is flagged depends on file order)
    assert (first["flags"].rule_id == "C04").sum() == (truth.error_type == "duplicate_row").sum()

    second = run_check.run(_args(path, tmp_path, "--no-input"))
    assert second["not_run"] == {} and second["mapping"] == first["mapping"]


def test_unreadable_values_become_flags_quoting_the_value(tmp_path):
    df = to_client_format(generate_clean_tape(n=50, seed=6))
    df["Int Rate"] = df["Int Rate"].astype(object)
    df.loc[3, "Int Rate"] = "TBC"
    path = tmp_path / "t.csv"
    df.to_csv(path, index=False)
    res = run_check.run(_args(path, tmp_path), prompt=_answers("y", "", "n"))
    p01 = res["flags"].query("rule_id == 'P01'")
    assert p01.row_id.tolist() == [3]
    assert "'TBC' in interest_rate_pct" in p01.explain.iloc[0]


def test_client_name_cannot_escape_the_mappings_folder(client_csv, tmp_path):
    path, _ = client_csv
    args = _args(path, tmp_path, "--no-input")
    args.client = "../../etc/acme"
    with pytest.raises(SystemExit):
        run_check.run(args)
