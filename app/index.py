"""The search index: every lesson section with its vector, kept in one local JSON file."""
import json
import math
from pathlib import Path

from app.chunks import build_chunks, embed_text
from app.config import ROOT, setting
from app.llm import get_embedder


class IndexNotReady(Exception):
    pass


def index_path() -> Path:
    return Path(setting("INDEX_PATH", str(ROOT / "data" / "index.json")))


def _read() -> dict:
    try:
        return json.loads(index_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"model": None, "chunks": []}


def build_index() -> tuple[int, int]:
    """Embed new or changed sections, reuse the rest. Returns (total, newly embedded)."""
    embedder = get_embedder()
    old = _read()
    cache = {c["hash"]: c["vector"] for c in old["chunks"]} if old["model"] == embedder.name else {}
    chunks = build_chunks()
    new = [c for c in chunks if c["hash"] not in cache]
    if new:
        for chunk, vector in zip(new, embedder.embed([embed_text(c) for c in new])):
            cache[chunk["hash"]] = vector
    for chunk in chunks:
        chunk["vector"] = cache[chunk["hash"]]
    path = index_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"model": embedder.name, "chunks": chunks}), encoding="utf-8")
    return len(chunks), len(new)


def _cosine(a: list[float], b: list[float]) -> float:
    norm = math.hypot(*a) * math.hypot(*b)
    return sum(x * y for x, y in zip(a, b)) / norm if norm else 0.0


def search_many(questions: list[str], lesson_id: str | None = None, top_k: int = 6) -> list[list[dict]]:
    """One list of best sections per question. All questions are embedded in a single request."""
    embedder = get_embedder()
    index = _read()
    if index["model"] != embedder.name:
        raise IndexNotReady("Search index missing or built with another model. Run: python -m app.ingest")
    if {c["hash"] for c in index["chunks"]} != {c["hash"] for c in build_chunks()}:
        raise IndexNotReady("Lessons changed since the index was built. Run: python -m app.ingest")
    candidates = [c for c in index["chunks"] if not lesson_id or c["lesson_id"] == lesson_id]
    vectors = embedder.embed(questions, query=True) if questions else []
    return [sorted(candidates, key=lambda c: _cosine(vector, c["vector"]), reverse=True)[:top_k]
            for vector in vectors]


def search(question: str, lesson_id: str | None = None, top_k: int = 6) -> list[dict]:
    return search_many([question], lesson_id, top_k)[0]
