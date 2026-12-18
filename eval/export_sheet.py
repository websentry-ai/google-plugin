"""Write golden.yaml as the two tabs of Google's Golden Eval sheet (v3 template), as CSV files to import."""

import argparse
import csv
import json
import sys
from pathlib import Path

import yaml

EVAL = Path(__file__).resolve().parent
# No skill answers these queries; the MCP server carries the instructions for its tools.
SKILL = "None"
READ_HEADERS = ["Query", "Golden Answer", "Golden Document", "Skills", "Tools to be called"]
WRITE_HEADERS = ["Query", "Preconditions", "Skills", "Action Name", "Action Parameters"]


def _safe_cell(value: str) -> str:
    """Stop Google Sheets from running a cell that starts like a formula."""
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def _answers(path: Path | None) -> dict:
    """Per case: the prompt as sent and the truth values from a run of run_golden_eval.py, when one is given."""
    if not path:
        return {}
    return {t["id"]: t for t in json.loads(path.read_text())}


def _golden_answer(case: dict, run: dict | None) -> str:
    if not run or not run.get("truth"):
        return case["expected"]
    facts = []
    for kind, values in run["truth"]:
        if kind == "amounts" and values:
            # Costs keep cents; counts and token sums are whole numbers.
            cost = any("cost" in t.get("mention_value", "") for t in case.get("checks", {}).get("truth", []))
            facts.append(", ".join(f"{name}: {value:,.2f}" if cost or not float(value).is_integer()
                                   else f"{name}: {value:,.0f}" for value, name in values))
        elif values:
            facts.append(", ".join(str(v) for v in values))
    return f"{case['expected']} Expected: {'; '.join(facts)}." if facts else case["expected"]


def _document(case: dict) -> str:
    tables = []
    for truth in case.get("checks", {}).get("truth", []):
        for query in (truth["query"], truth["query"].get("then") or truth.get("then")):
            if query and query["base_table"] not in tables:
                tables.append(query["base_table"])
    return ", ".join(f"Unbound analytics: {t}" for t in tables) or "None"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transcripts", type=Path, help="transcripts.json from run_golden_eval.py")
    parser.add_argument("--out", type=Path, default=EVAL)
    parser.add_argument("--demo-org", action="store_true",
                        help="confirm the transcripts come from the demo org, since their names go to Google")
    args = parser.parse_args()

    cases = yaml.safe_load((EVAL / "golden.yaml").read_text())["cases"]
    runs = _answers(args.transcripts)
    reads, writes, from_run = [READ_HEADERS], [WRITE_HEADERS], []
    for case in cases:
        run = runs.get(case["id"])
        query = run["prompt"] if run else case["prompt"]
        if run:
            from_run += [query] + ([_golden_answer(case, run)] if case["type"] != "write" else [])
        if case["type"] == "write":
            action = case["action"]
            writes.append([query, case["preconditions"], SKILL, action["name"], json.dumps(action["parameters"])])
        else:
            tools = case.get("checks", {}).get("tools", [])
            reads.append([query, _golden_answer(case, run), _document(case), SKILL, ", ".join(tools) or "None"])

    if from_run and not args.demo_org:
        print("These cells from the run's org would go into the sheet:")
        print("\n".join(f"  {cell}" for cell in from_run))
        print("Rerun with --demo-org if the run was on the demo org; otherwise export without --transcripts.")
        return 2

    args.out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("golden_search_and_answers.csv", reads), ("golden_mutative_actions.csv", writes)):
        with open(args.out / name, "w", newline="") as f:
            csv.writer(f).writerows([_safe_cell(str(cell)) for cell in row] for row in rows)
        print(f"wrote {args.out / name} ({len(rows) - 1} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
