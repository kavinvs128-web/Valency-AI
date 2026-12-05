import json

import pytest
from fastapi.testclient import TestClient

from app.chunks import MAX_CHARS, build_chunks
from app.config import ROOT
from app.index import build_index, search
from app.lessons import load_lessons
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("EMBED_PROVIDER", "fake")
    monkeypatch.setenv("INDEX_PATH", str(tmp_path / "index.json"))


def post(**body):
    return client.post("/ask", json=body)


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_lessons_listed():
    assert {item["id"] for item in client.get("/lessons").json()} == {"empirical", "mole", "periodic", "quantum", "redox"}


def test_chunks_cover_every_lesson():
    chunks = build_chunks()
    assert {c["lesson_id"] for c in chunks} == set(load_lessons())
    assert all(len(c["text"]) <= MAX_CHARS or "\n" not in c["text"] for c in chunks)


def test_second_ingest_embeds_nothing():
    total, new = build_index()
    assert total == new > 0
    assert build_index() == (total, 0)


def test_search_stays_in_chosen_lesson():
    build_index()
    assert {c["lesson_id"] for c in search("what is a mole", "mole")} == {"mole"}


def test_ask_without_lesson():
    build_index()
    response = post(question="What is Avogadro's number?")
    assert response.status_code == 200
    assert response.json()["sources"]


def test_ask_before_ingest():
    assert post(question="What is a mole?").status_code == 503


def test_unknown_lesson():
    assert post(lesson_id="x", question="What is a mole?").status_code == 404


def test_bad_provider(monkeypatch):
    build_index()
    monkeypatch.setenv("LLM_PROVIDER", "nope")
    assert post(question="What is a mole?").status_code == 502


def test_changed_lessons_need_ingest(monkeypatch):
    build_index()
    monkeypatch.setattr("app.index.build_chunks", lambda: [])
    assert post(question="What is a mole?").status_code == 503


def test_golden_questions():
    lines = (ROOT / "evals" / "golden.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 61
    assert {json.loads(line)["lesson_id"] for line in lines} <= set(load_lessons())
