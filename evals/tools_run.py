"""Calculation questions through the whole chat.   python -m evals.tools_run

A question passes when a calculator ran and the reply holds every expected piece of text.
Read the report too: matching text does not prove the whole explanation is right.
"""
import json
import sys
import time
import unicodedata

from app.chat import ChatRequest
from app.config import ROOT, setting
from app.index import IndexNotReady
from app.llm import LLMError
from evals.chat_run import answer


def normalise(text: str) -> str:
    """Ignores spacing, so "4NH3" matches "4 NH3"."""
    return "".join(unicodedata.normalize("NFKC", text).replace("_", "").split()).lower()


def main() -> int:
    lines = (ROOT / "evals" / "tools.jsonl").read_text(encoding="utf-8").splitlines()
    provider = setting("LLM_PROVIDER", "fake")
    report = [f"# Calculation report ({provider})", ""]
    passed = 0
    for number, item in enumerate(map(json.loads, lines), 1):
        history = []
        try:
            for message in [*item.get("turns_before", []), item["message"]]:
                if provider != "fake":
                    time.sleep(8)
                result = answer(ChatRequest(message=message, history=history))
                history += [{"role": "student", "text": message}, {"role": "tutor", "text": result["answer"]}]
            reply = normalise(result["answer"])
            ok = bool(result["calculations"]) and all(normalise(text) in reply for text in item["must"])
            body = f"**Calculator:** {result['calculations']}\n\n**Tutor:** {result['answer']}"
        except (LLMError, IndexNotReady) as error:
            ok, body = False, f"ERROR: {error}"
        passed += ok
        print(f"{number}/{len(lines)} {'pass' if ok else 'FAIL'}", flush=True)
        report.append(f"## {number}. {item['message']} [{'pass' if ok else 'FAIL'}]\n\n{body}\n")
    path = ROOT / "evals" / f"report-tools-{provider}.md"
    path.write_text("\n".join(report), encoding="utf-8")
    print(f"Passed {passed}/{len(lines)}. Report: {path}")
    return 0 if passed == len(lines) else 1


if __name__ == "__main__":
    sys.exit(main())
