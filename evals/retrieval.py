"""Does search find the section that holds the answer?   python -m evals.retrieval

A question counts as found when one of the retrieved sections contains its evidence text.
Questions without evidence (off-topic and trick questions) are skipped.
"""
import json
import sys
import unicodedata

from app.config import ROOT
from app.index import IndexNotReady, search
from app.llm import LLMError


def normalise(text: str) -> str:
    """So that CH₂O, CH_2O and CH2O all compare equal."""
    return unicodedata.normalize("NFKC", text).lower().replace("_", "").replace("−", "-")


def main() -> int:
    lines = (ROOT / "evals" / "golden.jsonl").read_text(encoding="utf-8").splitlines()
    items = [item for item in map(json.loads, lines) if item.get("evidence")]
    ranks = []
    try:
        for item in items:
            found = search(item["question"], top_k=6)
            wanted = normalise(item["evidence"])
            rank = next((i for i, c in enumerate(found, 1) if wanted in normalise(c["text"])), None)
            ranks.append(rank)
            if rank is None:
                print(f"MISSED: {item['question']}  (got: {', '.join(c['section'] for c in found[:3])})")
    except (IndexNotReady, LLMError) as error:
        print(f"ERROR: {error}")
        return 1
    for k in (1, 3, 6):
        hits = sum(1 for r in ranks if r and r <= k)
        print(f"Found in top {k}: {hits}/{len(ranks)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
