from app.config import LESSONS_DIR


def load_lessons() -> dict[str, dict[str, str]]:
    """Each file in content/lessons is one lesson: '# Title', then the notes."""
    lessons = {}
    for path in sorted(LESSONS_DIR.glob("*.md")):
        heading, _, body = path.read_text(encoding="utf-8").partition("\n")
        lessons[path.stem] = {"title": heading.lstrip("# ").strip(), "text": body.strip()}
    return lessons
