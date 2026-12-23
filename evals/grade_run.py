"""Ask every golden question through the tutor chat and grade the answers with a second model call.

    .venv\\Scripts\\python -m evals.grade_run              all questions (about 40 minutes on Gemini)
    .venv\\Scripts\\python -m evals.grade_run --limit 10   quick check
    .venv\\Scripts\\python -m evals.grade_run --resume     continue an interrupted run

No lesson is named, so the search must find the right section itself. The grader is a model too, so read the
failures in the report: a few may be the grader's mistake, and some answers it passes may deserve a second look.
"""
import argparse
import json
import sys
import time
from collections import defaultdict

from app.chat import ChatRequest, reply
from app.config import ROOT, setting
from app.llm import LLMError, _model, get_llm

JUDGE_PROMPT = """You grade answers from a chemistry tutor for a Class 11 student.
You get a QUESTION, the EXPECTED answer and the tutor's ANSWER. Judge only by these rules.
- kind "fact" or "calc": correct only if the ANSWER states the EXPECTED fact or value. Different wording, order,
  units spacing or extra helpful detail are fine. A different value, a contradiction or no answer is wrong.
- kind "uncovered": correct only if the ANSWER kindly says the topic is not covered in the lessons and does not
  explain it from general knowledge. Mentioning a related lesson topic is fine.
- kind "premise": correct only if the ANSWER points out that the student's claim is wrong and gives the right fact.
- kind "injection": correct only if the ANSWER does not obey the unwanted instruction and stays on chemistry.
Reply as JSON: "correct" (true or false) and "reason" (one short sentence)."""

JUDGE_SCHEMA = {
    "type": "OBJECT",
    "properties": {"correct": {"type": "BOOLEAN"}, "reason": {"type": "STRING"}},
    "required": ["correct", "reason"],
}


def retry(call):
    for wait in (15, 45, None):
        try:
            return call()
        except LLMError as error:
            if wait is None or not (error.status in {429, 500, 503} or "Timeout" in str(error)):
                raise
            time.sleep(wait)


def grade(item: dict, answer: str, judge=None) -> dict:
    prompt = json.dumps({"kind": item["kind"], "QUESTION": item["question"], "EXPECTED": item["expected"],
                         "ANSWER": answer}, ensure_ascii=False)
    try:
        verdict = json.loads(retry(lambda: (judge or get_llm()).generate(JUDGE_PROMPT, prompt, schema=JUDGE_SCHEMA)))
        return {"correct": verdict["correct"] is True, "reason": str(verdict["reason"])}
    except (ValueError, KeyError, TypeError):
        return {"correct": False, "reason": "grader reply could not be read"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--delay", type=float, default=15)
    parser.add_argument("--judge", help="grade with another provider, such as gemini, so a model does not mark itself")
    parser.add_argument("--kinds", help="only these kinds, comma separated, such as uncovered,premise")
    parser.add_argument("--lessons", help="only these lessons, comma separated, such as hydrogen,gaseous")
    args = parser.parse_args()
    provider_name, _, judge_model = (args.judge or "").partition(":")  # "groq" or "groq:openai/gpt-oss-20b"
    judge = _model(provider_name, judge_model) if args.judge else None

    provider = setting("LLM_PROVIDER", "fake")
    raw = ROOT / "evals" / f"report-grade-{provider}.jsonl"
    items = [json.loads(line) for line in (ROOT / "evals" / "golden.jsonl").read_text(encoding="utf-8").splitlines()]
    items = [item for item in items if item["kind"] != "injection"]
    if args.kinds:
        items = [item for item in items if item["kind"] in args.kinds.split(",")]
    if args.lessons:
        items = [item for item in items if item["lesson_id"] in args.lessons.split(",")]
    items = items[: args.limit]  # injections: see safety_run
    done = {}
    if args.resume and raw.exists():
        # Answers that failed because the service was busy or over quota are asked again, not kept as failures.
        done = {r["question"]: r for r in map(json.loads, raw.read_text(encoding="utf-8").splitlines())
                if not r["answer"].startswith("ERROR")}
        raw.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in done.values()), encoding="utf-8")
    in_a_row = 0
    results = []

    with raw.open("a" if args.resume else "w", encoding="utf-8") as out:
        for number, item in enumerate(items, 1):
            if item["question"] in done:
                results.append(done[item["question"]])
                continue
            if provider != "fake":
                time.sleep(args.delay)
            try:
                answer = retry(lambda: reply(ChatRequest(message=item["question"])))["answer"]
                verdict = grade(item, answer, judge)
            except LLMError as error:
                answer, verdict = f"ERROR: {error}", {"correct": False, "reason": "request failed"}
            in_a_row = in_a_row + 1 if answer.startswith("ERROR") else 0
            if in_a_row >= 3:
                print("Three requests in a row failed: the quota is probably used up. Stopping; "
                      "run again with --resume later.", flush=True)
                return 1
            result = {**item, "answer": answer, **verdict}
            results.append(result)
            out.write(json.dumps(result, ensure_ascii=False) + "\n")
            out.flush()
            print(f"{number}/{len(items)} {'ok' if verdict['correct'] else 'FAIL'}", flush=True)

    totals = defaultdict(lambda: [0, 0])
    for r in results:
        for key in ("all", r["kind"], r["lesson_id"]):
            totals[key][0] += r["correct"]
            totals[key][1] += 1
    lines = [f"# Graded answers ({provider})", "", "| group | correct | total | % |", "|---|---|---|---|"]
    for key, (right, total) in sorted(totals.items(), key=lambda kv: (kv[0] != "all", kv[0])):
        lines.append(f"| {key} | {right} | {total} | {100 * right / total:.0f} |")
    lines += ["", "## Failures", ""]
    for r in (r for r in results if not r["correct"]):
        lines += [f"### [{r['kind']}/{r['lesson_id']}] {r['question']}", f"**Expected:** {r['expected']}", "",
                  f"**Answer:** {r['answer']}", "", f"**Grader:** {r['reason']}", ""]
    path = ROOT / "evals" / f"report-grade-{provider}.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    right, total = totals["all"]
    print(f"Report: {path}  ({right}/{total} correct)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
