import json
import random

import pytest
from fastapi.testclient import TestClient

from app import quiz
from app.main import app

client = TestClient(app)


def question(n=1, **changes):
    item = {"question": f"Question {n}?", "options": ["right", "b", "c", "d"], "answer": 1,
            "explanation": "Because.", "section": 1}
    return item | changes


class Scripted:
    def __init__(self, questions, choices):
        self.replies = [json.dumps({"questions": questions}),
                        json.dumps({"answers": [{"number": n, "choice": c} for n, c in enumerate(choices, 1)]})]
        self.prompts = []

    def generate(self, system, user, schema=None):
        self.prompts.append(user)
        return self.replies.pop(0)


def use(monkeypatch, questions, choices):
    model = Scripted(questions, choices)
    monkeypatch.setattr(quiz, "get_llm", lambda: model)
    return model


@pytest.mark.parametrize("bad", [
    {"options": ["a", "b", "c"]},
    {"options": ["a", "A ", "c", "d"]},
    {"options": ["a", "b", "c", "All of the above"]},
    {"answer": 0},
    {"answer": 5},
    {"answer": True},
    {"section": 9},
    {"explanation": ""},
    {"question": "x" * 301},
])
def test_malformed_questions_are_dropped(bad):
    assert quiz.clean([question(**bad)], sections=2, avoid=[]) == []


def test_repeats_are_dropped():
    kept = quiz.clean([question(1), question(1), question(2)], sections=1, avoid=["question  2"])
    assert [q["question"] for q in kept] == ["Question 1?"]


def test_disputed_answers_are_dropped(monkeypatch):
    use(monkeypatch, [question(n) for n in range(1, 6)], [1, 2, 1, 0, 1])
    result = quiz.make_quiz(quiz.QuizRequest(lesson_id="mole", count=5), random.Random(1))
    assert [q["question"] for q in result["questions"]] == ["Question 1?", "Question 3?", "Question 5?"]


def test_shuffled_answer_still_points_at_the_right_option(monkeypatch):
    use(monkeypatch, [question(n) for n in range(1, 9)], [1] * 8)
    result = quiz.make_quiz(quiz.QuizRequest(lesson_id="mole", count=8), random.Random(2))
    assert all(q["options"][q["answer"]] == "right" for q in result["questions"])
    assert len({q["answer"] for q in result["questions"]}) > 1


def test_checker_does_not_see_the_marked_answer(monkeypatch):
    model = use(monkeypatch, [question(n) for n in range(1, 4)], [1, 1, 1])
    quiz.make_quiz(quiz.QuizRequest(lesson_id="mole", count=3), random.Random(3))
    asked = model.prompts[1].split("QUESTIONS:")[1]
    assert '"answer"' not in asked and "Because." not in asked


def test_too_few_good_questions_is_an_error(monkeypatch):
    use(monkeypatch, [question(1), question(2)], [1, 1])
    assert client.post("/quiz", json={"lesson_id": "mole"}).status_code == 502


@pytest.mark.parametrize("body,status", [
    ({"lesson_id": "nope"}, 404),
    ({"lesson_id": "mole", "count": 2}, 422),
    ({"lesson_id": "mole", "count": 50}, 422),
    ({}, 422),
])
def test_bad_requests(body, status):
    assert client.post("/quiz", json=body).status_code == status


def test_questions_that_give_away_the_answer_are_dropped():
    told = question(question="Which element predicted as eka-silicon was found as Germanium?",
                    options=["Germanium", "Gallium", "Scandium", "Boron"])
    assert quiz.clean([told], sections=1, avoid=[]) == []
    both = question(question="Which is bigger, sodium or chlorine?", options=["Sodium", "Chlorine", "Same", "Unknown"])
    short = question(question="How many radial nodes has a 4p orbital if l is 1?", options=["2", "1", "3", "4"])
    assert len(quiz.clean([both, short | {"question": "Another 2 question?"}], sections=1, avoid=[])) == 2


def test_missed_questions_pull_their_sections_to_the_front(monkeypatch):
    mole = [c for c in quiz.build_chunks() if c["lesson_id"] == "mole"]
    wanted = mole[-1]
    monkeypatch.setattr(quiz, "search_many", lambda questions, lesson, top_k: [[wanted]] * len(questions))
    missed = [quiz.Missed(question="How many particles?", answer="6.022e23")]
    for seed in range(5):
        assert quiz.pick_context("mole", random.Random(seed), missed)[0]["hash"] == wanted["hash"]


def test_no_missed_questions_means_no_extra_search(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("should not search")
    monkeypatch.setattr(quiz, "search_many", fail)
    assert quiz.pick_context("mole", random.Random(1))


def test_missed_questions_reach_the_prompt_and_are_not_repeated(monkeypatch):
    model = use(monkeypatch, [question(1), question(2, question="Fresh?"), question(3, question="Other?"),
                              question(4, question="More?")], [1, 1, 1, 1])
    monkeypatch.setattr(quiz, "search_many", lambda questions, lesson, top_k: [[]] * len(questions))
    request = quiz.QuizRequest(lesson_id="mole", count=3, missed=[quiz.Missed(question="Question 1?", answer="x")])
    result = quiz.make_quiz(request, random.Random(4))
    assert 'MISSED QUESTIONS:\n[{"question": "Question 1?"' in model.prompts[0]
    assert all(q["question"] != "Question 1?" for q in result["questions"])


@pytest.mark.parametrize("missed", [[{"question": ""}], [{"question": "x" * 301}], [{"question": "q"}] * 9])
def test_bad_missed_lists(missed):
    assert client.post("/quiz", json={"lesson_id": "mole", "missed": missed}).status_code == 422
