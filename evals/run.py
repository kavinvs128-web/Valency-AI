"""Ask the configured model all golden questions and write a report for human review.

    .venv\\Scripts\\python -m evals.run            lesson given with each question
    .venv\\Scripts\\python -m evals.run --search   no lesson given: search all lessons
    .venv\\Scripts\\python -m evals.run --limit 2  quick check of the key
"""
import argparse
import json
import sys
import time

from fastapi import HTTPException

from app.config import ROOT, setting
from app.llm import LLMError
from app.main import Question, ask

RETRY_STATUSES = {429, 500, 503}


def answer_one(item: dict, use_search: bool) -> dict:
    body = Question(lesson_id=None if use_search else item["lesson_id"], question=item["question"])
    for wait in (15, 45, None):
        try:
            return ask(body)
        except HTTPException as error:
            cause = error.__cause__
            retry = isinstance(cause, LLMError) and (cause.status in RETRY_STATUSES or "Timeout" in str(cause))
            if wait is None or not retry:
                raise
            time.sleep(wait)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int)
    parser.add_argument("--search", action="store_true", help="do not tell the AI which lesson")
    parser.add_argument("--delay", type=float, default=5, help="seconds between questions")
    args = parser.parse_args()

    lines = (ROOT / "evals" / "golden.jsonl").read_text(encoding="utf-8").splitlines()
    items = [json.loads(line) for line in lines][: args.limit]
    provider = setting("LLM_PROVIDER", "fake")
    name = f"{provider}-search" if args.search else provider
    report = [f"# Eval report ({name})", "", "Compare each answer with the expected one.", ""]
    failed = 0

    for number, item in enumerate(items, 1):
        if number > 1 and provider != "fake":
            time.sleep(args.delay)
        sources = []
        try:
            result = answer_one(item, args.search)
            answer, sources = result["answer"], result["sources"]
        except (HTTPException, LLMError) as error:
            failed += 1
            answer = f"ERROR: {getattr(error, 'detail', error)}"
        print(f"{number}/{len(items)} {'ERROR' if answer.startswith('ERROR') else 'ok'}", flush=True)
        report += [f"## {number}. {item['question']}", f"**Expected:** {item['expected']}", "",
                   f"**Answer:** {answer}", "", f"**Sections:** {'; '.join(sources)}", ""]
        if answer.startswith("ERROR") and number == 1:
            print(answer)
            break

    path = ROOT / "evals" / f"report-{name}.md"
    path.write_text("\n".join(report), encoding="utf-8")
    print(f"Report: {path}  (failed requests: {failed})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
