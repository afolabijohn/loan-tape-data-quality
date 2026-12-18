"""Headless tests of the Streamlit app (streamlit.testing runs the script without a browser)."""
import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from loandq.mapping import suggest_mapping
from loandq.pipeline import check_tape
from loandq.synth import CLIENT_HEADERS, generate_clean_tape, inject_errors, to_client_format

APP = str(Path(__file__).resolve().parent.parent / "app.py")


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # saved mappings go to tmp_path/mappings
    return AppTest.from_file(APP, default_timeout=60)


def _click(at, label):
    next(b for b in at.button if b.label == label).click().run()
    assert not at.exception, at.exception


def _metric(at, label):
    return next(m.value for m in at.metric if m.label == label)


def test_demo_run_matches_the_shared_pipeline(app):
    at = app.run()
    _click(at, "Try the demo tape")
    assert at.sidebar.checkbox[0].value  # demo fills in ledger totals
    _click(at, "Run the checks")
    assert "NOT READY" in at.error[0].value

    # the same file and mapping through the pipeline directly gives the same answer
    clean = generate_clean_tape(n=5000, seed=42)
    raw = to_client_format(inject_errors(clean, seed=42)[0]).astype(str).replace({"nan": "", "None": ""})
    mapping = {s["source"]: s["target"] for s in suggest_mapping(list(raw.columns)) if s["status"] == "auto"}
    direct = check_tape(raw, mapping, client="demo", source_name="x")
    assert _metric(at, "Critical") == f"{direct.loans_with('critical'):,}"
    assert _metric(at, "Not run") == str(len(direct.not_run))


def test_demo_mode_never_reads_or_writes_saved_mappings(app, tmp_path):
    # Saving is off unless LOANDQ_SAVE_MAPPINGS=1, so a hosted copy never shows one
    # visitor's column names to another.
    (tmp_path / "mappings").mkdir()
    (tmp_path / "mappings" / "demo.json").write_text(json.dumps({v: k for k, v in CLIENT_HEADERS.items()}))
    at = app.run()
    assert at.warning[0].proto.title == "This is a public demo"
    _click(at, "Try the demo tape")
    assert not any("saved mapping" in s.value for s in at.success)  # the saved file was ignored
    assert not any(b.label.startswith("Save this mapping") for b in at.button)
    _click(at, "Run the checks")
    assert [f.name for f in (tmp_path / "mappings").iterdir()] == ["demo.json"]


def test_saved_mapping_maps_everything_and_runs_every_rule(app, tmp_path, monkeypatch):
    monkeypatch.setenv("LOANDQ_SAVE_MAPPINGS", "1")
    (tmp_path / "mappings").mkdir()
    (tmp_path / "mappings" / "demo.json").write_text(json.dumps({v: k for k, v in CLIENT_HEADERS.items()}))
    at = app.run()
    _click(at, "Try the demo tape")
    assert any("saved mapping" in s.value for s in at.success)
    _click(at, "Run the checks")
    assert _metric(at, "Not run") == "0"
    # the report the download button serves opens as the five-sheet workbook
    import io, pandas as pd
    report = at.session_state["report"]
    assert pd.ExcelFile(io.BytesIO(report)).sheet_names[0] == "Summary"


def test_unsafe_client_name_blocks_the_run(app):
    at = app.run()
    _click(at, "Try the demo tape")
    at.sidebar.text_input[0].set_value("../etc").run()
    assert next(b for b in at.button if b.label == "Run the checks").disabled


def test_missing_arrears_column_is_assumed_zero_not_skipped():
    tape = to_client_format(generate_clean_tape(n=300, seed=15)).drop(columns=["Arrears Months"])
    mapping = {s["source"]: s["target"] for s in suggest_mapping(list(tape.columns)) if s["target"]}
    mapping["Orig. Advance"] = "original_balance"
    res = check_tape(tape, mapping, client="acme", source_name="t.csv")
    assert "W08" not in res.not_run
    assert any("months_in_arrears" in n for n in res.notes)
