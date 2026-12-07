"""Add AI verdicts to the chatbot answers captured in a daily run."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from src.utils.ai_judge import configured_judge, evaluate


REPLY_TESTS = (
    "test_mh_chatbot_cases.py", "test_mh_external_apis.py", "test_mh_pocra_dbt.py",
    "test_mh_search_terms.py", "test_mh_suggestions.py", "test_mh_video_and_events.py",
)


def evidence_key(row, judge):
    evidence = [row.get(key, "") for key in ("question", "response", "expected", "language")]
    return hashlib.sha256(json.dumps([judge, *evidence], ensure_ascii=False).encode()).hexdigest()


def grade_answer(row, model=None):
    language = (row.get("language") or "en").lower()
    return evaluate(row["question"], row["response"], row.get("expected", ""), language, model=model)


def save_json(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case_results", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cache", type=Path, help="Reuse matching verdicts from the same run.")
    args = parser.parse_args()

    judge = configured_judge()
    rows = json.loads(args.case_results.read_text(encoding="utf-8"))
    cache = json.loads(args.cache.read_text(encoding="utf-8")) if args.cache and args.cache.is_file() else {}
    totals = Counter()
    for row in rows:
        if not row.get("ai_verdict"):
            if row.get("question") and row.get("response"):
                key = evidence_key(row, judge)
                result = cache.get(key)
                if not result or result["verdict"] == "Not Evaluated":
                    result = grade_answer(row)
                    cache[key] = result
                    if args.cache:
                        save_json(args.cache, cache)
                row.update(ai_verdict=result["verdict"], ai_reason=result["reason"], ai_model=result.get("model", ""))
                print(f'{row["test_case_id"]}: {row["ai_verdict"]}', flush=True)
            elif row.get("question") or any(name in row.get("nodeid", "") for name in REPLY_TESTS):
                row.update(ai_verdict="Not Evaluated", ai_reason="No chatbot reply was captured.")
                if row.get("tts_status") == "N/A":
                    row.update(tts_status="Not tested", tts_evidence="No chatbot reply was captured.")
            else:
                row.update(ai_verdict="N/A", ai_reason="The case did not evaluate a chatbot answer.")
        totals[row["ai_verdict"]] += 1
    save_json(args.output, rows)
    print(json.dumps(dict(totals)), flush=True)


if __name__ == "__main__":
    main()
