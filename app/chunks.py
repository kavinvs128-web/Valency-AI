"""Cut each lesson into sections small enough to search."""
import hashlib

from app.lessons import load_lessons

MAX_CHARS = 1200


def _sections(text: str):
    """Yield (section name, lines) for every '## ' or '### ' block."""
    name, lines = "Introduction", []
    for line in text.splitlines():
        if line.startswith(("## ", "### ")):
            yield name, lines
            name, lines = line.lstrip("# ").strip(), []
        elif line.strip():
            lines.append(line.rstrip())
    yield name, lines


def _pieces(lines: list[str]):
    """Group whole lines into pieces of at most MAX_CHARS (a longer single line stays whole)."""
    piece, size = [], 0
    for line in lines:
        if piece and size + len(line) > MAX_CHARS:
            yield "\n".join(piece)
            piece, size = [], 0
        piece.append(line)
        size += len(line) + 1
    if piece:
        yield "\n".join(piece)


def build_chunks() -> list[dict]:
    chunks = []
    for lesson_id, lesson in load_lessons().items():
        for section, lines in _sections(lesson["text"]):
            for text in _pieces(lines):
                key = f"{lesson_id}\n{section}\n{text}"
                chunks.append({
                    "lesson_id": lesson_id,
                    "lesson": lesson["title"],
                    "section": section,
                    "text": text,
                    "hash": hashlib.sha256(key.encode("utf-8")).hexdigest(),
                })
    return chunks


def embed_text(chunk: dict) -> str:
    """The lesson and section names are searched together with the text."""
    return f"{chunk['lesson']} - {chunk['section']}\n{chunk['text']}"
