"""Real research questions against PubChem, Wikipedia and the model.   python -m evals.research_run"""
import json
import sys
import time

from app.chat import ChatRequest
from app.config import ROOT, setting
from app.llm import LLMError
from app.research.answer import research
from app.research.sources import ResearchError


def answer(request: ChatRequest) -> dict:
    for wait in (15, 45, None):
        try:
            return research(request)
        except LLMError as error:
            if wait is None or not (error.status in {429, 500, 503} or "Timeout" in str(error)):
                raise
            time.sleep(wait)


def main() -> int:
    lines = (ROOT / "evals" / "research.jsonl").read_text(encoding="utf-8").splitlines()
    provider = setting("LLM_PROVIDER", "fake")
    report = [f"# Research report ({provider})", ""]
    failed = 0
    for number, item in enumerate(map(json.loads, lines), 1):
        history = []
        for message in filter(None, (item["message"], item.get("then"))):
            if provider != "fake":
                time.sleep(8)
            try:
                result = answer(ChatRequest(message=message, history=history))
            except (LLMError, ResearchError) as error:
                failed += 1
                report.append(f"## {number}. {message}\n\nERROR: {error}\n")
                break
            history += [{"role": "student", "text": message}, {"role": "tutor", "text": result["answer"]}]
            links = ", ".join(link["url"] for link in result["links"]) or "(none)"
            report.append(f"## {number}. {message}\n\n{result['answer']}\n\n**Links:** {links}\n")
        print(f"{number}/{len(lines)} done", flush=True)
    path = ROOT / "evals" / f"report-research-{provider}.md"
    path.write_text("\n".join(report), encoding="utf-8")
    print(f"Report: {path}  (failed: {failed})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
