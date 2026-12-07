"""Grade FAQ answers from a saved MahaVistaar Excel report."""

import argparse
import json
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook

from src.utils.ai_judge import configured_judge, evaluate


FAQ_SUITES = {"FAQ Questions", "FAQ Video"}
SOURCE_COLUMNS = ("Suite", "Test case ID", "Title", "Question", "Expected result", "Response")


def load_faq_cases(path: Path) -> list[dict]:
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        details = workbook["Test details"].values
        header = next(details)
        column_indexes = {column: header.index(column) for column in SOURCE_COLUMNS}
        return [
            {column: str(row[index] or "") for column, index in column_indexes.items()}
            for row in details
            if row[column_indexes["Suite"]] in FAQ_SUITES
        ]
    finally:
        workbook.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="A previous MahaVistaar Excel report.")
    parser.add_argument("--output", type=Path, required=True, help="Path for a new JSON report.")
    parser.add_argument("--model", help="Override the configured judge with this local Ollama model.")
    parser.add_argument("--case", nargs="+", help="Only judge the listed test case IDs.")
    args = parser.parse_args()

    cases = load_faq_cases(args.source)
    if args.case:
        missing = set(args.case) - {case["Test case ID"] for case in cases}
        if missing:
            parser.error(f"Unknown FAQ case IDs: {', '.join(sorted(missing))}")
        cases = [case for case in cases if case["Test case ID"] in args.case]
    if not cases:
        parser.error("The report contains no matching FAQ cases.")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "source": str(args.source.resolve()),
        "model": configured_judge(args.model)[1],
        "selected_cases": len(cases),
        "counts": {},
        "results": [],
    }
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)

    counts = Counter()
    for case in cases:
        judgment = evaluate(case["Question"], case["Response"], case["Expected result"], model=args.model)
        counts[judgment["verdict"]] += 1
        report["results"].append({"suite": case["Suite"], "case_id": case["Test case ID"], "title": case["Title"], **judgment})
        report["counts"] = dict(counts)
        temporary = args.output.with_suffix(args.output.suffix + ".tmp")
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(args.output)
        print(f"{len(report['results'])}/{len(cases)} {case['Test case ID']}: {judgment['verdict']}", flush=True)

    print(json.dumps(report["counts"]), flush=True)
    return 2 if counts["Not Evaluated"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
