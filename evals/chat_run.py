"""Play the test conversations and write a report for human review.   python -m evals.chat_run"""
import json
import sys
import time

from app.chat import ChatRequest, reply
from app.config import ROOT, setting
from app.index import IndexNotReady
from app.llm import LLMError


def answer(request: ChatRequest) -> dict:
    for wait in (15, 45, None):
        try:
            return reply(request)
        except LLMError as error:
            if wait is None or not (error.status in {429, 500, 503} or "Timeout" in str(error)):
                raise
            time.sleep(wait)


def main() -> int:
    lines = (ROOT / "evals" / "chat.jsonl").read_text(encoding="utf-8").splitlines()
    provider = setting("LLM_PROVIDER", "fake")
    report = [f"# Chat report ({provider})", ""]
    failed = 0
    for number, line in enumerate(lines, 1):
        history = []
        report.append(f"## Conversation {number}")
        for message, expected in json.loads(line)["turns"]:
            if provider != "fake":
                time.sleep(5)
            try:
                result = answer(ChatRequest(message=message, history=history))
            except (LLMError, IndexNotReady) as error:
                failed += 1
                report.append(f"**Student:** {message}\n\nERROR: {error}\n")
                break
            history += [{"role": "student", "text": message}, {"role": "tutor", "text": result["answer"]}]
            report.append(f"**Student:** {message}\n\n**Expected:** {expected}\n\n**Tutor:** {result['answer']}\n\n"
                          f"**Sources:** {'; '.join(result['sources']) or '(none)'}\n")
        print(f"conversation {number}/{len(lines)} done", flush=True)
    path = ROOT / "evals" / f"report-chat-{provider}.md"
    path.write_text("\n".join(report), encoding="utf-8")
    print(f"Report: {path}  (failed turns: {failed})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
