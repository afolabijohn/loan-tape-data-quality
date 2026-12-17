"""Check a loan tape and write an Excel data quality report.

    python run_check.py tape.csv --client acme
    python run_check.py tape.xlsx --client acme --snapshot-date 2026-10-31 \
        --ledger-count 5000 --ledger-balance 612345678.90

Steps:
  1. read the file (CSV or Excel) as text
  2. map the client's column names to ours, using the client's saved mapping
     first; confident matches are applied, uncertain ones are put to the user,
     and nothing uncertain is ever applied without a person saying yes
  3. convert types, recording any value that cannot be read
  4. run every rule whose columns are present; rules that cannot run are
     reported as "not run", never as passed
  5. write the report: Summary, Scorecard, Flagged rows, Reconciliation, Mapping
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Callable

from loandq.load import read_tape
from loandq.mapping import CANONICAL, load_saved, save_confirmed, suggest_mapping
from loandq.pipeline import DEFAULT_RULES, check_tape, valid_client


# ---------------------------------------------------------------- mapping ---

def confirm_mapping(suggestions: list[dict], interactive: bool,
                    prompt: Callable[[str], str] = input) -> tuple[dict, list[dict]]:
    """Turn suggestions into a final {source column: field} mapping.

    Returns the mapping and a log (one entry per source column) for the
    Mapping sheet. 'saved' and 'auto' suggestions are applied. 'review'
    suggestions are asked about when interactive, and left out otherwise.
    """
    mapping, log = {}, []
    used = {s["target"] for s in suggestions if s["status"] in ("saved", "auto")}

    for s in suggestions:
        src, target, status = s["source"], s["target"], s["status"]
        decision = status
        if status in ("saved", "auto"):
            mapping[src] = target
        elif status == "review" and interactive:
            answer = prompt(f"  '{src}' looks like '{target}' (score {s['score']:.0f}). "
                            f"Accept? [Y/n/or type a field name]: ").strip()
            if answer.lower() in ("", "y", "yes"):
                mapping[src], decision = target, "confirmed"
                used.add(target)
            elif answer in CANONICAL and answer not in used:
                mapping[src], decision = answer, "corrected"
                used.add(answer)
            else:
                decision = "rejected"
        elif status == "review":
            decision = "review (not applied, no one to confirm)"
        log.append({"source_column": src, "mapped_to": mapping.get(src), "score": s["score"],
                    "suggested": s["target"], "decision": decision})

    # Required fields still missing: offer the unmapped columns by number
    if interactive:
        missing = [c for c in CANONICAL if c not in mapping.values()]
        for field in missing:
            free = [e["source_column"] for e in log if e["mapped_to"] is None]
            if not free:
                break
            options = "  ".join(f"{i}) {c}" for i, c in enumerate(free, 1))
            answer = prompt(f"  No column mapped to '{field}'. {options}\n"
                            f"  Enter a number, or press Enter to leave it missing: ").strip()
            if answer.isdigit() and 1 <= int(answer) <= len(free):
                src = free[int(answer) - 1]
                mapping[src] = field
                for e in log:
                    if e["source_column"] == src:
                        e["mapped_to"], e["decision"] = field, "chosen by user"
    return mapping, log


# --------------------------------------------------------------------- run ---

def run(args: argparse.Namespace, prompt: Callable[[str], str] = input) -> dict:
    if not valid_client(args.client):
        raise SystemExit("--client may contain only letters, digits, '-' and '_' (it becomes a file name)")

    raw = read_tape(args.input, sheet=args.sheet).drop(columns="row_id", errors="ignore")
    print(f"Read {len(raw):,} rows and {raw.shape[1]} columns from {args.input}")

    # Only prompt when a person can answer: not with --no-input, and not when
    # stdin is a pipe or a scheduler (unless a test supplies its own prompt).
    interactive = not args.no_input and (prompt is not input or sys.stdin.isatty())
    saved = load_saved(args.client, args.mappings_dir)
    suggestions = suggest_mapping(list(raw.columns), saved=saved)
    n_review = sum(s["status"] == "review" for s in suggestions)
    if n_review and interactive:
        print(f"{n_review} column(s) need a decision:")
    mapping, log = confirm_mapping(suggestions, interactive, prompt)
    for e in log:
        print(f"  {e['source_column']!r:32} -> {str(e['mapped_to']):22} {e['decision']}")

    new_items = {e["source_column"]: e["mapped_to"] for e in log
                 if e["mapped_to"] and e["decision"] != "saved"}
    if new_items and interactive:
        if prompt(f"Save this mapping for client '{args.client}' so future files map automatically? [Y/n]: "
                  ).strip().lower() in ("", "y", "yes"):
            save_confirmed(args.client, new_items, args.mappings_dir)
            print(f"  Saved to {Path(args.mappings_dir) / (args.client + '.json')}")
    elif new_items:
        print("  Mapping not saved: run without --no-input to confirm and save it.")

    ledger = None
    if args.ledger_count is not None and args.ledger_balance is not None:
        ledger = {"loan_count": args.ledger_count, "total_current_balance": args.ledger_balance}
    try:
        result = check_tape(raw, mapping, client=args.client, source_name=str(args.input),
                            rules_file=args.rules, snapshot=args.snapshot_date, ledger=ledger, mapping_log=log)
    except ValueError as e:
        raise SystemExit(str(e)) from e

    out = Path(args.out) if args.out else Path("outputs") / f"{args.client}_{Path(args.input).stem}_dq_report.xlsx"
    result.write(out)

    print(f"\nLoans with critical issues: {result.loans_with('critical'):,}   "
          f"warnings: {result.loans_with('warning'):,}   info: {result.loans_with('info'):,}   "
          f"(of {len(result.tape):,})")
    for note in result.notes:
        print(f"Assumption: {note}")
    if result.not_run:
        print("Rules not run: " + "; ".join(f"{k} ({v})" for k, v in result.not_run.items()))
    print(f"Report written to {out}")
    return {"report": out, "flags": result.flags, "scorecard": result.scorecard,
            "not_run": result.not_run, "mapping": mapping, "result": result}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Check a loan tape and write an Excel data quality report.")
    p.add_argument("input", help="tape file (.csv or .xlsx)")
    p.add_argument("--client", required=True, help="client name; its column mapping is saved under this name")
    p.add_argument("--sheet", default=0, help="Excel sheet name or index (default: first sheet)")
    p.add_argument("--rules", default=str(DEFAULT_RULES), help="rules catalogue (YAML)")
    p.add_argument("--snapshot-date", help="tape as-at date, YYYY-MM-DD (default: from the rules file)")
    p.add_argument("--ledger-count", type=int, help="loan count from the client's ledger")
    p.add_argument("--ledger-balance", type=float, help="total current balance from the client's ledger")
    p.add_argument("--out", help="report path (default: outputs/<client>_<file>_dq_report.xlsx)")
    p.add_argument("--mappings-dir", default="mappings", help="where client mappings are saved")
    p.add_argument("--no-input", action="store_true",
                   help="never prompt; uncertain column matches are left unmapped and nothing is saved")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if isinstance(args.sheet, str) and args.sheet.isdigit():
        args.sheet = int(args.sheet)
    run(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
