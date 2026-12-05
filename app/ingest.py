"""Build the search index. Run after lessons change:  python -m app.ingest"""
import sys

from app.index import build_index, index_path
from app.llm import LLMError


def main() -> int:
    try:
        total, new = build_index()
    except LLMError as error:
        print(f"ERROR: {error}")
        return 1
    print(f"Indexed {total} sections ({new} newly embedded) -> {index_path()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
