"""Make one real quiz per lesson and write them out for you to check.   python -m evals.quiz_run"""
import sys
import time

from app.config import ROOT, setting
from app.lessons import load_lessons
from app.llm import LLMError
from app.quiz import QuizRequest, make_quiz


def make(lesson_id: str) -> dict:
    for wait in (15, 45, None):
        try:
            return make_quiz(QuizRequest(lesson_id=lesson_id))
        except LLMError as error:
            if wait is None or not (error.status in {429, 500, 503} or "Timeout" in str(error)):
                raise
            time.sleep(wait)


def main() -> int:
    provider = setting("LLM_PROVIDER", "fake")
    report, failed = [f"# Quiz report ({provider})", ""], 0
    for lesson_id in load_lessons():
        if provider != "fake":
            time.sleep(8)
        started = time.time()
        try:
            quiz = make(lesson_id)
        except LLMError as error:
            failed += 1
            report.append(f"## {lesson_id}\n\nERROR: {error}\n")
            continue
        print(f"{lesson_id}: {len(quiz['questions'])} questions in {time.time() - started:.0f}s", flush=True)
        report.append(f"## {quiz['lesson']}\n")
        for number, q in enumerate(quiz["questions"], 1):
            options = "\n".join(f"- {'**' if i == q['answer'] else ''}{o}{'** (marked correct)' if i == q['answer'] else ''}"
                                for i, o in enumerate(q["options"]))
            report.append(f"{number}. {q['question']}\n\n{options}\n\n{q['explanation']}  \n_{q['source']}_\n")
    path = ROOT / "evals" / f"report-quiz-{provider}.md"
    path.write_text("\n".join(report), encoding="utf-8")
    print(f"Report: {path}  (failed: {failed})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
